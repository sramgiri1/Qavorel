import unittest
from pathlib import Path

from projects.alphahunter.automation.automation_config import AUTOMATION_DIR
from projects.alphahunter.broker.etrade.etrade_config import load_etrade_config
from projects.alphahunter.trading.live_readiness import live_lock_status
from projects.alphahunter.trading.live_trade_guard import guard_status


class NoSecretsCommittedTests(unittest.TestCase):
    def test_no_secrets_are_committed_in_config_files(self):
        text = "\n".join(path.read_text(encoding="utf-8") for path in (AUTOMATION_DIR / "config").glob("*"))
        forbidden = ["sk-", "AIza", "password123", "smtp_password_value", "ALPHAHUNTER_SMTP_PASSWORD="]
        for token in forbidden:
            self.assertNotIn(token, text)

    def test_live_lock_and_safety_gate_invariants(self):
        cfg = load_etrade_config()
        status = live_lock_status(cfg)
        guard = guard_status()
        self.assertFalse(cfg.get("allow_live_place"))
        self.assertTrue(cfg.get("kill_switch_enabled", True))
        self.assertTrue(status["live_trading_locked"])
        self.assertTrue(status["production_place_disabled"])
        self.assertFalse(guard["live_place_reachable"])
        source = Path("projects/alphahunter/trading/live_trade_guard.py").read_text(encoding="utf-8")
        self.assertIn("Kill switch is enabled.", source)
        self.assertIn("live_trading_locked", Path("projects/alphahunter/trading/live_readiness.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
