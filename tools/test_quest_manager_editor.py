import copy
import unittest
from quest_manager_editor import Drafts, original, draft, ReviewError, SLOTS

def fixture():
    slots = {f: "0" for _, entry, count in SLOTS for f in (entry, count)}
    slots.update(RequiredNpcOrGo1="-7", RequiredNpcOrGoCount1="3")
    return {"id": 2001, "status": "Review required", "source": {**slots, "ID": "2001",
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

    def test_typed_objectives(self):
        record = fixture()
        before = copy.deepcopy(record)
        fields = dict(original(record), RequiredNpcOrGo1="8", RequiredNpcOrGoCount1="4",
                      RequiredNpcOrGo2="-9", RequiredNpcOrGoCount2="1",
                      RequiredItemId1="7", RequiredItemCount1="2")
        candidate = draft(record, fields)
        self.assertEqual(candidate["proposedObjectives"], [
            {"type": "npc-credit", "id": 8, "count": 4, "sourceSlot": 1},
            {"type": "gameobject", "id": 9, "count": 1, "sourceSlot": 2},
            {"type": "item", "id": 7, "count": 2, "sourceSlot": 1}])
        self.assertTrue(candidate["objectiveEvidence"].startswith("Stale"))
        self.assertFalse(candidate["generationApproved"])
        self.assertEqual(record, before)
        cleared = draft(record, dict(original(record), RequiredNpcOrGo1=0, RequiredNpcOrGoCount1=0))
        self.assertEqual(cleared["proposedObjectives"], [])

    def test_invalid_objective_pairs(self):
        record = fixture()
        fields = original(record)
        for change in (dict(RequiredNpcOrGo1="1.5"), dict(RequiredNpcOrGo1=0),
                       dict(RequiredNpcOrGoCount1=65536), dict(RequiredNpcOrGoCount1=-1),
                       dict(RequiredNpcOrGo1=16777216), dict(RequiredNpcOrGo1=True),
                       dict(RequiredItemId1=-7, RequiredItemCount1=1),
                       dict(RequiredItemId1=7, RequiredItemCount1=0)):
            with self.assertRaises(ReviewError):
                draft(record, dict(fields, **change))
