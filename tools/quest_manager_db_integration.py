"""CI-only synthetic world fixture. Never point this script at a live server."""
import os
import copy
import tempfile
import socket
import struct
import subprocess
import threading
import time
from dataclasses import replace
from pathlib import Path
from pymysql.constants import CLIENT
from quest_manager_db import ConnectionInput, read_world, strict_driver_connection, ReviewError
from quest_manager_review import QUEST_FIELDS, ADDON_FIELDS, LINKS
from quest_manager_dependencies import SPAWN_FIELDS, NPC_FIELDS, ITEM_FIELDS
from quest_manager_loot import FIELDS as LOOT_FIELDS
from quest_manager_conditions import FIELDS as CONDITION_FIELDS


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def rejected(call, expected):
    try:
        call()
    except ReviewError as error:
        require(expected in str(error), "Wrong rejection: " + str(error))
    else:
        raise AssertionError("Unsafe connection accepted")


def sql_fixture():
    # Only synthetic test data. The admin connection is local to the
    # disposable labelled Docker container, not the manager.
    out = ["CREATE DATABASE world_test;",
           "USE world_test;",
           "CREATE USER 'fixture_reader'@'%' IDENTIFIED BY 'fixture-only-reader';",
           "CREATE USER 'fixture_writer'@'%' IDENTIFIED BY 'fixture-only-writer';",
           "GRANT SELECT ON world_test.* TO 'fixture_reader'@'%';",
           "GRANT SELECT, UPDATE ON world_test.* TO 'fixture_writer'@'%';"]
    def table(name, fields, row):
        strings = {"LogTitle", "LogDescription", "name", "ScriptName"}
        defs = ",".join(f"\x60{k}\x60 " + ("VARCHAR(255)" if k in strings else "DOUBLE" if k.startswith("position_") or k=="orientation" else "BIGINT") + " NOT NULL" for k in fields)
        values = ",".join("'" + str(row.get(k, "")) + "'" if k in strings else str(row.get(k, 0)) for k in fields)
        out.append(f"CREATE TABLE {name} ({defs}) ENGINE=InnoDB;")
        if row:
            out.append(f"INSERT INTO {name} VALUES ({values});")
    table("quest_template", QUEST_FIELDS, dict(ID=2001, LogTitle="Synthetic fixture",
          LogDescription="Not live gameplay", MinLevel=12, QuestLevel=-1,
          RequiredNpcOrGo1=7, RequiredNpcOrGoCount1=8,
          RequiredNpcOrGo2=-7, RequiredNpcOrGoCount2=2,
          RequiredItemId1=7, RequiredItemCount1=3, StartItem=7))
    linked={f:0 for f in QUEST_FIELDS}
    linked.update(ID=2002,LogTitle="Synthetic linked quest",LogDescription="Not live gameplay",MinLevel=12,QuestLevel=13)
    values=",".join("'"+str(linked[f])+"'" if f in ("LogTitle","LogDescription") else str(linked[f]) for f in QUEST_FIELDS)
    out.append("INSERT INTO quest_template VALUES ("+values+");")
    for qid in (2004,66001):
        linked["ID"]=qid
        values=",".join("'"+str(linked[f])+"'" if f in ("LogTitle","LogDescription") else str(linked[f]) for f in QUEST_FIELDS)
        out.append("INSERT INTO quest_template VALUES ("+values+");")
    table("quest_template_addon", ADDON_FIELDS + ("BreadcrumbForQuestId",), {"ID": 2001, "NextQuestID": 2002})
    out.append("INSERT INTO quest_template_addon VALUES (2002,0,0,-2001,0,0,0,0,0),(2003,0,0,0,0,0,0,0,2002),(66001,0,0,2002,999,0,0,0,0);")
    for name in LINKS:
        table(name, ("id", "quest"), {"id": 7, "quest": 2001}
              if name in ("creature_queststarter", "gameobject_questender") else {})
    table("creature_template", NPC_FIELDS, dict(entry=7,name="NPC",lootid=12,minlevel=10,maxlevel=12,rank=1,faction=35,npcflag=2))
    table("gameobject_template", ("entry", "name", "type", "Data1"), {"entry": 7, "name": "Object", "type": 3, "Data1": 13})
    table("item_template", ITEM_FIELDS, {"entry":7,"name":"Item","startquest":2001,"class":12,"subclass":0})
    table("creature", SPAWN_FIELDS + ("id1", "id2", "id3"),
          dict(guid=22, id1=5, id2=7, map=0, zoneId=12, areaId=12, position_x=100, phaseMask=1, spawnMask=1))
    table("gameobject", SPAWN_FIELDS + ("id",), dict(guid=22, id=7, map=0, zoneId=12, areaId=12, position_y=200, phaseMask=1, spawnMask=1))
    table("creature_loot_template", LOOT_FIELDS,
          dict(Entry=12, Item=1, Reference=19, Chance=100, LootMode=1, MinCount=1, MaxCount=1))
    table("reference_loot_template", LOOT_FIELDS,
          dict(Entry=19, Item=7, Chance=100, LootMode=1, MinCount=1, MaxCount=1))
    table("gameobject_loot_template", LOOT_FIELDS,
          dict(Entry=13, Item=7, Chance=100, LootMode=1, MinCount=1, MaxCount=1))
    table("conditions", CONDITION_FIELDS, dict(SourceTypeOrReferenceId=19, SourceEntry=2001,
          ConditionTypeOrReference=8, ConditionValue1=66012, NegativeCondition=1))
    return "\n".join(out)


def no_tls_greeting(profile):
    """Real pinned driver against protocol greeting without SSL capability.
    Observe that it sends no auth packet to the synthetic loopback peer.
    """
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(10)
        received = []
        errors = []
        caps = CLIENT.PROTOCOL_41 | CLIENT.SECURE_CONNECTION | CLIENT.PLUGIN_AUTH | CLIENT.CONNECT_WITH_DB
        greeting = (b"\x0a8.4.0-fixture\x00" + struct.pack("<I", 1) + b"12345678\x00" +
                    struct.pack("<H", caps & 0xffff) + b"\x2d" + struct.pack("<H", 2) +
                    struct.pack("<H", caps >> 16) + b"\x15" + b"\x00"*10 +
                    b"abcdefghijkl\x00mysql_native_password\x00")
        def peer():
            try:
                client, _ = listener.accept()
                with client:
                    client.settimeout(5)
                    client.sendall(len(greeting).to_bytes(3, "little") + b"\x00" + greeting)
                    try:
                        received.append(client.recv(4096))
                    except ConnectionResetError:
                        received.append(b"")
            except Exception as exc:
                errors.append(type(exc).__name__)
        worker = threading.Thread(target=peer, daemon=True)
        worker.start()
        rejected(lambda: strict_driver_connection(replace(profile, host="127.0.0.1",
                 port=listener.getsockname()[1])), "TLS is required")
        worker.join(8)
        require(not worker.is_alive() and not errors and received == [b""],
                "TLS refusal must precede any authentication packet")
        print("NQ_MANAGER_NO_TLS_AUTH_PACKET_PASS")


def main():
    require(os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("RUNNER_OS") == "Linux",
            "Disposable GitHub Actions Linux fixture only")
    name = os.environ["NQ_FIXTURE_NAME"]
    expected = "nq-manager-fixture-" + os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"]
    require(name == expected, "Invalid disposable container name")
    label = subprocess.check_output(["docker", "inspect", "--format",
             '{{index .Config.Labels "nq.fixture"}}', name], text=True).strip()
    require(label == "true", "Not a disposable manager fixture")
    command = ["docker", "exec", "-i", name, "mysql", "-uroot", "-pfixture-only-root"]
    # The official image starts a temporary socket-only MySQL instance
    # during initialization. Socket SELECT 1 can succeed before shutdown.
    # Wait for the final TCP listener instead, then seed exactly once.
    for _ in range(60):
        test = subprocess.run(command + ["--protocol=TCP", "--host=127.0.0.1", "-e", "SELECT 1"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        if test.returncode == 0:
            break
        time.sleep(2)
    else:
        raise AssertionError("Disposable database final TCP listener did not initialise")
    result = subprocess.run(command, input=sql_fixture(), text=True, capture_output=True, timeout=60)
    if result.returncode:
        # Only report the numeric MySQL error/line, never SQL or credentials.
        import re
        error = re.search(r"ERROR (\d+)(?: \([A-Z0-9]+\))?(?: at line (\d+))?", result.stderr)
        detail = ("MySQL error " + error[1] + " at fixture line " + (error[2] or "unknown")) if error else "No numeric MySQL error"
        raise AssertionError("Disposable database seed failed: " + detail)
    print("NQ_MANAGER_FINAL_TCP_FIXTURE_READY")
    ca = str(Path(os.environ["RUNNER_TEMP"]) / "nq-manager-certs" / "ca.pem")
    profile = ConnectionInput("localhost", 33306, "world_test", "fixture_reader",
                              ca, "fixture-only-reader")
    no_tls_greeting(profile)
    rows = read_world(profile, [2001, 30000])
    require(rows[0]["status"] == "Review required" and rows[1]["status"] == "Excluded",
            "Direct synthetic review failed")
    deps = {(x["type"], x["id"]): x for x in rows[0]["dependencies"]}
    require(set(deps) == {("npc", 7), ("gameobject", 7), ("item", 7)}, "Typed dependency mismatch")
    require({k:int(deps["npc",7]["template"][k]) for k in ("minlevel","maxlevel","rank","faction","npcflag")}=={"minlevel":10,"maxlevel":12,"rank":1,"faction":35,"npcflag":2},"NPC provisioning metadata missing")
    require(int(deps["item",7]["template"]["class"])==12 and int(deps["item",7]["template"]["subclass"])==0,"Item provisioning metadata missing")
    require(int(deps["gameobject",7]["template"]["Data1"])==13,"Gameobject loot metadata missing")
    print("NQ_MANAGER_SOURCE_TEMPLATE_METADATA_PASS")
    require(deps["npc", 7]["spawns"][0]["raw"]["id2"] == 7, "Alternate spawn missing")
    require(int(deps["npc", 7]["spawns"][0]["raw"]["zoneId"]) == 12, "Stored zone missing")
    require(int(deps["gameobject", 7]["spawns"][0]["raw"]["areaId"]) == 12, "Stored area missing")
    require(deps["gameobject", 7]["spawns"][0]["coordinateStatus"] == "unconverted",
            "Unverified raw coordinate treated as converted")
    require({"type": "item", "id": 7} in rows[0]["relationships"]["starts"], "Item starter missing")
    candidates = rows[0]["lootEvidence"][0]["candidates"]
    require({(c["owner"]["type"], c["lootTemplate"]) for c in candidates} ==
            {("npc", 12), ("gameobject", 13)}, "Direct/reference loot owner mismatch")
    require(any(len(c["path"]) == 2 for c in candidates), "Reference path missing")
    print("NQ_MANAGER_REAL_LOOT_PASS")
    evidence = rows[0]["conditionEvidence"]
    require(evidence["eligibility"] == "unverified" and len(evidence["rows"]) == 1
            and evidence["rows"][0]["progressionQuestId"] == 66012
            and evidence["rows"][0]["rewardedRequired"] is False, "Condition evidence mismatch")
    print("NQ_MANAGER_REAL_CONDITIONS_PASS")
    chain=read_world(profile,[2001],discover_chain=True)
    require([r["id"] for r in chain]==[2001,2002,2003,66001],"Bounded chain discovery mismatch")
    require(chain[0]["chainEvidence"]["seed"] and any(e["rawValue"]==-2001 for e in chain[0]["chainEvidence"]["links"]),"Signed predecessor evidence missing")
    require(chain[1]["status"]=="Review required" and chain[1]["source"]["LogTitle"]=="Synthetic linked quest" and not chain[1]["chainEvidence"]["seed"],"Linked quest not imported")
    require(chain[2]["status"]=="Unverified" and chain[-1]["status"]=="Excluded","Missing/protected linked row mishandled")
    require(any(e["field"]=="BreadcrumbForQuestId" and e["sourceQuest"]==2003 for e in chain[1]["chainEvidence"]["links"]),"Breadcrumb evidence missing")
    print("NQ_MANAGER_REAL_CHAIN_DISCOVERY_PASS")
    from quest_manager_master import save as save_master
    from quest_manager_editor import Drafts
    from test_quest_manager_effective_titles import fixture_log
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory);master=root/"scan.nqmaster.json";log=root/"m0.log"
        prior=copy.deepcopy(rows[0]);prior["source"]["LogTitle"]="Earlier synthetic title";prior["name"]="Earlier synthetic title"
        save_master(master,[prior],Drafts())
        log.write_text(fixture_log(),encoding="utf-8")
        before=master.read_bytes()
        catalogue=read_world(profile,[],catalogue_inputs=(master,log))
        require(catalogue["observed"]==4 and catalogue["counts"]["protected"]==1 and catalogue["counts"]["compiledUnreviewed"]==1,"Catalogue counts mismatch")
        require([r["id"] for r in catalogue["records"]]==[2001,2004],"Catalogue candidate IDs mismatch")
        require(catalogue["records"][0]["fields"]==["quest_template.LogTitle"] and catalogue["counts"]["changed"]==1 and catalogue["counts"]["newCandidates"]==1,"Catalogue change detection failed")
        require(master.read_bytes()==before and not catalogue["generationApproved"],"Catalogue changed private master or approved data")
    print("NQ_MANAGER_REAL_CATALOGUE_SCAN_PASS")
    print("NQ_MANAGER_REAL_TLS_READ_PASS")
    rejected(lambda: read_world(replace(profile, host="127.0.0.1"), [2001]), "connect")
    print("NQ_MANAGER_WRONG_HOST_REJECT_PASS")
    rejected(lambda: read_world(replace(profile, user="fixture_writer",
             password="fixture-only-writer"), [2001]), "permissions refused")
    print("NQ_MANAGER_WRITE_GRANT_REJECT_PASS")
    # Confirm source rows remain unchanged, with the fixture admin socket.
    check = subprocess.check_output(command + ["-N", "-e",
             "SELECT COUNT(*) FROM world_test.quest_template WHERE ID=2001 AND RequiredNpcOrGoCount1=8"],
             text=True).strip()
    require(check == "1", "Source fixture changed")
    print("NQ_MANAGER_SOURCE_PRESERVED_PASS")


if __name__ == "__main__":
    main()
