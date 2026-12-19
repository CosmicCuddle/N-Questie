import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from quest_manager_db import ConnectionInput
from quest_manager_profiles import (save, load, forget, supported, endpoint, ReviewError, MAGIC,
                                    requires_reentry, verified_review)


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        self.ca = root / "fixture.pem"
        self.ca.write_text("synthetic local test CA path")
        self.target = root / "connection.dpapi"
        self.profile = ConnectionInput("fixture.local", 3306, "world_test",
                                       "fixture_user", str(self.ca), "fixture-unique-secret-74912")

    @unittest.skipUnless(os.name == "nt", "Real Windows DPAPI required")
    def test_windows_roundtrip_and_forget(self):
        save(self.profile, self.target)
        data = self.target.read_bytes()
        self.assertTrue(data.startswith(MAGIC))
        for secret in (self.profile.password, self.profile.host, self.profile.user):
            self.assertNotIn(secret.encode(), data)
        self.assertEqual(load(self.target), self.profile)
        changed = ConnectionInput("fixture.local", 3307, "world_test", "fixture_user",
                                  str(self.ca), "replacement-unique-secret")
        self.assertNotEqual(endpoint(self.profile), endpoint(changed))
        save(changed, self.target)
        self.assertEqual(load(self.target), changed)
        self.assertFalse(list(self.target.parent.glob(".connection-*.tmp")))
        forget(self.target)
        self.assertFalse(self.target.exists())
        with self.assertRaises(ReviewError):
            load(self.target)

    @unittest.skipUnless(os.name == "nt", "Real Windows DPAPI required")
    def test_tampering_rejected(self):
        save(self.profile, self.target)
        blob = bytearray(self.target.read_bytes())
        blob[-1] ^= 0x80
        self.target.write_bytes(blob)
        with self.assertRaises(ReviewError):
            load(self.target)

    def test_reentry_and_excluded_only_guard(self):
        from dataclasses import replace
        self.assertFalse(verified_review([]))
        self.assertFalse(verified_review([{"status": "Excluded"}]))
        self.assertFalse(verified_review([{"status": "Unverified"}]))
        self.assertTrue(verified_review([{"status": "Excluded"}, {"status": "Review required"}]))
        self.assertFalse(requires_reentry(self.profile, None))
        self.assertFalse(requires_reentry(self.profile, self.profile))
        for change in (dict(host="other.local"), dict(port=3307), dict(database="other"),
                       dict(user="other"), dict(ca="other.pem")):
            candidate = replace(self.profile, **change)
            self.assertTrue(requires_reentry(candidate, self.profile))
            self.assertFalse(requires_reentry(replace(candidate, password="new"), self.profile))

    def test_no_plaintext_fallback_and_failed_replace(self):
        self.target.write_bytes(b"existing")
        with patch("quest_manager_profiles.supported", return_value=False):
            with self.assertRaises(ReviewError):
                save(self.profile, self.target)
        self.assertEqual(self.target.read_bytes(), b"existing")
        with self.assertRaises(ReviewError):
            load(self.target)
        with patch("quest_manager_profiles._dpapi", return_value=b"synthetic-ciphertext"), \
             patch("quest_manager_profiles.os.replace", side_effect=OSError("private path")):
            with self.assertRaises(ReviewError) as error:
                save(self.profile, self.target)
        self.assertNotIn("private path", str(error.exception))
        self.assertEqual(self.target.read_bytes(), b"existing")
        self.assertFalse(list(self.target.parent.glob(".connection-*.tmp")))
