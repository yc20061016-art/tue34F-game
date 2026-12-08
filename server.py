#!/usr/bin/env python3
"""寶石島大冒險：WSGI application，支援 Gunicorn / Render。

本機開發：
    python server.py
    python server.py --port 9000

Render / Gunicorn：
    gunicorn server:app --bind 0.0.0.0:$PORT --workers 1 --threads 4
"""
from __future__ import annotations

import argparse
import json
import threading
from collections import OrderedDict
from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qs

import game as engine

STATIC = Path(__file__).parent / "static"
MAX_GAMES = 500
MAX_BODY = 8 * 1024

_games: "OrderedDict[str, engine.Game]" = OrderedDict()
_lock = threading.Lock()


def _store(g: engine.Game) -> None:
    _games[g.game_id] = g
    while len(_games) > MAX_GAMES:
        _games.popitem(last=False)


def _get(game_id: str) -> engine.Game:
    g = _games.get(game_id)
    if g is None:
        raise KeyError("找不到這場遊戲，請重新開始")
    _games.move_to_end(game_id)
    return g


def _response(start_response, status, body, content_type="application/json; charset=utf-8",
              headers=None):
    if isinstance(body, str):
        body = body.encode("utf-8")
    response_headers = [
        ("Content-Type", content_type),
        ("Content-Length", str(len(body))),
        ("Cache-Control", "no-store"),
    ]
    if headers:
        response_headers.extend(headers)
    start_response(f"{int(status)} {HTTPStatus(status).phrase}", response_headers)
    return [body]


def _json_response(start_response, obj, status=HTTPStatus.OK):
    return _response(start_response, status, json.dumps(obj, ensure_ascii=False))


def app(environ, start_response):
    """WSGI entry point used by Gunicorn."""
    method = environ.get("REQUEST_METHOD", "GET").upper()
    path = environ.get("PATH_INFO", "/")

    if method == "GET":
        if path in ("/", "/index.html"):
            file_path = (STATIC / "index.html").resolve()
            if STATIC.resolve() not in file_path.parents or not file_path.is_file():
                return _json_response(start_response, {"error": "Not found"}, HTTPStatus.NOT_FOUND)
            return _response(start_response, HTTPStatus.OK, file_path.read_bytes(),
                             "text/html; charset=utf-8",
                             headers=[("Cache-Control", "no-cache")])

        if path == "/api/config":
            return _json_response(start_response, {
                "board": engine.BOARD,
                "space_names": engine.SPACE_NAME,
                "modes": engine.MODES,
            })

        if path == "/api/state":
            query = parse_qs(environ.get("QUERY_STRING", ""))
            game_id = (query.get("game_id") or [""])[0]
            try:
                with _lock:
                    state = _get(game_id).state()
                return _json_response(start_response, state)
            except KeyError as exc:
                return _json_response(start_response, {"error": str(exc.args[0])},
                                       HTTPStatus.NOT_FOUND)

        if path == "/api/health":
            return _json_response(start_response, {"ok": True})

        return _json_response(start_response, {"error": "Not found"}, HTTPStatus.NOT_FOUND)

    if method == "POST":
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
            if length > MAX_BODY:
                raise ValueError("請求內容過大")
            raw = environ["wsgi.input"].read(length) if length else b"{}"
            body = json.loads(raw.decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("請求格式錯誤")

            if path == "/api/new":
                names = body.get("names")
                if not isinstance(names, list):
                    raise ValueError("names 必須是陣列")
                game = engine.Game.create(
                    [str(x) for x in names[:4]], str(body.get("mode", "normal"))
                )
                with _lock:
                    _store(game)
                    state = game.state()
                return _json_response(start_response, state)

            if path == "/api/roll":
                with _lock:
                    game = _get(str(body.get("game_id", "")))
                    actions = game.roll_turn()
                    state = game.state()
                return _json_response(start_response, {"actions": actions, "state": state})

            return _json_response(start_response, {"error": "Not found"},
                                   HTTPStatus.NOT_FOUND)

        except KeyError as exc:
            return _json_response(start_response, {"error": str(exc.args[0])},
                                   HTTPStatus.NOT_FOUND)
        except (ValueError, json.JSONDecodeError, RuntimeError) as exc:
            return _json_response(start_response, {"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    return _json_response(start_response, {"error": "Method not allowed"},
                          HTTPStatus.METHOD_NOT_ALLOWED)



# Backward-compatible HTTP handler used by the existing unit tests and optional local server.
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse


class Handler(BaseHTTPRequestHandler):
    server_version = "GemIsland/1.0"

    def _json(self, obj, status=HTTPStatus.OK):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _error(self, status, msg):
        self._json({"error": msg}, status)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("請求內容過大")
        if n == 0:
            return {}
        data = json.loads(self.rfile.read(n).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("請求格式錯誤")
        return data

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in ("/", "/index.html"):
            return self._static("index.html")
        if url.path == "/api/config":
            return self._json({"board": engine.BOARD, "space_names": engine.SPACE_NAME,
                               "modes": engine.MODES})
        if url.path == "/api/state":
            gid = (parse_qs(url.query).get("game_id") or [""])[0]
            try:
                with _lock:
                    return self._json(_get(gid).state())
            except KeyError as exc:
                return self._error(HTTPStatus.NOT_FOUND, str(exc.args[0]))
        if url.path == "/api/health":
            return self._json({"ok": True})
        return self._error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self):
        url = urlparse(self.path)
        try:
            body = self._body()
            if url.path == "/api/new":
                names = body.get("names")
                if not isinstance(names, list):
                    raise ValueError("names 必須是陣列")
                g = engine.Game.create([str(x) for x in names[:4]],
                                       str(body.get("mode", "normal")))
                with _lock:
                    _store(g)
                    return self._json(g.state())
            if url.path == "/api/roll":
                with _lock:
                    g = _get(str(body.get("game_id", "")))
                    actions = g.roll_turn()
                    return self._json({"actions": actions, "state": g.state()})
            return self._error(HTTPStatus.NOT_FOUND, "Not found")
        except KeyError as exc:
            self._error(HTTPStatus.NOT_FOUND, str(exc.args[0]))
        except (ValueError, json.JSONDecodeError, RuntimeError) as exc:
            self._error(HTTPStatus.BAD_REQUEST, str(exc))

    def _static(self, name):
        f = (STATIC / name).resolve()
        if STATIC.resolve() not in f.parents or not f.is_file():
            return self._error(HTTPStatus.NOT_FOUND, "Not found")
        data = f.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    from wsgiref.simple_server import make_server

    parser = argparse.ArgumentParser(description="寶石島大冒險")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    print(f"寶石島大冒險已啟動：http://{args.host}:{args.port}  (Ctrl+C 結束)")
    with make_server(args.host, args.port, app) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\\n已關閉")


if __name__ == "__main__":
    main()
