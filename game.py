"""寶石島大冒險：遊戲規則引擎（純 Python，無第三方套件）。

引擎是「權威」：骰子、移動、格子效果、事件卡、勝負全部在這裡決定。
前端只負責把 roll_turn() 回傳的 actions 時間軸播成動畫。
"""
from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field

BOARD = ["S", "G", "C", "E", "G", "T", "C", "G", "E", "C", "R", "G",
         "D", "E", "G", "T", "C", "G", "R", "D", "G", "E", "C", "T"]
N = len(BOARD)

SPACE_NAME = {
    "S": "潮汐港", "G": "寶石礦脈", "E": "遺跡謎語", "T": "迷霧牢籠",
    "R": "遺跡石椅", "D": "風之祭壇", "C": "叢林小徑",
}

EVENTS = [
    {"title": "石縫微光", "desc": "你循著微光，在石縫裡找到一顆寶石。", "effect": "gain", "value": 1},
    {"title": "海鷗的信物", "desc": "一隻海鷗叼來一顆閃亮的寶石，放在你手心。", "effect": "gain", "value": 1},
    {"title": "島主的殘影", "desc": "前代島主的光影向你點頭，賜你 2 顆寶石！", "effect": "gain", "value": 2},
    {"title": "叢林風暴", "desc": "風暴捲走了你口袋裡的一顆寶石。", "effect": "lose", "value": 1},
    {"title": "流沙陷阱", "desc": "腳下的石板突然鬆動，一顆寶石陷入流沙。", "effect": "lose", "value": 1},
    {"title": "彩虹橋", "desc": "彩虹憑空架起，為你鋪出捷徑，前進 2 格！", "effect": "move", "value": 2},
    {"title": "迷霧岔路", "desc": "霧氣讓你走回頭路，後退 2 格。", "effect": "move", "value": -2},
    {"title": "遺跡溫泉", "desc": "你泡進遺跡溫泉，捨不得起身，下回合跳過。", "effect": "skip", "value": 0},
    {"title": "風鈴回響", "desc": "風鈴聲裡，命運再轉一圈——再擲一次骰子！", "effect": "reroll", "value": 0},
    {"title": "叢林盜賊", "desc": "夜行的盜賊偷走另一位探險家的一顆寶石。", "effect": "steal", "value": 1},
    {"title": "遺跡共鳴", "desc": "遠方的遺跡輕輕共鳴，每位探險家各得 1 顆寶石。", "effect": "share", "value": 1},
    {"title": "安靜的一天", "desc": "今天的島很安靜，只有風聲與蟲鳴。", "effect": "none", "value": 0},
]

MODES = {
    "normal": {"win": 5, "events": True, "hint": "集滿 5 顆寶石，含事件卡。"},
    "simple": {"win": 5, "events": False, "hint": "集滿 5 顆寶石，無事件卡（機關今天沉睡），適合親子同樂。"},
    "hard": {"win": 7, "events": True, "hint": "寶藏多達七顆，需集滿 7 顆寶石，是真正的試煉。"},
}

MAX_NAME_LEN = 8
MAX_CHAIN = 12  # 風之祭壇 / 事件卡連鎖的安全上限


def story_beats(win: int) -> list[dict]:
    return [
        {"need": 1, "text": "第一顆寶石入手！古老遺跡深處傳來一陣低沉的回響。"},
        {"need": -(-win // 2), "text": "寶石的光芒映亮了雨林，探險家們的腳步更加堅定。"},
        {"need": win - 1, "text": "遺跡劇烈震動——只差最後一顆寶石，就能成為島主！"},
    ]


def ending_text(name: str, n: int) -> str:
    return (f"{name} 將第 {n} 顆寶石握在掌心。\n"
            "七彩光芒沖破濃霧，照亮整座孤島，雨林與遺跡都為之靜默。\n"
            "突破重圍的探險家，成為寶石島的新任島主！")


@dataclass
class Player:
    name: str
    seat: int            # 原本的座位（決定顏色），洗牌後仍保留
    position: int = 0
    gems: int = 0
    skip_next: bool = False

    def to_dict(self) -> dict:
        return {"name": self.name, "seat": self.seat, "position": self.position,
                "gems": self.gems, "skip_next": self.skip_next}


@dataclass
class Game:
    players: list[Player]
    mode: str = "normal"
    rng: random.Random = field(default_factory=random.Random)
    game_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    current: int = 0
    turn: int = 1
    game_over: bool = False
    winner: int | None = None
    beats: list[dict] = field(default_factory=list)

    # ---------- 建立 ----------
    @classmethod
    def create(cls, names: list[str], mode: str = "normal", seed: int | None = None) -> "Game":
        if mode not in MODES:
            raise ValueError(f"未知的模式：{mode}")
        if not 2 <= len(names) <= 4:
            raise ValueError("玩家人數需為 2～4 人")
        rng = random.Random(seed)
        players = []
        for i, raw in enumerate(names):
            name = (str(raw or "").strip() or f"勇士{i + 1}")[:MAX_NAME_LEN]
            players.append(Player(name=name, seat=i))
        rng.shuffle(players)
        g = cls(players=players, mode=mode, rng=rng)
        g.beats = [dict(b, done=False) for b in story_beats(g.win)]
        return g

    @property
    def win(self) -> int:
        return MODES[self.mode]["win"]

    @property
    def use_events(self) -> bool:
        return MODES[self.mode]["events"]

    # ---------- 狀態 ----------
    def state(self) -> dict:
        return {
            "game_id": self.game_id, "mode": self.mode, "win": self.win,
            "events": self.use_events, "current": self.current, "turn": self.turn,
            "game_over": self.game_over, "winner": self.winner,
            "players": [p.to_dict() for p in self.players],
        }

    # ---------- 一個回合 ----------
    def roll_turn(self) -> list[dict]:
        """執行目前玩家的一個回合，回傳動畫時間軸 actions。"""
        if self.game_over:
            raise RuntimeError("遊戲已結束")
        acts: list[dict] = []
        pi = self.current
        p = self.players[pi]

        if p.skip_next:
            p.skip_next = False
            acts.append({"fx": "standup", "p": pi, "log": f"{p.name} 休息結束，跳過本回合",
                         "toast": ["休息中", f"{p.name} 還在歇腳，本回合跳過。"]})
            self._advance()
            return acts

        dice = self._roll()
        acts.append({"fx": "dice", "p": pi, "v": dice, "log": f"{p.name} 擲出 {dice} 點"})
        old = p.position
        self._move(acts, pi, dice)
        acts[-1]["log"] = f"{p.name} 走 {dice} 步：{old} → {p.position}（{SPACE_NAME[BOARD[p.position]]}）"
        self._resolve_space(acts, pi, 0)

        w = self._check_winner()
        if w is not None:
            self._finish(acts, w)
            return acts
        self._story_beat(acts)
        self._advance()
        return acts

    # ---------- 內部 ----------
    def _roll(self) -> int:
        return self.rng.randint(1, 6)

    def _advance(self) -> None:
        self.current = (self.current + 1) % len(self.players)
        if self.current == 0:
            self.turn += 1

    def _move(self, acts: list[dict], pi: int, steps: int) -> None:
        p = self.players[pi]
        p.position = (p.position + steps) % N
        acts.append({"fx": "move", "p": pi, "steps": steps, "pos": p.position})

    def _resolve_space(self, acts: list[dict], pi: int, depth: int) -> None:
        if depth > MAX_CHAIN:
            return
        p = self.players[pi]
        t = BOARD[p.position]
        name = SPACE_NAME[t]
        if t in ("S", "G"):
            p.gems += 1
            acts.append({"fx": "gem", "p": pi, "gems": p.gems,
                         "toast": [name, f"獲得 1 顆寶石！目前 {p.gems}"],
                         "log": f"{p.name} 在{name}獲得寶石 → {p.gems}"})
        elif t == "E":
            if self.use_events:
                card = self.rng.choice(EVENTS)
                acts.append({"fx": "card", "p": pi, "title": card["title"], "desc": card["desc"]})
                self._resolve_event(acts, pi, card, depth)
            else:
                acts.append({"fx": "none", "p": pi, "log": f"{p.name} 停在遺跡謎語（機關沉睡）"})
        elif t == "T":
            if p.gems > 0:
                p.gems -= 1
                acts.append({"fx": "trap", "p": pi, "gems": p.gems,
                             "toast": [name, f"被濃霧困住，失去 1 顆寶石。目前 {p.gems}"],
                             "log": f"{p.name} 失去 1 顆 → {p.gems}"})
            else:
                acts.append({"fx": "trap", "p": pi, "gems": p.gems,
                             "toast": [name, "濃霧散去——幸好你身上沒有寶石可失去。"]})
        elif t == "R":
            p.skip_next = True
            acts.append({"fx": "rest", "p": pi, "toast": [name, "坐下歇腳，下個回合跳過。"],
                         "log": f"{p.name} 休息，下回合跳過"})
        elif t == "D":
            acts.append({"fx": "toast", "p": pi, "toast": [name, "風把命運再拋一次，立刻再擲！", 1400]})
            extra = self._roll()
            acts.append({"fx": "dice", "p": pi, "v": extra, "log": f"{p.name} 在祭壇再擲出 {extra} 點"})
            self._move(acts, pi, extra)
            self._resolve_space(acts, pi, depth + 1)
        else:
            acts.append({"fx": "none", "p": pi, "log": f"{p.name} 停在{name}"})

    def _resolve_event(self, acts: list[dict], pi: int, card: dict, depth: int) -> None:
        p = self.players[pi]
        eff, val = card["effect"], card["value"]
        if eff == "gain":
            p.gems += val
            acts.append({"fx": "gem", "p": pi, "gems": p.gems, "log": f"{p.name}「{card['title']}」+{val}"})
        elif eff == "lose":
            lost = min(val, p.gems)
            p.gems -= lost
            acts.append({"fx": "sync", "p": pi, "gems": p.gems, "log": f"{p.name}「{card['title']}」-{lost}"})
        elif eff == "move":
            acts.append({"fx": "sync", "p": pi,
                         "log": f"{p.name}「{card['title']}」{'前進' if val > 0 else '後退'} {abs(val)} 格"})
            self._move(acts, pi, val)
            self._resolve_space(acts, pi, depth + 1)
        elif eff == "skip":
            p.skip_next = True
            acts.append({"fx": "rest", "p": pi, "log": f"{p.name}「{card['title']}」下回合跳過"})
        elif eff == "reroll":
            extra = self._roll()
            acts.append({"fx": "dice", "p": pi, "v": extra, "log": f"{p.name} 再擲出 {extra} 點"})
            self._move(acts, pi, extra)
            self._resolve_space(acts, pi, depth + 1)
        elif eff == "steal":
            victims = [i for i, q in enumerate(self.players) if i != pi and q.gems > 0]
            if victims:
                vi = self.rng.choice(victims)
                v = self.players[vi]
                v.gems -= val
                p.gems += val
                acts.append({"fx": "gem", "p": pi, "gems": p.gems, "other": vi, "other_gems": v.gems,
                             "toast": ["叢林盜賊", f"從 {v.name} 手中偷到 1 顆寶石！"],
                             "log": f"{p.name} 偷了 {v.name} 1 顆"})
            else:
                acts.append({"fx": "toast", "p": pi, "toast": ["叢林盜賊", "大家的口袋都是空的，盜賊空手而回。"]})
        elif eff == "share":
            for q in self.players:
                q.gems += val
            acts.append({"fx": "gem", "p": pi, "gems": p.gems,
                         "all_gems": [q.gems for q in self.players],
                         "log": f"遺跡共鳴：所有人 +{val}"})
        else:
            acts.append({"fx": "none", "p": pi})

    def _check_winner(self) -> int | None:
        cur = self.players[self.current]
        if cur.gems >= self.win:
            return self.current
        for i, q in enumerate(self.players):
            if q.gems >= self.win:
                return i
        return None

    def _story_beat(self, acts: list[dict]) -> None:
        mx = max(p.gems for p in self.players)
        for i in range(len(self.beats) - 1, -1, -1):
            b = self.beats[i]
            if not b["done"] and mx >= b["need"]:
                for x in self.beats[: i + 1]:
                    x["done"] = True
                acts.append({"fx": "beat", "toast": ["📖 島上傳聞", b["text"], 3800, True]})
                break

    def _finish(self, acts: list[dict], wi: int) -> None:
        w = self.players[wi]
        self.game_over = True
        self.winner = wi
        ranking = sorted(({"name": p.name, "seat": p.seat, "gems": p.gems} for p in self.players),
                         key=lambda r: -r["gems"])
        acts.append({"fx": "win", "p": wi, "log": f"🎉 {w.name} 成為新的島主！",
                     "title": f"{w.name} 成為島主！", "text": ending_text(w.name, w.gems),
                     "ranking": ranking})
