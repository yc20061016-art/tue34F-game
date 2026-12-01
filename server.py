#!/usr/bin/env python3
"""寶石島大冒險：後端伺服器（只用 Python 標準函式庫，免安裝）。

用法：
    python server.py                 # http://127.0.0.1:8000
    python server.py --port 9000
    python server.py --host 0.0.0.0  # 讓區網內其他裝置連線

API（皆為 JSON）：
    GET  /api/config            棋盤、事件、模式等靜態設定
    POST /api/new   {"names": [...], "mode": "normal|simple|hard"}
    POST /api/roll  {"game_id": "..."}   → {"actions": [...], "state": {...}}
    GET  /api/state?game_id=...
"""
from __future__ import annotations

import argparse
import json
import threading
from collections import OrderedDict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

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


class Handler(BaseHTTPRequestHandler):
    server_version = "GemIsland/1.0"

    # ---- 工具 ----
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

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("請求內容過大")
        if n == 0:
            return {}
        data = json.loads(self.rfile.read(n).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("請求格式錯誤")
        return data

    def log_message(self, fmt, *args):  # 安靜一點
        pass

    # ---- 路由 ----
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
            except KeyError as e:
                return self._error(HTTPStatus.NOT_FOUND, str(e.args[0]))
        if url.path == "/api/health":
            return self._json({"ok": True})
        self._error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self):
        url = urlparse(self.path)
        try:
            body = self._body()
            if url.path == "/api/new":
                names = body.get("names")
                if not isinstance(names, list):
                    raise ValueError("names 必須是陣列")
                g = engine.Game.create([str(x) for x in names[:4]], str(body.get("mode", "normal")))
                with _lock:
                    _store(g)
                    return self._json(g.state())
            if url.path == "/api/roll":
                with _lock:
                    g = _get(str(body.get("game_id", "")))
                    actions = g.roll_turn()
                    return self._json({"actions": actions, "state": g.state()})
            self._error(HTTPStatus.NOT_FOUND, "Not found")
        except KeyError as e:
            self._error(HTTPStatus.NOT_FOUND, str(e.args[0]))
        except (ValueError, json.JSONDecodeError, RuntimeError) as e:
            self._error(HTTPStatus.BAD_REQUEST, str(e))

    def _static(self, name: str):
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
    ap = argparse.ArgumentParser(description="寶石島大冒險後端")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"寶石島大冒險已啟動：http://{a.host if a.host != '0.0.0.0' else 'localhost'}:{a.port}  (Ctrl+C 結束)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已關閉")


if __name__ == "__main__":
    main()
