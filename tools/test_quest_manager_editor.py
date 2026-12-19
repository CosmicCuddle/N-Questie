import copy
import unittest
from quest_manager_editor import Drafts, original, draft, ReviewError

def fixture():
    return {"id": 2001, "status": "Review required", "source": {"ID": "2001",
            "LogTitle": "Original", "LogDescription": "Quest text", "MinLevel": "12"},
            "objectives": [{"id": 7, "count": 3}]}

class EditorTests(unittest.TestCase):
    def test_text_draft_isolated(self):
        record = fixture()
        before = copy.deepcopy(record)
        fields = original(record)
        self.assertIsNone(draft(record, fields))
        fields["LogTitle"] = "New title"
        candidate = draft(record, fields)
        self.assertEqual(set(candidate["changes"]), {"LogTitle"})
        self.assertFalse(candidate["generationApproved"])
        self.assertEqual(record, before)

    def test_protection_and_validation(self):
        record = fixture()
        fields = original(record)
        for change in (dict(LogTitle=" "), dict(LogDescription=chr(0)),
                       dict(LogDescription="x"*65536), dict(MinLevel=1), dict(ID=2)):
            with self.assertRaises(ReviewError):
                draft(record, dict(fields, **change))
        for qid in (30000, 30041, 66012):
            with self.assertRaises(ReviewError):
                original(dict(record, id=qid, source=dict(record["source"], ID=str(qid))))
        with self.assertRaises(ReviewError):
            original(dict(record, status="Unverified"))

    def test_draft_lifecycle(self):
        record = fixture()
        fields = dict(original(record), LogTitle="Candidate")
        store = Drafts()
        result = store.put(record, fields)
        result["fields"]["LogTitle"] = "Mutated copy"
        self.assertEqual(store.get(record)["fields"]["LogTitle"], "Candidate")
        with self.assertRaises(ReviewError):
            store.put(record, dict(fields, LogTitle=""))
        self.assertEqual(len(store), 1)
        store.put(record, original(record))
        self.assertEqual(len(store), 0)
        store.put(record, fields)
        store.discard(record)
        self.assertEqual(len(store), 0)
        store.put(record, fields)
        store.clear()
        self.assertEqual(len(store), 0)
