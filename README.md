# 寶石島大冒險 3D（Python 後端版）

規則引擎改由 Python 負責，前端（three.js）只播動畫。**後端不需要安裝任何套件**，只要 Python 3.9+。

## 執行
```bash
python server.py            # 然後用瀏覽器開 http://localhost:8000
python server.py --port 9000
python server.py --host 0.0.0.0   # 區網內其他裝置也能連
```
> 3D 畫面需要瀏覽器能連到 unpkg / esm.sh / jsdelivr（載入 three.js）。

## 測試
```bash
python -m unittest -v
```

## 檔案
| 檔案 | 說明 |
|---|---|
| `game.py` | 規則引擎：棋盤、事件卡、骰子、移動、勝負、故事節點、結局文字 |
| `server.py` | HTTP 伺服器（標準函式庫）：提供頁面與 JSON API |
| `static/index.html` | 前端：3D 場景與動畫，呼叫 API 後依序播放結果 |
| `test_game.py` | 引擎與 API 的單元測試 |

## API
| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/api/config` | 棋盤與模式設定 |
| POST | `/api/new` | `{"names":["甲","乙"],"mode":"normal"}` → 新遊戲狀態 |
| POST | `/api/roll` | `{"game_id":"…"}` → `{"actions":[…],"state":{…}}` |
| GET | `/api/state?game_id=…` | 目前狀態 |

`actions` 是動畫時間軸，每筆有 `fx`（`dice` `move` `gem` `trap` `rest` `card` `standup` `sync` `toast` `beat` `win`），
可附 `log`（紀錄文字）與 `toast`（`[標題, 內文, 毫秒?, 是否故事?]`）。

## 調整規則
改 `game.py` 即可：`BOARD`（棋盤格）、`EVENTS`（事件卡）、`MODES`（勝利顆數）、`story_beats` / `ending_text`（故事文字）。
改 `BOARD` 長度或內容時，前端 `static/index.html` 的 `BOARD` 與 `CELL` 座標也要同步（只影響畫面佈局）。


## 部署到 Render

此專案已提供 WSGI `app`，可由 Gunicorn 啟動。

Render Web Service 設定：
- **Root Directory**：`gem_island`
- **Runtime**：Python
- **Build Command**：`pip install -r requirements.txt`
- **Start Command**：`gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4`

`--workers 1` 是因為目前遊戲狀態存在伺服器記憶體中；使用多個 worker 可能讓同一場遊戲在不同 worker 間找不到狀態。


`app.py` 是 Gunicorn 相容入口，也可使用 `gunicorn server:app`。
