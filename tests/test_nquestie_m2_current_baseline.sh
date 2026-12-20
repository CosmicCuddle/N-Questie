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
# Independent immutable modern ID-set evidence: M0 jobs 156246767839
# and 156218622106 produced identical sorted 9164-ID lists.
test "$(sha256sum "$T/ids" | cut -d' ' -f1)" = f1234db49954909f1fe8bdb36bbb3e1bf45ae7c8b6a41478cea1be47fafa6d0e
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
    while read -r value label; do
        grep -Eq "^ *$label +$value$" "$log"
    done <<'ROUNDTRIP'
9164 compiled quest IDs
8406 m1 SUPPORTED \(v1 representable\)
758 m1 UNSUPPORTED_BY_RULES \(v1 unsupported\)
8406 v1 equivalence: quests compared
801 extra refs \(occurrences\)
466 extra refs monster
335 extra refs object
0 extra refs item
730 extra objective entries
632 quests with extra objectives
78 spawn-only extra entries
696 extra objectiveIndex 0
5 extra objectiveIndex past DB objectives
181 reputation pairs
22 reputation pairs with value 0
16 killCreditFirst quests
0 killCreditFirst flagged, nothing reordered
10 duplicate objective occurrences
9 duplicate creature
1 duplicate object
359 reason EXTRA_CREATURE_REF \(quests\)
243 reason EXTRA_OBJECT_REF \(quests\)
181 reason REPUTATION_OBJECTIVE \(quests\)
16 reason KILLCREDIT_FIRST_REORDER \(quests\)
7 reason DUPLICATE_CREATURE \(quests\)
1 reason DUPLICATE_OBJECT \(quests\)
801 unsupported no-loss refs
466 unsupported no-loss monster
335 unsupported no-loss object
181 unsupported no-loss reputation
22 unsupported no-loss reputationZero
16 unsupported no-loss killCreditFirst
10 unsupported no-loss duplicates
ROUNDTRIP
    test "$(grep -c '^  reason ' "$log")" = 6
    if grep -Eq 'build error:|[0-9]{4,} *:|quest [0-9]' "$log"; then
        echo 'Unexpected per-record or error output in round-trip aggregate' >&2; exit 1
    fi
done
grep -vE '^(cpu seconds|lua heap)' "$T/r1.out" >"$T/r1.stable"
grep -vE '^(cpu seconds|lua heap)' "$T/r2.out" >"$T/r2.stable"
cmp "$T/r1.stable" "$T/r2.stable"
echo "NQ_CURRENT_M2_ROUNDTRIP_PASS quests=9164 differences=0"
for log in "$T/r1.err" "$T/r2.err"; do
    grep -Fq 'PASS: 673 checks' "$log"
    grep -Fq '82476 quest fields compared, 0 mismatches' "$log"
    grep -Fq 'v2 round trip PASS (read-only, nothing written)' "$log"
done
# Both exports must pass the real compiler and safe writer.
for dir in a b; do
    run NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/$dir/v2.lua" >"$T/$dir.out" 2>"$T/$dir.err"
    grep -Fq '82476 quest fields compared, 0 mismatches' "$T/$dir.err"
    # The modern baseline has 673 checks (observed independently in M0).
    m0=$(grep -nF 'PASS: 673 checks' "$T/$dir.err" | cut -d: -f1)
    written=$(grep -nF 'v2 export written' "$T/$dir.err" | cut -d: -f1)
    test "$written" -gt "$m0"
    grep -Eq '^quests exported +9164$' "$T/$dir.out"
    test "$(ls -A "$T/$dir")" = v2.lua
    test "$(stat -c %a "$T/$dir")" = 700
    test "$(stat -c %a "$T/$dir/v2.lua")" = 600
    test "$(stat -c %u "$T/$dir/v2.lua")" = "$(id -u)"
    test -f "$T/$dir/v2.lua" && test ! -L "$T/$dir/v2.lua"
    "$LUA" tests/check_m2_v2_export_file.lua ids "$T/$dir/v2.lua" >"$T/$dir.ids"
    cmp "$T/ids" "$T/$dir.ids"
done
"$LUA" tests/check_m2_v2_export_file.lua canon "$T/a/v2.lua" "$T/b/v2.lua" >"$T/canon"
grep -qx 'canonicalEqualExcludingExportedAt=true' "$T/canon"
grep -Eq '^provenanceDiffering=(exportedAt)?$' "$T/canon"
# Also compare serialized bytes, not only the parsed canonical form.
sed -E 's/exportedAt="[^"]*"//' "$T/a/v2.lua" >"$T/a.bytes"
sed -E 's/exportedAt="[^"]*"//' "$T/b/v2.lua" >"$T/b.bytes"
cmp "$T/a.bytes" "$T/b.bytes"
for dir in a b; do
    grep -Eq 'exportedAt="[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"' "$T/$dir/v2.lua"
    grep -Fq 'sourceDirty=false' "$T/$dir/v2.lua"
    grep -Fq "sourceCommit=\"$(git rev-parse HEAD)\"" "$T/$dir/v2.lua"
done
echo "NQ_CURRENT_M2_EXPORT_ORDER_AND_PROVENANCE_PASS"
run NQ_COVERAGE_MANIFEST_OUT="$T/coverage/manifest.lua" NQ_COVERAGE_AGGREGATE_OUT="$T/coverage/aggregate.txt" >"$T/cov.out" 2>"$T/cov.err"
for file in manifest.lua aggregate.txt; do
    test -f "$T/coverage/$file" && test ! -L "$T/coverage/$file"
    test "$(stat -c %a "$T/coverage/$file")" = 600
    test "$(stat -c %u "$T/coverage/$file")" = "$(id -u)"
done
# Independently parse the coverage manifest as data, never execute it.
NQ_M="$T/coverage/manifest.lua" NQ_A="$T/coverage/aggregate.txt" "$LUA" - <<'LUA'
local S=dofile("tools/validation/EffectiveSchema.lua")
local f=assert(io.open(os.getenv("NQ_M"),"rb"))
local d=assert(S.ParseString(f:read("*a"))); f:close()
assert(d.kind=="nq-m2-coverage-manifest")
local rep,uns,by=0,0,{}
for _,q in ipairs(d.quests) do
    assert(not by[q.ID],"duplicate manifest ID")
    by[q.ID]=table.concat(q.reasons,"+")
    if q.status=="REPRESENTABLE" then assert(#q.reasons==0); rep=rep+1
    else assert(q.status=="UNSUPPORTED" and #q.reasons>0); uns=uns+1 end
    assert(q.objectives==nil and q.questLevel==nil,"manifest carries records")
end
assert(#d.quests==9164 and rep==8406 and uns==758)
assert(d.aggregate.total==9164 and d.aggregate.representable==rep and d.aggregate.unsupported==uns)
assert(by[10503]=="KILLCREDIT_FIRST_REORDER" and by[11652]=="EXTRA_CREATURE_REF+KILLCREDIT_FIRST_REORDER")
assert(by[1203]=="" and by[11142]=="DUPLICATE_OBJECT+EXTRA_CREATURE_REF" and by[1367]=="EXTRA_CREATURE_REF+REPUTATION_OBJECTIVE")
assert(d.provenance and #d.provenance.sourceCommit==40 and d.provenance.harnessVersion=="1.3.0")
local a=assert(io.open(os.getenv("NQ_A"),"rb"))
assert(not a:read("*a"):find("ID = ",1,true),"aggregate carries per-quest data"); a:close()
LUA
grep -Fq 'PASS: 673 checks' "$T/cov.err"
grep -Fq '82476 quest fields compared, 0 mismatches' "$T/cov.err"
cat "$T/cov.out" "$T/cov.err" >"$T/coverage-log"
grep -q 'not an export' "$T/coverage-log"
grep -Eq '^total quests +9164$' "$T/coverage-log"
grep -Eq '^unclassified +0$' "$T/coverage-log"
grep -Eq '^v1 representable +8406$' "$T/coverage-log"
grep -Eq '^v1 unsupported \(unique\) +758$' "$T/coverage-log"
grep -Eq '^  KILLCREDIT_FIRST_REORDER +16 / +16 ' "$T/coverage-log"
grep -q '^reconciled:' "$T/coverage-log"
grep -Fq 'questData  records=9158 ' "$T/coverage-log"
grep -Fq 'questData IDs added by N-Questie: 109681,109684,1207,1208,1209,2001; removed: none' "$T/coverage-log"
echo "NQ_CURRENT_M2_COVERAGE_CONTENT_PASS"
"$LUA" tests/check_m2_v2_export_file.lua coverage "$T/a/v2.lua" "$T/coverage/manifest.lua" >"$T/compare"
grep -qx 'compared=9164' "$T/compare"
grep -qx 'differing=0' "$T/compare"
grep -qx 'manifestOnly=0' "$T/compare"
run NQ_V2_VERIFY_IN="$T/a/v2.lua" >"$T/verify.out" 2>"$T/verify.err"
grep -Fq 'v2 verify PASS' "$T/verify.err"
for label in 'quests processed' 'quests in file' 'round trip: quests compared' 'positions checked \(quests\)'; do
    grep -Eq "^$label +9164$" "$T/verify.out"
done
for label in 'round trip: quests differing' 'round trip: differences' 'record validation errors' 'build errors' 'm1 status disagreeing with v2 ExpectedM1' 'v1 equivalence: quests differing'; do
    grep -Eq "^$label +0$" "$T/verify.out"
done
while read -r value label; do
    grep -Eq "^$label +$value$" "$T/verify.out"
done <<'VERIFY'
801 unsupported no-loss refs
466 unsupported no-loss monster
335 unsupported no-loss object
181 unsupported no-loss reputation
22 unsupported no-loss reputationZero
16 unsupported no-loss killCreditFirst
10 unsupported no-loss duplicates
8406 v1 equivalence: quests compared
VERIFY
grep -Eq '^file provenance matches this checkout +yes$' "$T/verify.out"
grep -Eq '^file harnessVersion +1\.3\.0$' "$T/verify.out"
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
# Current-baseline negative cases: dedicated private scratch paths only.
mkdir -m 700 "$T/guards" "$T/guards/real"
mkdir -m 755 "$T/open"
printf 'preserve\n' >"$T/guards/keep"
chmod 600 "$T/guards/keep"
ln -s "$T/guards/keep" "$T/guards/link"
ln -s "$T/guards/absent" "$T/guards/dangling"
ln -s "$T/guards/real" "$T/guards/alias"
guard_snapshot() {
    find "$T/guards" "$T/open" -printf '%p %y %s %T@ %m %l\n' | LC_ALL=C sort
    sha256sum "$T/guards/keep"
}
guard_snapshot >"$T/guards.before"
refuse_before_compile() {
    local label="$1" expected="$2"
    shift 2
    if run "$@" >"$T/guard.out" 2>"$T/guard.err"; then
        echo "Unexpected acceptance: $label" >&2; exit 1
    fi
    grep -Fq "$expected" "$T/guard.err"
    if grep -Fq 'PASS: 673 checks' "$T/guard.err"; then
        echo "Guard ran after baseline validation: $label" >&2; exit 1
    fi
    guard_snapshot >"$T/guards.after"
    cmp "$T/guards.before" "$T/guards.after"
    echo "NQ_CURRENT_M2_REFUSED $label"
}
out="$T/guards/v2.lua"
refuse_before_compile schema-without-path 'NQ_EXPORT_SCHEMA_VERSION given without NQ_EXPORT_V2_OUT' NQ_EXPORT_SCHEMA_VERSION=2
refuse_before_compile path-without-schema 'NQ_EXPORT_V2_OUT given without NQ_EXPORT_SCHEMA_VERSION=2' NQ_EXPORT_V2_OUT="$out"
refuse_before_compile schema-1 'NQ_EXPORT_SCHEMA_VERSION must be 2' NQ_EXPORT_SCHEMA_VERSION=1 NQ_EXPORT_V2_OUT="$out"
refuse_before_compile schema-3 'NQ_EXPORT_SCHEMA_VERSION must be 2' NQ_EXPORT_SCHEMA_VERSION=3 NQ_EXPORT_V2_OUT="$out"
refuse_before_compile relative-path 'must be absolute' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT=v2.lua
refuse_before_compile parent-segment '. or .. segments' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/guards/../guards/v2.lua"
refuse_before_compile non-plain-name 'file name must be plain' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/guards/a b.lua"
refuse_before_compile missing-directory 'does not exist' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/guards/none/v2.lua"
for mode in "NQ_EXPORT_EFFECTIVE_OUT=$T/guards/e.lua" NQ_EXPORT_QUESTS=1203 "NQ_EXPORT_SELECTION=$T/guards/s.lua" NQ_EXPORT_FORCE=1 \
            "NQ_COVERAGE_MANIFEST_OUT=$T/guards/m.lua" "NQ_COVERAGE_AGGREGATE_OUT=$T/guards/a.txt" NQ_V2_ROUNDTRIP=1 \
            "NQ_V2_VERIFY_IN=$T/guards/x.lua" NQ_VALIDATE_FIXTURE=tests/fixtures/validate335/missing_quest.lua; do
    refuse_before_compile "conflict-${mode%%=*}" 'not allowed together with' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$out" "$mode"
done
refuse_before_compile skip-compile 'needs the compiled database' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$out" NQ_VALIDATE_SKIP_COMPILE=1
refuse_before_compile open-directory 'chmod 700' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/open/v2.lua"
refuse_before_compile existing-file 'already exists' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/guards/keep"
refuse_before_compile final-symlink 'already exists or is a symlink' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/guards/link"
refuse_before_compile dangling-symlink 'already exists or is a symlink' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/guards/dangling"
refuse_before_compile symlink-directory 'contains a symlink' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/guards/alias/v2.lua"
refuse_before_compile inside-checkout 'inside the public checkout' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$(pwd -P)/tests/v2.lua"
refuse_before_compile verify-relative 'must be absolute' NQ_V2_VERIFY_IN=v2.lua
refuse_before_compile verify-skip-compile 'needs the compiled database' NQ_V2_VERIFY_IN="$T/guards/keep" NQ_VALIDATE_SKIP_COMPILE=1
refuse_before_compile verify-roundtrip-conflict 'not allowed together with NQ_V2_VERIFY_IN' NQ_V2_VERIFY_IN="$T/guards/keep" NQ_V2_ROUNDTRIP=1
# Absence of the mandatory level assertion must also fail before M0.
refuse_before_compile missing-level-assertion 'NQ_VALIDATE_EXPECT_LEVEL_COUNT must be set' NQ_VALIDATE_EXPECT_LEVEL_COUNT= NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$out"
echo "NQ_CURRENT_M2_PREFLIGHT_REFUSALS_PASS cases=28"
# Historical round-trip preflight cases are distinct from the V2 writer.
refuse_before_compile rt-invalid-value 'NQ_V2_ROUNDTRIP must be 1' NQ_V2_ROUNDTRIP=yes
refuse_before_compile rt-v1-export 'not allowed together with NQ_EXPORT_EFFECTIVE_OUT' NQ_V2_ROUNDTRIP=1 NQ_EXPORT_EFFECTIVE_OUT="$out" NQ_EXPORT_QUESTS=1203
refuse_before_compile rt-selection 'not allowed together with NQ_EXPORT_QUESTS' NQ_V2_ROUNDTRIP=1 NQ_EXPORT_QUESTS=1203
refuse_before_compile rt-force 'not allowed together with NQ_EXPORT_FORCE' NQ_V2_ROUNDTRIP=1 NQ_EXPORT_FORCE=1
refuse_before_compile rt-coverage 'not allowed together with NQ_COVERAGE_MANIFEST_OUT' NQ_V2_ROUNDTRIP=1 NQ_COVERAGE_MANIFEST_OUT="$out"
refuse_before_compile rt-v2-export 'not allowed together with NQ_EXPORT_V2_OUT' NQ_V2_ROUNDTRIP=1 NQ_EXPORT_V2_OUT="$out"
refuse_before_compile rt-schema 'not allowed together with NQ_EXPORT_SCHEMA_VERSION' NQ_V2_ROUNDTRIP=1 NQ_EXPORT_SCHEMA_VERSION=2
refuse_before_compile rt-fixture 'not allowed together with NQ_VALIDATE_FIXTURE' NQ_V2_ROUNDTRIP=1 NQ_VALIDATE_FIXTURE=tests/fixtures/validate335/missing_quest.lua
refuse_before_compile rt-skip 'needs the compiled database' NQ_V2_ROUNDTRIP=1 NQ_VALIDATE_SKIP_COMPILE=1
refuse_before_compile rt-level-pin 'NQ_VALIDATE_EXPECT_LEVEL_COUNT must be set' NQ_V2_ROUNDTRIP=1 NQ_VALIDATE_EXPECT_LEVEL_COUNT=
echo "NQ_CURRENT_M2_ROUNDTRIP_PREFLIGHT_PASS cases=10"
# Additional symlink ancestry cases, in synthetic scratch paths.
mkdir -m 700 "$T/guards/real/inner"
ln -s "$(pwd -P)/tests" "$T/guards/repolink"
guard_snapshot >"$T/guards.before"
refuse_before_compile symlink-parent 'contains a symlink' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/guards/alias/inner/v2.lua"
refuse_before_compile symlink-into-checkout 'inside' NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/guards/repolink/v2.lua"
echo "NQ_CURRENT_M2_SYMLINK_ANCESTRY_PASS cases=2"
# Reuse the frozen historical canonicalization-failure scenario, with
# current-baseline checks and a synthetic executable in the scratch directory.
mkdir -m 700 "$T/realpath-bin"
real_realpath="$(command -v realpath)"
cat >"$T/realpath-bin/realpath" <<'NQ_REALPATH_TEST'
#!/bin/sh
if [ "$3" = "$NQ_TEST_ROOT" ]; then
    if [ -e "$NQ_TEST_FIRST" ]; then
        "$NQ_TEST_REALPATH" "$@" || exit 18
        : >"$NQ_TEST_FAILED"
        exit 17
    fi
    : >"$NQ_TEST_FIRST"
fi
exec "$NQ_TEST_REALPATH" "$@"
NQ_REALPATH_TEST
chmod 700 "$T/realpath-bin/realpath"
refuse_before_compile failed-root-canonicalization 'cannot verify the canonical checkout root' \
    NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$out" PATH="$T/realpath-bin:$PATH" \
    NQ_TEST_ROOT="$(pwd -P)" NQ_TEST_REALPATH="$real_realpath" \
    NQ_TEST_FIRST="$T/root-first" NQ_TEST_FAILED="$T/root-failed"
test -f "$T/root-first" && test -f "$T/root-failed" && test ! -e "$out"
echo "NQ_CURRENT_M2_CANONICALIZATION_FAILURE_PASS"
# A private but non-writable output directory must fail after validation.
mkdir -m 500 "$T/readonly"
if run NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/readonly/v2.lua" >"$T/readonly.out" 2>"$T/readonly.err"; then
    chmod 700 "$T/readonly"
    echo 'Unwritable export destination accepted' >&2; exit 1
fi
chmod 700 "$T/readonly"
grep -Fq 'PASS: 673 checks' "$T/readonly.err"
grep -Fq 'V2 EXPORT FAILED' "$T/readonly.err"
test -z "$(ls -A "$T/readonly")"
echo "NQ_CURRENT_M2_UNWRITABLE_DESTINATION_PASS"
# All checkout mutations below are confined to a disposable local clone.
git clone -q --no-hardlinks -- "$(pwd -P)" "$T/clone"
revision="$(git rev-parse HEAD)"
git -C "$T/clone" checkout -q --detach "$revision"
test "$(git -C "$T/clone" rev-parse HEAD)" = "$revision"
test -z "$(git -C "$T/clone" status --porcelain --untracked-files=all)"
mkdir -m 700 "$T/clone-output"
clone_run() { (cd "$T/clone" && run "$@"); }
clone_snapshot() {
    (cd "$T/clone" && snapshot)
    find "$T/clone-output" "$T/a" "$T/home" "$T/tmp" -printf '%p %s %T@ %m\n' | LC_ALL=C sort
    sha256sum "$T/a/v2.lua"
}
verify_refused() {
    local label="$1" expected="$2"
    clone_snapshot >"$T/clone.before"
    if clone_run NQ_V2_VERIFY_IN="$T/a/v2.lua" >"$T/clone-verify.out" 2>"$T/clone-verify.err"; then
        echo "Unexpected verification acceptance: $label" >&2; exit 1
    fi
    grep -Fq "v2 verify: provenance: $expected" "$T/clone-verify.err"
    if grep -Fq 'v2 verify PASS' "$T/clone-verify.err"; then exit 1; fi
    if grep -Fq 'N-QUESTIE V2 VERIFY' "$T/clone-verify.out"; then exit 1; fi
    clone_snapshot >"$T/clone.after"
    cmp "$T/clone.before" "$T/clone.after"
    echo "NQ_CURRENT_M2_CLONE_REFUSED $label"
}
printf 'synthetic\n' >"$T/clone/nq-test-untracked.txt"
clone_snapshot >"$T/clone.before"
if clone_run NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/clone-output/v2.lua" >"$T/dirty.out" 2>"$T/dirty.err"; then
    echo 'Dirty checkout export accepted' >&2; exit 1
fi
grep -Fq 'checkout is not clean' "$T/dirty.err"
test -z "$(ls -A "$T/clone-output")"
clone_snapshot >"$T/clone.after"
cmp "$T/clone.before" "$T/clone.after"
verify_refused untracked 'checkout is not clean'
clone_snapshot >"$T/clone.before"
if clone_run NQ_EXPORT_EFFECTIVE_OUT="$T/clone-output/v1.lua" NQ_EXPORT_QUESTS=1203 >"$T/dirty-v1.out" 2>"$T/dirty-v1.err"; then
    echo 'Dirty checkout V1 export accepted' >&2; exit 1
fi
grep -Fq 'not clean' "$T/dirty-v1.err"
test -z "$(ls -A "$T/clone-output")"
clone_snapshot >"$T/clone.after"
cmp "$T/clone.before" "$T/clone.after"
echo "NQ_CURRENT_M2_V1_DIRTY_REFUSAL_PASS"
rm -- "$T/clone/nq-test-untracked.txt"
cp -p "$T/clone/README.md" "$T/readme.original"
printf '\n' >>"$T/clone/README.md"
verify_refused modified 'checkout is not clean'
git -C "$T/clone" add -- README.md
verify_refused staged 'checkout is not clean'
git -C "$T/clone" restore --staged -- README.md
cp -p "$T/readme.original" "$T/clone/README.md"
test -z "$(git -C "$T/clone" status --porcelain --untracked-files=all)"
# A clean checkout of the same revision must still verify without writes.
# Both legacy output modes must also refuse a path in the disposable checkout.
clone_snapshot >"$T/clone.before"
if clone_run NQ_EXPORT_EFFECTIVE_OUT="$T/clone/v1.lua" NQ_EXPORT_QUESTS=1203 >"$T/inside-v1.out" 2>"$T/inside-v1.err"; then exit 1; fi
grep -Fq 'inside the public checkout' "$T/inside-v1.err"
if clone_run NQ_COVERAGE_MANIFEST_OUT="$T/clone/coverage-manifest.lua" >"$T/inside-cov.out" 2>"$T/inside-cov.err"; then exit 1; fi
grep -Fq 'coverage: manifest' "$T/inside-cov.err"
test ! -e "$T/clone/v1.lua" && test ! -e "$T/clone/coverage-manifest.lua"
clone_snapshot >"$T/clone.after"
cmp "$T/clone.before" "$T/clone.after"
echo "NQ_CURRENT_M2_LEGACY_CHECKOUT_REFUSALS_PASS"
clone_snapshot >"$T/clone.before"
clone_run NQ_V2_VERIFY_IN="$T/a/v2.lua" >"$T/clone-clean.out" 2>"$T/clone-clean.err"
grep -Fq 'v2 verify PASS' "$T/clone-clean.err"
grep -Eq '^file provenance matches this checkout +yes$' "$T/clone-clean.out"
grep -Eq '^write/process attempts blocked +0$' "$T/clone-clean.out"
clone_snapshot >"$T/clone.after"
cmp "$T/clone.before" "$T/clone.after"
echo "NQ_CURRENT_M2_CLONE_PROVENANCE_PASS"
# An explicitly private-named directory is still inside the checkout.
mkdir -m 700 "$T/clone/private"
clone_snapshot >"$T/private.before"
if clone_run NQ_EXPORT_SCHEMA_VERSION=2 NQ_EXPORT_V2_OUT="$T/clone/private/v2.lua" >"$T/private.out" 2>"$T/private.err"; then
    echo 'Private directory inside checkout accepted' >&2; exit 1
fi
grep -Fq 'inside the git checkout (private/ included)' "$T/private.err"
test -z "$(ls -A "$T/clone/private")"
if grep -Fq 'PASS: 673 checks' "$T/private.err"; then exit 1; fi
clone_snapshot >"$T/private.after"
cmp "$T/private.before" "$T/private.after"
rmdir "$T/clone/private"
# Supply an invalid index through Git's explicit fixture-only index path.
# The real index and source tree are never damaged.
printf 'synthetic invalid index\n' >"$T/invalid-index"
chmod 600 "$T/invalid-index"
clone_snapshot >"$T/index.before"
if clone_run GIT_INDEX_FILE="$T/invalid-index" NQ_V2_VERIFY_IN="$T/a/v2.lua" >"$T/index.out" 2>"$T/index.err"; then
    echo 'Verification accepted unreadable Git status' >&2; exit 1
fi
grep -Fq 'v2 verify: provenance: cannot read git status' "$T/index.err"
if grep -Fq 'v2 verify PASS' "$T/index.err"; then exit 1; fi
if grep -Fq 'N-QUESTIE V2 VERIFY' "$T/index.out"; then exit 1; fi
clone_snapshot >"$T/index.after"
cmp "$T/index.before" "$T/index.after"
echo "NQ_CURRENT_M2_PRIVATE_AND_GIT_FAILURE_PASS"
# F7 modern equivalent: compare ordinary CLI behaviour against the
# independently pinned pre-feature development revision. Do not regenerate
# the historical golden or derive expected output from this feature itself.
baseline=c037f3c05508e11075a3f115a3da6f4aba4f40a0
test "$(git rev-parse "$baseline:cli/validate-335.lua")" = 6fa08127e0bdae429eb3e8dafcf9c5647324c7a4
run >"$T/default-current.out" 2>"$T/default-current.err"
git -C "$T/clone" checkout -q --detach "$baseline"
test "$(git -C "$T/clone" rev-parse HEAD)" = "$baseline"
test -z "$(git -C "$T/clone" status --porcelain --untracked-files=all)"
clone_run >"$T/default-baseline.out" 2>"$T/default-baseline.err"
for mode in current baseline; do
    grep -Fq 'PASS: 673 checks' "$T/default-$mode.err"
    grep -Fq '82476 quest fields compared, 0 mismatches' "$T/default-$mode.err"
    # Ignore only measured elapsed time, not pointer counts, scan counts,
    # validation messages or any other text. See job 156351470738.
    normalize_default() {
        sed -E \
            -e 's/ in [0-9]+\.[0-9]+s$/ in N.Ns/' \
            -e 's/^(\[validate-335\] full cache structural preflight: [0-9]+ pointers, two scans) [0-9]+\.[0-9]+s \(headless CPU only\)$/\1 N.Ns (headless CPU only)/' \
            "$1"
    }
    { echo '== stdout'; normalize_default "$T/default-$mode.out"
      echo '== stderr'; normalize_default "$T/default-$mode.err"; } >"$T/default-$mode.normalized"
done
diff -u "$T/default-baseline.normalized" "$T/default-current.normalized"
test -z "$(git -C "$T/clone" status --porcelain --untracked-files=all)"
echo "NQ_CURRENT_M2_DEFAULT_BASELINE_PASS revision=$baseline"
# Modern V1 selected-record parity with the pinned pre-feature revision.
# Keep the historical checker and its original fixed expectations unchanged.
mkdir -m 700 "$T/v1-current" "$T/v1-baseline"
ids=1203,2001,2784,30,25,28,498,532,553,786
run NQ_EXPORT_EFFECTIVE_OUT="$T/v1-current/eff.lua" NQ_EXPORT_QUESTS="$ids" >"$T/v1-current.out" 2>"$T/v1-current.err"
clone_run NQ_EXPORT_EFFECTIVE_OUT="$T/v1-baseline/eff.lua" NQ_EXPORT_QUESTS="$ids" >"$T/v1-baseline.out" 2>"$T/v1-baseline.err"
for mode in current baseline; do
    grep -Fq 'PASS: 673 checks' "$T/v1-$mode.err"
    grep -Fq 'effective export written: 10' "$T/v1-$mode.err"
    test "$(ls -A "$T/v1-$mode")" = eff.lua
    test "$(stat -c %a "$T/v1-$mode/eff.lua")" = 600
done
NQ_V1_CURRENT="$T/v1-current/eff.lua" NQ_V1_BASELINE="$T/v1-baseline/eff.lua" \
    NQ_V1_HEAD="$revision" NQ_V1_PARENT="$baseline" "$LUA" - <<'LUA'
local E=dofile("tools/validation/EffectiveSchema.lua")
local X=dofile("tools/validation/EffectiveExport.lua")
local root=io.popen("pwd -P"):read("*l")
local Rules=dofile("tools/validation/ObjectiveRules.lua")
local ids={1203,2001,2784,30,25,28,498,532,553,786}
local function read(path,revision)
    local d,errs=E.LoadFile(path,root,{expectKind="effective",expectCorrectionCount=58})
    assert(d,table.concat(errs or {},"\n"))
    local p=d.provenance
    assert(p.m0Checks==673 and p.sourceCommit==revision and p.sourceDirty==false)
    assert(p.tocInterface==30300 and p.harnessVersion=="1.3.0")
    assert(p.harness=="validate-335" and p.correctionCount==58 and p.nQuestieDataRevision>=1)
    local server=Rules.FromQuestTemplateRow({ID=1203,RequiredItemId1=3853,RequiredItemCount1=1})
    assert(Rules.Worst(Rules.Compare(server,E.ToQuestieRecord(d.quests[1])))=="EXPECTED_REPRESENTATION_DIFF")
    assert(#d.quests==#ids and p.questCount==#ids)
    for i,q in ipairs(d.quests) do assert(q.ID==ids[i],"selection order changed") end
    return X.Serialize(d.quests)
end
assert(read(os.getenv("NQ_V1_CURRENT"),os.getenv("NQ_V1_HEAD"))==
       read(os.getenv("NQ_V1_BASELINE"),os.getenv("NQ_V1_PARENT")),"V1 selected record differences")
LUA
# Previously unsupported V1 cases must preserve every reported reason.
mkdir -m 700 "$T/v1-refusals"
for id in 11142 10503; do
    if run NQ_EXPORT_EFFECTIVE_OUT="$T/v1-refusals/eff.lua" NQ_EXPORT_QUESTS="$id" >"$T/v1-refuse.out" 2>"$T/v1-refuse.err"; then
        echo "Unsupported V1 quest accepted: $id" >&2; exit 1
    fi
    if [ "$id" = 11142 ]; then
        grep -Fq 'quest 11142: refused, reasons: DUPLICATE_OBJECT,EXTRA_CREATURE_REF' "$T/v1-refuse.err"
    else
        grep -Fq 'quest 10503: refused, reasons: KILLCREDIT_FIRST_REORDER' "$T/v1-refuse.err"
    fi
    test -z "$(ls -A "$T/v1-refusals")"
done
echo "NQ_CURRENT_M2_V1_SELECTED_PARITY_PASS quests=10 unsupportedRefusals=2"
# Complete the outstanding V1 and coverage safety cases from the frozen
# integration scripts, using only generated files in the private scratch area.
mkdir -m 700 "$T/v1-guards" "$T/cov-guards"
mkdir -m 755 "$T/v1-guards/open"
cp "$T/v1-current/eff.lua" "$T/v1-original"
v1_snapshot() {
    find "$T/v1-guards" "$T/cov-guards" "$T/v1-current" -printf '%p %s %T@ %m\n' | LC_ALL=C sort
    sha256sum "$T/v1-current/eff.lua"
}
refuse_export() {
    local label="$1" expected="$2"; shift 2
    v1_snapshot >"$T/export-guard.before"
    if run "$@" >"$T/export-guard.out" 2>"$T/export-guard.err"; then
        echo "Unexpected export acceptance: $label" >&2; exit 1
    fi
    grep -Fq "$expected" "$T/export-guard.err"
    v1_snapshot >"$T/export-guard.after"
    cmp "$T/export-guard.before" "$T/export-guard.after"
    echo "NQ_CURRENT_M2_EXPORT_REFUSED $label"
}
v1out="$T/v1-guards/x.lua"
covout="$T/cov-guards/m.lua"
refuse_export existing-export 'exists' NQ_EXPORT_EFFECTIVE_OUT="$T/v1-current/eff.lua" NQ_EXPORT_QUESTS=1203
cmp "$T/v1-current/eff.lua" "$T/v1-original"
refuse_export duplicate-selection 'duplicate quest ID 1203' NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_QUESTS=1203,1203
refuse_export nonnumeric-selection 'not a quest ID' NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_QUESTS=1203,abc
refuse_export empty-selection 'exactly one of' NQ_EXPORT_EFFECTIVE_OUT="$v1out"
refuse_export both-selections 'exactly one of' NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_QUESTS=1203 NQ_EXPORT_SELECTION="$T/v1-guards/sel.lua"
refuse_export selection-without-output 'without NQ_EXPORT_EFFECTIVE_OUT' NQ_EXPORT_QUESTS=1203
refuse_export v1-missing-level-pin 'NQ_VALIDATE_EXPECT_LEVEL_COUNT must be set' NQ_VALIDATE_EXPECT_LEVEL_COUNT= NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_QUESTS=1203
refuse_export v1-fault-fixture 'not allowed together with NQ_VALIDATE_FIXTURE' NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_QUESTS=1203 NQ_VALIDATE_FIXTURE=tests/fixtures/validate335/missing_quest.lua
refuse_export v1-skip-compile 'needs the compiled database' NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_QUESTS=1203 NQ_VALIDATE_SKIP_COMPILE=1
refuse_export v1-missing-directory 'does not exist' NQ_EXPORT_EFFECTIVE_OUT="$T/v1-guards/none/x.lua" NQ_EXPORT_QUESTS=1203
refuse_export v1-open-directory 'chmod 700' NQ_EXPORT_EFFECTIVE_OUT="$T/v1-guards/open/x.lua" NQ_EXPORT_QUESTS=1203
refuse_export invalid-selection-file 'selection file' NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_SELECTION="$(pwd -P)/cli/validate-335.lua"
refuse_export nonexistent-quest 'not in the compiled Questie database' NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_QUESTS=1203,999999
refuse_export unsupported-reputation 'reputation' NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_QUESTS=1203,1036
refuse_export mixed-unsupported 'quest 11142: refused, reasons: DUPLICATE_OBJECT,EXTRA_CREATURE_REF' NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_QUESTS=1203,11142
refuse_export failed-m0 'FAILED' NQ_VALIDATE_EXPECT_LEVEL_COUNT=57 NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_QUESTS=1203
refuse_export aggregate-without-manifest 'without NQ_COVERAGE_MANIFEST_OUT' NQ_COVERAGE_AGGREGATE_OUT="$T/cov-guards/a.txt"
refuse_export coverage-with-export 'not allowed together with an effective export' NQ_COVERAGE_MANIFEST_OUT="$covout" NQ_EXPORT_EFFECTIVE_OUT="$v1out" NQ_EXPORT_QUESTS=1203
refuse_export coverage-missing-level-pin 'NQ_VALIDATE_EXPECT_LEVEL_COUNT must be set' NQ_VALIDATE_EXPECT_LEVEL_COUNT= NQ_COVERAGE_MANIFEST_OUT="$covout"
refuse_export coverage-skip-compile 'needs the compiled database' NQ_VALIDATE_SKIP_COMPILE=1 NQ_COVERAGE_MANIFEST_OUT="$covout"
refuse_export coverage-same-path 'must differ' NQ_COVERAGE_MANIFEST_OUT="$covout" NQ_COVERAGE_AGGREGATE_OUT="$covout"
# Positive selection-file and explicit replacement cases. Replacement is
# confined to a disposable export created by this test, never owner data.
NQ_SEL_OUT="$T/v1-guards/sel.lua" "$LUA" - <<'LUA'
local X=dofile("tools/validation/EffectiveExport.lua")
local I=dofile("tools/validation/InputSchema.lua")
local f=assert(io.open("tests/fixtures/m2_input/valid_selected_quests.lua","rb"))
local d=assert(I.ParseString(f:read("*a"))); f:close()
d.quests={d.quests[1]}; d.provenance.questCount=1
assert(d.quests[1].ID==1203)
local out=assert(io.open(os.getenv("NQ_SEL_OUT"),"wb")); assert(out:write(X.Serialize(d))); out:close()
LUA
run NQ_EXPORT_EFFECTIVE_OUT="$T/v1-guards/fromsel.lua" NQ_EXPORT_SELECTION="$T/v1-guards/sel.lua" >"$T/fromsel.out" 2>"$T/fromsel.err"
grep -Fq 'PASS: 673 checks' "$T/fromsel.err"
grep -Fq 'effective export written: 1' "$T/fromsel.err"
grep -Fq 'ID = 1203,' "$T/v1-guards/fromsel.lua"
run NQ_EXPORT_FORCE=1 NQ_EXPORT_EFFECTIVE_OUT="$T/v1-current/eff.lua" NQ_EXPORT_QUESTS=1203 >"$T/force.out" 2>"$T/force.err"
grep -Fq 'PASS: 673 checks' "$T/force.err"
grep -Fq 'effective export written: 1' "$T/force.err"
grep -Fq 'questCount = 1,' "$T/v1-current/eff.lua"
grep -Fq 'ID = 1203,' "$T/v1-current/eff.lua"
test "$(stat -c %a "$T/v1-current/eff.lua")" = 600
test "$(ls -A "$T/v1-current")" = eff.lua
test ! -e "$v1out" && test ! -e "$covout"
echo "NQ_CURRENT_M2_V1_COVERAGE_ADDITIONAL_SAFETY_PASS"
snapshot >"$T/after"
cmp "$T/before" "$T/after"
test -z "$(find "$T/home" "$T/tmp" -mindepth 1 -print -quit)"
echo "NQ_CURRENT_M2_EXPORT_VERIFY_PASS quests=9164 exactIds=1 differences=0 tamperRejected=1 clean=1"
