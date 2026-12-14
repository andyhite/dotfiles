import json
import tomllib
import unittest
from pathlib import Path

SEEDS = Path(__file__).resolve().parents[1] / "common/seeds"


class T(unittest.TestCase):
    def test_claude_seed_is_portable(self):
        d = json.loads((SEEDS / ".claude/settings.json").read_text())
        self.assertLessEqual(set(d), {"tui", "agentPushNotifEnabled", "inputNeededNotifEnabled"})

    def test_codex_seed_is_portable(self):
        text = (SEEDS / ".codex/config.toml").read_text()
        d = tomllib.loads(text)
        self.assertLessEqual(set(d), {"model", "model_reasoning_effort", "approval_policy", "sandbox_mode", "service_tier"})
        self.assertNotIn("/Users/", text)


if __name__ == "__main__":
    unittest.main()
