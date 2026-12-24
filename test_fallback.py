import json
import tempfile
from pathlib import Path
from unittest import TestCase

from configure import digest
from fallback import TARGET, encode, switch

CODEX = "codex/" + "a" * 64
CLAUDE = "claude/" + digest(b"org:user")


class FallbackTests(TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Path(directory.name)
        self.rules = self.store / ".routing/rules.json"
        self.rules.parent.mkdir()
        (self.store / "claude").mkdir()
        (self.store / "claude/secondary.json").write_bytes(b"credentials")
        self.meta(digest(b"credentials"))
        routing = {
            "groups": [{"name": "ci", "accounts": [CODEX]}],
            "policies": [{"name": "ocr", "accounts": [], "groups": ["ci"]}],
            "aliases": [
                {"name": "ocr", "policy": "ocr", "models": ["codex/example-primary"]}
            ],
            "unmatched": "deny",
        }
        self.rules.write_text(
            encode({"version": digest(encode(routing).encode()), "routing": routing})
        )
        self.original = self.rules.read_bytes()

    def meta(self, credentials):
        (self.store / "claude/secondary.meta.json").write_text(
            json.dumps({"accountId": "org:user", "credsDigest": credentials})
        )

    def test_on_puts_claude_after_codex_with_a_valid_checksum(self):
        self.assertTrue(switch(True, self.store))
        document = json.loads(self.rules.read_bytes())
        routing = document["routing"]
        self.assertEqual(routing["groups"][0]["accounts"], [CODEX, CLAUDE])
        self.assertEqual(
            routing["aliases"][0]["models"], ["codex/example-primary", TARGET]
        )
        self.assertEqual(document["version"], digest(encode(routing).encode()))
        self.assertEqual(self.rules.stat().st_mode & 0o777, 0o600)

    def test_off_restores_the_original_rules_without_the_login(self):
        switch(True, self.store)
        (self.store / "claude/secondary.meta.json").unlink()
        self.assertTrue(switch(False, self.store))
        self.assertEqual(self.rules.read_bytes(), self.original)

    def test_repeating_a_switch_changes_nothing(self):
        self.assertFalse(switch(False, self.store))
        switch(True, self.store)
        self.assertFalse(switch(True, self.store))

    def test_stale_login_leaves_the_rules_alone(self):
        self.meta(digest(b"older"))
        with self.assertRaisesRegex(RuntimeError, "stale"):
            switch(True, self.store)
        self.assertEqual(self.rules.read_bytes(), self.original)

    def test_edited_rules_are_refused(self):
        self.rules.write_bytes(self.original.replace(b"deny", b"unmanaged"))
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            switch(True, self.store)
