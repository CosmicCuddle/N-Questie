import unittest
from quest_manager_conditions import FIELDS, collect_conditions, ReviewError


def row(**kw):
    return dict(dict.fromkeys(FIELDS, 0), SourceTypeOrReferenceId=19,
                SourceEntry=100, ScriptName="", **kw)


class ConditionTests(unittest.TestCase):
    def test_scope_negation_and_groups(self):
        records = [{"id": 100, "status": "Review required", "issues": []},
                   {"id": 101, "status": "Review required", "issues": []},
                   {"id": 30000, "status": "Excluded"}]
        def query(sql, params):
            self.assertIn("SourceTypeOrReferenceId=%s", sql)
            self.assertEqual(params, (19, 100, 101))
            return [row(ElseGroup=2, ConditionTypeOrReference=-1),
                    row(ConditionTypeOrReference=8, ConditionValue1=66012, NegativeCondition=1),
                    row(ElseGroup=1, ConditionTypeOrReference=8, ConditionValue1=66003)]
        collect_conditions(records, query)
        a = records[0]["conditionEvidence"]
        self.assertEqual([r["raw"]["ElseGroup"] for r in a["rows"]], [0, 1, 2])
        self.assertFalse(a["rows"][0]["rewardedRequired"])
        self.assertTrue(a["rows"][1]["rewardedRequired"])
        self.assertEqual(a["rows"][2]["interpretation"], "reference template unresolved")
        self.assertEqual(a["eligibility"], "unverified")
        self.assertEqual(records[1]["conditionEvidence"]["status"], "No direct rows observed")
        self.assertNotIn("conditionEvidence", records[2])

    def test_noncanonical_and_scope_rejection(self):
        records = [{"id": 100, "status": "Review required", "issues": []}]
        a = row(ConditionTypeOrReference=8, ConditionValue1=66003, ConditionTarget=1)
        collect_conditions(records, lambda *_: [a])
        self.assertNotIn("rewardedRequired", records[0]["conditionEvidence"]["rows"][0])
        for bad in (dict(a, SourceEntry=999), dict(a, SourceTypeOrReferenceId=1),
                    dict(a, NegativeCondition=2), {"SourceEntry": 100}):
            with self.assertRaises(ReviewError):
                collect_conditions(records, lambda *_: [bad])
