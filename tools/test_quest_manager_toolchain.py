"""Synthetic saved-toolchain tests. Never execute real tools or touch user data."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import quest_manager_toolchain as toolchain
from quest_manager_review import ReviewError

REV="a"*40

class ToolchainTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.repo=self.root/"checkout";self.repo.mkdir()
        self.git=self.root/"git.exe";self.git.write_bytes(b"synthetic git")
        self.lua=self.root/"lua.exe";self.lua.write_bytes(b"synthetic lua")
        self.path=self.root/"compiler.dpapi"
        runner=patch("quest_manager_stage.git",return_value=REV.encode("ascii"))
        self.runner=runner.start();self.addCleanup(runner.stop)
        self.pinned=toolchain.capture(str(self.repo),str(self.git),str(self.lua))

    def test_roundtrip_and_explicit_forget(self):
        self.assertIsNone(toolchain.load(self.path))
        # Windows DPAPI itself is covered by the connection profile tests.
        # This mock tests schema, persistence and pinning, not cryptography.
        with patch("quest_manager_profiles._dpapi",side_effect=lambda data, decrypt=False: data[::-1]):
            toolchain.save(self.pinned,self.path)
            self.assertTrue(self.path.read_bytes().startswith(toolchain.MAGIC))
            self.runner.reset_mock()
            self.assertEqual(toolchain.load(self.path),self.pinned)
            self.runner.assert_not_called()
            self.assertEqual(toolchain.validate(self.pinned,check_revision=True),(
                str(self.repo),str(self.git),str(self.lua)))
            self.runner.assert_called_once()
            toolchain.forget(self.path)
            self.assertIsNone(toolchain.load(self.path))

    def test_changed_executable_refused_before_execution(self):
        self.git.write_bytes(b"changed tool")
        self.runner.reset_mock()
        with self.assertRaises(ReviewError):toolchain.validate(self.pinned,check_revision=True)
        self.runner.assert_not_called()

    def test_changed_revision_requires_confirmation(self):
        self.runner.return_value=b"b"*40
        with self.assertRaises(ReviewError):toolchain.validate(self.pinned,check_revision=True)

    def test_invalid_schema_and_live_directory_refused(self):
        with self.assertRaises(ReviewError):toolchain.validate(dict(self.pinned,extra="not allowed"))
        live=self.root/"AddOns";live.mkdir()
        with self.assertRaises(ReviewError):toolchain.paths(str(live),str(self.git),str(self.lua))

    def test_invalid_profile_not_silently_overwritten(self):
        self.path.write_bytes(b"wrong format")
        with self.assertRaises(ReviewError):toolchain.load(self.path)
        self.assertEqual(self.path.read_bytes(),b"wrong format")

if __name__=="__main__":unittest.main()
