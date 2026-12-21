import unittest
from engine import fresh, tick, INITIAL, ai_agents

class EngineTests(unittest.TestCase):
    def test_warmup_and_buy_and_sell(self):
        state = fresh()
        for i in range(11):
            tick(state, 100+i, f"{i:02}")
        self.assertEqual(state["quantity"], 0)
        tick(state, 111, "11")
        self.assertGreater(state["quantity"], 0)
        self.assertEqual(len(state["trades"]), 1)
        self.assertAlmostEqual(state["cash"], INITIAL*.9)
        tick(state, 90, "12")
        self.assertEqual(state["quantity"], 0)
        self.assertEqual(state["trades"][-1]["side"], "SELL")
        self.assertLess(state["equity"], INITIAL)
    def test_duplicate_and_invalid(self):
        s = fresh()
        tick(s, 100, "01")
        tick(s, 110, "01")
        self.assertEqual(len(s["prices"]), 1)
        with self.assertRaises(ValueError):
            tick(s, float("nan"), "02")
    def test_no_negative_cash(self):
        state = fresh()
        for i in range(50):
            tick(state, 100+i, f"{i:02}")
        self.assertGreaterEqual(state["cash"], 0)
        self.assertEqual(len(state["trades"]), 1)
    def test_ai_advisory_and_missing_secret(self):
        state = fresh()
        tick(state, 100, "01")
        calls = []
        def fake(key, role, context):
            calls.append(role)
            return "Begrenzte Daten; Test only."
        ai_agents(state, "fake-key", fake)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(a["status"] == "completed" for a in state["agents"] if a["name"].startswith("KI-")))
        self.assertEqual(state["cash"], INITIAL)
        self.assertEqual(state["trades"], [])
        tick(state, 101, "02")
        ai_agents(state, None, fake)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(a["status"] == "offline" for a in state["agents"] if a["name"].startswith("KI-")))
if __name__ == "__main__":
    unittest.main()
