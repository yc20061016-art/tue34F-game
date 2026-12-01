import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

import game
import server


class EngineTests(unittest.TestCase):
    def test_create_validation(self):
        with self.assertRaises(ValueError):
            game.Game.create(["a"])
        with self.assertRaises(ValueError):
            game.Game.create(["a", "b"], mode="nope")

    def test_names_trimmed_and_defaulted(self):
        g = game.Game.create(["", "  " + "長" * 20], seed=1)
        names = sorted(p.name for p in g.players)
        self.assertIn("勇士1", names)
        self.assertTrue(all(len(n) <= game.MAX_NAME_LEN for n in names))

    def test_seed_is_deterministic(self):
        a = game.Game.create(["a", "b", "c"], seed=7)
        b = game.Game.create(["a", "b", "c"], seed=7)
        self.assertEqual([p.name for p in a.players], [p.name for p in b.players])
        self.assertEqual(a.roll_turn(), b.roll_turn())

    def test_full_games_always_terminate_with_valid_state(self):
        for mode in game.MODES:
            for seed in range(60):
                g = game.Game.create(["a", "b", "c", "d"], mode, seed=seed)
                for _ in range(3000):
                    if g.game_over:
                        break
                    acts = g.roll_turn()
                    for p in g.players:
                        self.assertGreaterEqual(p.gems, 0)
                        self.assertTrue(0 <= p.position < game.N)
                    for a in acts:
                        self.assertIn("fx", a)
                self.assertTrue(g.game_over, f"{mode} seed {seed} 未結束")
                self.assertGreaterEqual(max(p.gems for p in g.players), g.win)
                self.assertIsNotNone(g.winner)
                self.assertEqual(acts[-1]["fx"], "win")

    def test_simple_mode_has_no_cards(self):
        for seed in range(30):
            g = game.Game.create(["a", "b"], "simple", seed=seed)
            while not g.game_over:
                self.assertNotIn("card", [a["fx"] for a in g.roll_turn()])

    def test_rest_skips_next_turn(self):
        g = game.Game.create(["a", "b"], seed=1)
        g.players[g.current].skip_next = True
        who = g.current
        acts = g.roll_turn()
        self.assertEqual(acts[0]["fx"], "standup")
        self.assertFalse(g.players[who].skip_next)
        self.assertNotEqual(g.current, who)

    def test_cannot_roll_after_game_over(self):
        g = game.Game.create(["a", "b"], seed=3)
        while not g.game_over:
            g.roll_turn()
        with self.assertRaises(RuntimeError):
            g.roll_turn()

    def test_trap_never_goes_negative(self):
        g = game.Game.create(["a", "b"], seed=1)
        p = g.players[0]
        p.position = game.BOARD.index("T")
        acts = []
        g._resolve_space(acts, 0, 0)
        self.assertEqual(p.gems, 0)


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def call(self, path, body=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_flow(self):
        code, st = self.call("/api/new", {"names": ["甲", "乙"], "mode": "normal"})
        self.assertEqual(code, 200)
        gid = st["game_id"]
        code, res = self.call("/api/roll", {"game_id": gid})
        self.assertEqual(code, 200)
        self.assertTrue(res["actions"])
        code, st2 = self.call(f"/api/state?game_id={gid}")
        self.assertEqual(st2["turn"], res["state"]["turn"])

    def test_errors(self):
        self.assertEqual(self.call("/api/roll", {"game_id": "nope"})[0], 404)
        self.assertEqual(self.call("/api/new", {"names": ["a"]})[0], 400)
        self.assertEqual(self.call("/api/new", {"names": "x"})[0], 400)
        self.assertEqual(self.call("/nothing")[0], 404)

    def test_index_served(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/") as r:
            self.assertIn("寶石島", r.read().decode())


if __name__ == "__main__":
    unittest.main()
