"""Direct, read-only world review. No server mutations or persistent secrets."""
from collections import defaultdict
from dataclasses import dataclass, field
import re
from pathlib import Path

from quest_manager_review import (ADDON_FIELDS, EXCLUDED, LINKS, MAX_BATCH,
                                  MAX_ID, QUEST_FIELDS, ReviewError, preview)

from quest_manager_dependencies import collect, TABLES as DEPENDENCY_TABLES
from quest_manager_conditions import collect_conditions
import quest_manager_chains as chains
import quest_manager_catalogue as catalogue

MAX_ROWS = 2000


@dataclass(frozen=True)
class ConnectionInput:
    host: str
    port: int
    database: str
    user: str
    ca: str
    password: str = field(repr=False)

    def validate(self):
        if not self.host or len(self.host) > 253 or any(c.isspace() for c in self.host):
            raise ReviewError("Enter the certificate-matching database host.")
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ReviewError("Enter a valid database port.")
        if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", self.database):
            raise ReviewError("Enter a valid world database name.")
        if not self.user or len(self.user) > 128 or self.user.casefold() == "root":
            raise ReviewError("Use a dedicated read-only account, never root.")
        if not self.password:
            raise ReviewError("Enter the read-only account password.")
        if not self.ca or not Path(self.ca).is_file():
            raise ReviewError("Choose the trusted database CA certificate.")


# Intentionally accept only simple direct grants. Refuse roles, global SELECT,
# GRANT OPTION, proxy, extra privileges, and unfamiliar syntax. This is
# defense in depth, not a substitute for administrator provisioning.
def verify_grants(grants, database):
    target = r"(?:\x60" + re.escape(database) + r"\x60|" + re.escape(database) + r")\."
    account = r"(?:\x60[^\x60]+\x60|'[^']+')@(?:\x60[^\x60]+\x60|'[^']+')"
    usage = re.compile(r"GRANT USAGE ON \*\.\* TO " + account, re.I)
    select = re.compile(r"GRANT SELECT ON " + target +
                        r"(?:\*|\x60([A-Za-z0-9_]+)\x60|([A-Za-z0-9_]+)) TO " + account, re.I)
    permitted = {"quest_template", "quest_template_addon", *LINKS, *DEPENDENCY_TABLES, "conditions"}
    has_select = False
    for grant in grants:
        if not isinstance(grant, str):
            raise ReviewError("Unable to verify read-only permissions.")
        if usage.fullmatch(grant):
            continue
        match = select.fullmatch(grant)
        if match and (match[1] or match[2] or "*") in permitted | {"*"}:
            has_select = True
            continue
        raise ReviewError("Use simple SELECT-only world grants. Broader or unverified permissions refused.")
    if not has_select:
        raise ReviewError("No verified SELECT-only world grant.")


def strict_driver_connection(profile):
    # Pin and test the driver's pre-authentication hook: a server without
    # TLS must be rejected BEFORE credentials are sent, not just afterwards.
    try:
        import pymysql
        from pymysql.constants import CLIENT
        from pymysql.connections import Connection
        from pymysql.cursors import DictCursor
    except ImportError:
        raise ReviewError("Database connector missing from this development build.") from None

    class TLSConnection(Connection):
        def _request_authentication(self):
            if not self.server_capabilities & CLIENT.SSL or not self.ssl:
                raise ReviewError("Database TLS is required. No insecure fallback.")
            return super()._request_authentication()

    return TLSConnection(host=profile.host, port=profile.port, user=profile.user,
                         password=profile.password, database=profile.database,
                         ssl_ca=profile.ca, ssl_verify_cert=True, ssl_verify_identity=True,
                         connect_timeout=5, read_timeout=15, write_timeout=5,
                         local_infile=False, autocommit=True, charset="utf8mb4",
                         cursorclass=DictCursor)


def read_world(profile, ids, cancelled=lambda: False, connect=strict_driver_connection, *, discover_chain=False, catalogue_inputs=None):
    profile.validate()
    if catalogue_inputs is not None and (ids or discover_chain): raise ReviewError("Catalogue scan is separate from selected import.")
    if catalogue_inputs is None and (not ids or len(ids) > MAX_BATCH
            or any(type(i) is not int or not 1 <= i <= MAX_ID for i in ids)):
        raise ReviewError("Invalid selected quest IDs.")
    ids = sorted(set(ids))
    wanted = [i for i in ids if i not in EXCLUDED]
    if not wanted and catalogue_inputs is None:
        return preview(ids, {}, {}, {}, set())
    connection = None
    cursor = None
    in_transaction = False
    stage = "connect"
    def check_cancel():
        if cancelled():
            raise ReviewError("Import cancelled. Previous review retained.")
    def query(sql, params=()):
        check_cancel()
        cursor.execute(sql, params)
        rows = cursor.fetchmany(MAX_ROWS + 1)
        if len(rows) > MAX_ROWS:
            raise ReviewError("Too many dependency rows in this batch. Select fewer quest IDs.")
        return rows

    try:
        check_cancel()
        connection = connect(profile)
        cursor = connection.cursor()
        stage = "permissions"
        tls = query("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
        if len(tls) != 1 or not tls[0].get("Value"):
            raise ReviewError("Verified TLS connection required.")
        identity = query("SELECT CURRENT_USER() AS account, DATABASE() AS db")
        if (len(identity) != 1 or identity[0].get("db") != profile.database
                or not identity[0].get("account")
                or identity[0]["account"].split("@")[0].casefold() == "root"):
            raise ReviewError("World database or authenticated account does not match.")
        grants = query("SHOW GRANTS FOR CURRENT_USER")
        verify_grants([next(iter(row.values())) for row in grants if len(row) == 1],
                      profile.database)
        if any(len(row) != 1 for row in grants):
            raise ReviewError("Unable to verify read-only permissions.")
        stage = "snapshot"
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        in_transaction = True
        if catalogue_inputs is not None:
            stage="catalogue comparison"
            return catalogue.scan(query,*catalogue_inputs)
        seeds=tuple(ids);edges=[]
        if discover_chain:
            stage="linked quest discovery"
            ids,edges=chains.discover(ids,query)
            wanted=[i for i in ids if i not in EXCLUDED]
        placeholders = ",".join(["%s"] * len(wanted))
        seen = set()
        quests, addons = {}, {}
        links = defaultdict(lambda: defaultdict(set))
        stage = "schema or selected records"
        for table, fields in (("quest_template", QUEST_FIELDS),
                              ("quest_template_addon", ADDON_FIELDS),
                              *((table, ("id", "quest")) for table in LINKS)):
            # Identifiers come exclusively from fixed code constants.
            # Selected IDs are bound parameters, never interpolated.
            columns = ",".join(chr(96) + f + chr(96) for f in fields)
            key = "ID" if table not in LINKS else "quest"
            rows = query(f"SELECT {columns} FROM {table} WHERE {key} IN ({placeholders}) LIMIT {MAX_ROWS+1}",
                         tuple(wanted))
            seen.add(table)
            for row in rows:
                if set(row) != set(fields):
                    raise ReviewError("Installed schema does not match selected review fields.")
                qid = int(row[key])
                if qid not in wanted:
                    raise ReviewError("Unexpected record outside selected batch.")
                if table in LINKS:
                    entry = int(row["id"])
                    if not 1 <= entry <= MAX_ID:
                        raise ReviewError("Invalid relationship ID.")
                    links[qid][table].add(entry)
                else:
                    target = quests if table == "quest_template" else addons
                    if qid in target:
                        raise ReviewError("Duplicate selected record.")
                    target[qid] = {k: None if v is None else str(v) for k, v in row.items()}
        check_cancel()
        stage = "supporting entities and spawns"
        records = collect(preview(ids, quests, addons, links, seen), query)
        check_cancel()
        stage = "direct quest-offer conditions"
        collect_conditions(records, query)
        check_cancel()
        if discover_chain: chains.attach(records,seeds,edges)
        return records
    except ReviewError:
        raise
    except Exception:
        # Driver errors can include credentials, addresses or private data.
        # Never pass raw exceptions to UI, logs or reports.
        raise ReviewError("Database review failed during " + stage +
                          ". Check access, trusted certificate and installed schema.") from None
    finally:
        if connection is not None:
            # Close all resources even when the transport has already failed.
            # Do not allow driver cleanup errors to leak private connection data.
            try:
                if in_transaction:
                    connection.rollback()
            except Exception:
                pass
            try:
                if cursor is not None:
                    cursor.close()
            except Exception:
                pass
            try:
                connection.close()
            except Exception:
                pass
