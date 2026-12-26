import unittest
import tempfile
import zipfile
from pathlib import Path
from quest_manager_chains import discover,attach,FIELDS,discover_snapshot
from quest_manager_review import ReviewError

class ChainTests(unittest.TestCase):
    def fixture(self):
        quests=[{"ID":100,"RewardNextQuest":101},{"ID":101,"RewardNextQuest":0},{"ID":102,"RewardNextQuest":0}]
        addons=[{"ID":100,"PrevQuestID":0,"NextQuestID":0,"BreadcrumbForQuestId":0},
                {"ID":101,"PrevQuestID":-100,"NextQuestID":102,"BreadcrumbForQuestId":0},
                {"ID":102,"PrevQuestID":101,"NextQuestID":100,"BreadcrumbForQuestId":0},
                {"ID":103,"PrevQuestID":0,"NextQuestID":0,"BreadcrumbForQuestId":101},
                {"ID":66001,"PrevQuestID":102,"NextQuestID":999,"BreadcrumbForQuestId":0}]
        calls=[]
        def query(sql,params):
            calls.append((sql,params));values=set(params)
            rows=addons if "quest_template_addon" in sql else quests
            return [r for r in rows if any(v in values for v in r.values())]
        return query,calls
    def test_forward_reverse_breadcrumb_and_cycle(self):
        query,calls=self.fixture();ids,edges=discover([101],query)
        self.assertEqual(ids,[100,101,102,103,66001])
        self.assertIn((101,"PrevQuestID",-100),edges)
        self.assertIn((103,"BreadcrumbForQuestId",101),edges)
        self.assertNotIn((66001,"NextQuestID",999),edges)
        self.assertTrue(all(66001 not in p for _,p in calls))
        rows=attach([{"id":101,"status":"Review required"},{"id":66001,"status":"Excluded"}],[101],edges)
        self.assertTrue(rows[0]["chainEvidence"]["seed"])
        self.assertNotIn("chainEvidence",rows[1])
    def test_bound_and_unexpected_record(self):
        def too_many(sql,p):
            return [] if "quest_template_addon" in sql else [{"ID":i,"RewardNextQuest":100} for i in range(200,301)]
        with self.assertRaisesRegex(ReviewError,"exceeds 100"):
            discover([100],too_many)
        with self.assertRaises(ReviewError):
            discover([100],lambda sql,p:[{"ID":99,"RewardNextQuest":98}])
    def test_depth_limit_refuses_partial_chain(self):
        def query(sql,params):
            return [] if "quest_template_addon" in sql else [{"ID":q,"RewardNextQuest":q+1} for q in sorted(set(params))]
        with self.assertRaisesRegex(ReviewError,"depth limit"):
            discover([100],query)
    def test_excluded_only_no_query(self):
        self.assertEqual(discover([66001],lambda *_:self.fail("Unexpected query")),([66001],[]))

    def test_snapshot_chain_parity_and_protection(self):
        # Internal disposable archive; never distributed or executed as SQL.
        query,_=self.fixture()
        def section(table,rows):
            fields=("ID",*FIELDS[table])
            columns=",".join(chr(96)+f+chr(96) for f in fields)
            values=[ "(" + ",".join(str(r[f]) for f in fields) + ")" for r in rows ]
            return "INSERT INTO "+chr(96)+table+chr(96)+" ("+columns+") VALUES\n"+",\n".join(values)+";\n"
        quests=[{"ID":100,"RewardNextQuest":101},{"ID":101,"RewardNextQuest":0},{"ID":102,"RewardNextQuest":0}]
        addons=[{"ID":100,"PrevQuestID":0,"NextQuestID":0,"BreadcrumbForQuestId":0},
                {"ID":101,"PrevQuestID":-100,"NextQuestID":102,"BreadcrumbForQuestId":0},
                {"ID":102,"PrevQuestID":101,"NextQuestID":100,"BreadcrumbForQuestId":0},
                {"ID":103,"PrevQuestID":0,"NextQuestID":0,"BreadcrumbForQuestId":101},
                {"ID":66001,"PrevQuestID":102,"NextQuestID":999,"BreadcrumbForQuestId":0}]
        content=section("quest_template",quests)+section("quest_template_addon",addons)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"snapshot.zip"
            with zipfile.ZipFile(path,"w") as archive:
                archive.writestr("internal.sql",content)
            before=path.read_bytes()
            self.assertEqual(discover_snapshot([101],path),discover([101],query))
            self.assertEqual(path.read_bytes(),before)
            with self.assertRaisesRegex(ReviewError,"cancelled"):
                discover_snapshot([101],path,lambda: True)
            self.assertEqual(discover_snapshot([66001],path),([66001],[]))
            with zipfile.ZipFile(path,"w") as archive:
                archive.writestr("internal.sql",section("quest_template",quests))
            with self.assertRaisesRegex(ReviewError,"tables not observed"):
                discover_snapshot([101],path)
            with zipfile.ZipFile(path,"w") as archive:
                archive.writestr("internal.sql",content+section("quest_template",quests))
            with self.assertRaisesRegex(ReviewError,"duplicate"):
                discover_snapshot([101],path)

    def test_snapshot_chain_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"snapshot.zip"
            content="INSERT INTO `quest_template` (`ID`,`RewardNextQuest`) VALUES\n"+",\n".join(
                f"({q},100)" for q in range(200,301))+";\n"
            content+="INSERT INTO `quest_template_addon` (`ID`,`PrevQuestID`,`NextQuestID`,`BreadcrumbForQuestId`) VALUES\n(100,0,0,0);\n"
            with zipfile.ZipFile(path,"w") as archive:
                archive.writestr("internal.sql",content)
            with self.assertRaisesRegex(ReviewError,"exceeds 100"):
                discover_snapshot([100],path)
