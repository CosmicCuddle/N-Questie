import tempfile
import unittest
from pathlib import Path
from quest_manager_editor import Drafts, original, ReviewError
from quest_manager_objective_review import review, direct_ids, format_report
from test_quest_manager_editor import fixture
from test_quest_manager_effective_titles import fixture_log

class ObjectiveReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "m0.log"
        self.row = fixture()
        self.row["id"], self.row["source"]["ID"] = 2002, "2002"
        self.store = Drafts()
        self.store.put(self.row, dict(original(self.row), RequiredNpcOrGo1=8,
                                      RequiredNpcOrGoCount1=3))

    def log(self, hidden=False):
        lines = fixture_log(hidden=hidden).splitlines()
        for i, line in enumerate(lines):
            if line.startswith("NQ_STAGE3_STRUCT 1 "):
                cols = line.split(" ", 2)[2].split("|")
                cols[5] = "7"
                cols[8] = "8:9"
                lines[i] = "NQ_STAGE3_STRUCT 1 " + "|".join(cols)
        self.path.write_text(chr(10).join(lines), encoding="utf-8")

    def test_comparison_does_not_approve(self):
        self.log()
        result = review([self.row], self.store, self.path)["records"][0]
        self.assertFalse(result["generationApproved"])
        self.assertEqual(result["originalComparison"]["gameobject"]["status"], "Ordered direct IDs match")
        self.assertEqual(result["draftComparison"]["npc-credit"]["status"], "Direct IDs differ - review required")
        self.assertEqual(result["effectiveComplexObjectives"]["killCredit"], "8:9")
        self.assertEqual(result["unobservedTemplates"], [{"type": "npc-credit", "id": 8}])

    def test_hidden_and_malformed(self):
        self.log(hidden=True)
        result = review([self.row], self.store, self.path)["records"][0]
        self.assertIn("blocked", result["status"])
        self.assertNotIn("draftComparison", result)
        for value in ("0", "-7", "a", "16777216", "1,,2"):
            with self.assertRaises(ReviewError):
                direct_ids(value)
        self.assertEqual(direct_ids("7,7,8"), [7,7,8])

    def test_readable_report_preserves_warnings(self):
        self.log()
        report = review([self.row], self.store, self.path)
        text = format_report(report)
        self.assertIn("Nothing is approved for generation", text)
        self.assertIn("NPC credit", text)
        self.assertIn("8 × 3 (slot 1)", text)
        self.assertIn("Complex killCredit evidence: 8:9", text)
        self.assertIn("Template not observed", text)
        self.assertIn(report["evidenceSha256"], text)
