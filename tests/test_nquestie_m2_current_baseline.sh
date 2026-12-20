#!/usr/bin/env bash
# Current fresh-development M2 proof, additional to frozen historical tests.
# Public compiled records only. No live database or private world exports.
set -euo pipefail
cd "$(dirname "$0")/.."
LUA="${LUA:-lua5.1}"
T="$(mktemp -d)"
chmod 700 "$T"
trap 'code=$?; if [ "$code" -ne 0 ]; then echo "Current-baseline M2 diagnostic failed (exit $code)" >&2; for log in "$T"/*.err; do [ ! -f "$log" ] || { echo "=== $(basename "$log") ===" >&2; tail -n 15 "$log" >&2; }; done; fi; rm -rf -- "$T"; exit "$code"' EXIT
test -z "$(git status --porcelain --untracked-files=all)"
mkdir -m 700 "$T/home" "$T/tmp" "$T/a" "$T/b" "$T/coverage" "$T/tamper"
snapshot() {
    find . -path ./.git -prune -o -printf '%P %s %T@ %m\n' | LC_ALL=C sort
    git status --porcelain --ignored --untracked-files=all
}
snapshot >"$T/before"
run() {
    env HOME="$T/home" TMPDIR="$T/tmp" NQ_VALIDATE_EXPECT_LEVEL_COUNT=58 "$@" "$LUA" cli/validate-335.lua
}
# Independently collect the current successful full compiler structural index.
run NQ_STAGE3_PUBLIC_INDEX=1 >"$T/index" 2>&1
grep -Fq '82476 quest fields compared, 0 mismatches' "$T/index"
python3 -B - "$T/index" >"$T/ids" <<'PY'
import sys
sys.path.insert(0,"tools")
from quest_manager_effective_titles import read_index
names,hidden,_=read_index(sys.argv[1],include_absent=True)
assert len(names)==9164 and len(hidden)==1433
for qid in sorted(names):print(qid)
PY
run NQ_V2_ROUNDTRIP=1 >"$T/r1.out" 2>"$T/r1.err"
run NQ_V2_ROUNDTRIP=1 >"$T/r2.out" 2>"$T/r2.err"
for log in "$T/r1.out" "$T/r2.out"; do
    grep -Eq '^quests processed +9164$' "$log"
    grep -Eq '^records built +9164$' "$log"
    grep -Eq '^round trip: quests compared +9164$' "$log"
    grep -Eq '^positions checked \(quests\) +9164$' "$log"
    for label in 'build errors' 'record validation errors' 'unclassified' 'round trip: quests differing' 'round trip: differences' 'v1 equivalence: quests differing' 'm1 status disagreeing with v2 ExpectedM1' 'write/process attempts blocked'; do
        grep -Eq "^$label +0$" "$log"
    done
    grep -Eq '^source data unchanged \(fingerprint\) +yes$' "$log"
    grep -Eq '^repeat run aggregate identical +yes$' "$log"
done
grep -vE '^(cpu seconds|lua heap)' "$T/r1.out" >"$T/r1.stable"
grep -vE '^(cpu seconds|lua heap)' "$T/r2.out" >"$T/r2.stable"
cmp "$T/r1.stable" "$T/r2.stable"
echo "NQ_CURRENT_M2_ROUNDTRIP_PASS quests=9164 differences=0"
# Both exports must pass the real compiler and safe writer.
for dir in a b; do
    run NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/$dir/v2.lua" >"$T/$dir.out" 2>"$T/$dir.err"
    test "$(ls -A "$T/$dir")" = v2.lua
    test "$(stat -c %a "$T/$dir/v2.lua")" = 600
    test "$(stat -c %u "$T/$dir/v2.lua")" = "$(id -u)"
    test -f "$T/$dir/v2.lua" && test ! -L "$T/$dir/v2.lua"
    "$LUA" tests/check_m2_v2_export_file.lua ids "$T/$dir/v2.lua" >"$T/$dir.ids"
    cmp "$T/ids" "$T/$dir.ids"
done
"$LUA" tests/check_m2_v2_export_file.lua canon "$T/a/v2.lua" "$T/b/v2.lua" >"$T/canon"
grep -qx 'canonicalEqualExcludingExportedAt=true' "$T/canon"
grep -Eq '^provenanceDiffering=(exportedAt)?$' "$T/canon"
run NQ_COVERAGE_MANIFEST_OUT="$T/coverage/manifest.lua" >"$T/cov.out" 2>"$T/cov.err"
"$LUA" tests/check_m2_v2_export_file.lua coverage "$T/a/v2.lua" "$T/coverage/manifest.lua" >"$T/compare"
grep -qx 'compared=9164' "$T/compare"
grep -qx 'differing=0' "$T/compare"
grep -qx 'manifestOnly=0' "$T/compare"
run NQ_V2_VERIFY_IN="$T/a/v2.lua" >"$T/verify.out" 2>"$T/verify.err"
grep -Eq '^quests in file +9164$' "$T/verify.out"
grep -Eq '^round trip: differences +0$' "$T/verify.out"
grep -Eq '^file provenance matches this checkout +yes$' "$T/verify.out"
grep -Eq '^write/process attempts blocked +0$' "$T/verify.out"
"$LUA" tests/check_m2_v2_export_file.lua tamper "$T/a/v2.lua" "$T/tamper/v2.lua"
chmod 600 "$T/tamper/v2.lua"
if run NQ_V2_VERIFY_IN="$T/tamper/v2.lua" >"$T/tamper.out" 2>"$T/tamper.err"; then
    echo 'Tampered export incorrectly accepted' >&2;exit 1
fi
grep -q 'V2 VERIFY FAILED' "$T/tamper.err"
grep -q 'differ' "$T/tamper.err"
# Supplemental fresh-branch pin only. The historical 9159-record tests
# remain unchanged. Observed twice on exact 48041a7 and 68cd22b:
# five additional supported quests; all legacy unsupported reason counts,
# reputation, extra references and duplicate occurrence totals unchanged.
# Evidence: Actions jobs 156224595248 and 156227081027.
cat >"$T/expected-counts" <<'COUNTS'
duplicates=10
extraEntries=730
idx0=696
idxPast=5
item=0
killCreditFirst=16
monster=466
object=335
questCount=9164
quests=9164
refs=801
reputation=181
reputationZero=22
sorted=1
spawnOnly=78
supported=8406
unsupported=758
reason.DUPLICATE_CREATURE=7
reason.DUPLICATE_OBJECT=1
reason.EXTRA_CREATURE_REF=359
reason.EXTRA_OBJECT_REF=243
reason.KILLCREDIT_FIRST_REORDER=16
reason.REPUTATION_OBJECTIVE=181
COUNTS
for dir in a b; do
    "$LUA" tests/check_m2_v2_export_file.lua counts "$T/$dir/v2.lua" >"$T/$dir.counts"
    diff -u "$T/expected-counts" "$T/$dir.counts"
done
cat "$T/a.counts"
echo "NQ_CURRENT_M2_OBJECTIVE_AGGREGATES_PASS supported=8406 unsupported=758 refs=801"
snapshot >"$T/after"
cmp "$T/before" "$T/after"
test -z "$(find "$T/home" "$T/tmp" -mindepth 1 -print -quit)"
echo "NQ_CURRENT_M2_EXPORT_VERIFY_PASS quests=9164 exactIds=1 differences=0 tamperRejected=1 clean=1"
