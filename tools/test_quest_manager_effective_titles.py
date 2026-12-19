import tempfile
import unittest
from pathlib import Path
from quest_manager_effective_titles import read_index, verify_titles
from quest_manager_editor import Drafts, original, ReviewError
from test_quest_manager_editor import fixture

def fixture_log(name="Original", hidden=False, absent=()):
    count = int(hidden)
    row = "2002|" + name.encode("utf-8").hex() + "|" + "|".join(["-"]*20)
    return "\n".join([
        f"NQ_STAGE3_INDEX static_hidden_present count={count} ranges={count}",
        *(["NQ_STAGE3_RANGES static_hidden_present 2002"] if hidden else []),
        "NQ_STAGE3_END static_hidden_present",
        f"NQ_STAGE3_INDEX static_hidden_absent count={len(absent)} ranges={len(absent)}",
        *(["NQ_STAGE3_RANGES static_hidden_absent "+",".join(map(str,absent))] if absent else []),
        "NQ_STAGE3_END static_hidden_absent",
        "NQ_STAGE3_STRUCT_INDEX count=1 columns=22 version=1",
        "NQ_STAGE3_STRUCT 1 "+row,
        "NQ_STAGE3_STRUCT_END count=1",
        "[validate-335] PASS: 673 checks"])

class EffectiveTitlesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "validate.log"
        self.row = fixture()
        self.row["id"], self.row["source"]["ID"] = 2002, "2002"
        self.drafts = Drafts()
        self.drafts.put(self.row, dict(original(self.row), LogTitle="New title"))

    def test_complete_log_and_title_match(self):
        self.path.write_text(fixture_log(original(self.row)["LogTitle"]), encoding="utf-8")
        names, hidden, digest = read_index(self.path)
        self.assertEqual(names[2002], original(self.row)["LogTitle"])
        self.assertEqual(hidden, set())
        self.assertEqual(verify_titles([self.row], self.drafts, self.path), digest)

    def test_hidden_or_mismatch_refused(self):
        for log in (fixture_log("Different"), fixture_log(original(self.row)["LogTitle"], True)):
            self.path.write_text(log, encoding="utf-8")
            with self.assertRaises(ReviewError):
                verify_titles([self.row], self.drafts, self.path)

    def test_incomplete_or_malformed_log_refused(self):
        good = fixture_log()
        for log in (good.split("[validate-335]")[0], good.replace("STRUCT 1 ", "STRUCT 2 "),
                    good.replace("columns=22", "columns=23"),
                    good.replace("END count=1", "END count=2"),
                    good.replace("present count=0", "present count=1")):
            self.path.write_text(log, encoding="utf-8")
            with self.assertRaises(ReviewError):
                read_index(self.path)

    def test_absent_blacklist_required_and_consistent(self):
        good = fixture_log(absent=(920301,))
        self.path.write_text(good,encoding="utf-8")
        self.assertEqual(read_index(self.path,include_absent=True)[1],{920301})
        for bad in (chr(10).join(l for l in good.splitlines() if "static_hidden_absent" not in l),
                    good.replace("static_hidden_absent 920301","static_hidden_absent 2002"),
                    good.replace("static_hidden_absent count=1 ranges=1","static_hidden_absent count=1 ranges=2")):
            self.path.write_text(bad,encoding="utf-8")
            with self.assertRaises(ReviewError):
                read_index(self.path,include_absent=True)
