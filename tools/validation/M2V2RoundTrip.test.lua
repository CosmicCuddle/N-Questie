-- busted wrapper for Stage A1 (in-memory v2 round trip) so the existing
-- workflows that run busted -p ".test.lua" tools/validation execute it
-- without any workflow change. Pending where lua5.1 or GNU tools are absent.
-- The real-DB integration additionally needs bit32 (validate-335 compiles the
-- public database); where it is missing it is reported as pending, not passed.
-- The CLI gate test needs bit32 too (cli/validate-335.lua requires it at load).
describe("N-Questie Stage A1/A2 v2 round trip and export", function()
    local function sh(cmd) local r = os.execute(cmd); return r == 0 or r == true end
    local base = sh("command -v lua5.1 >/dev/null 2>&1 && realpath -e -- / >/dev/null 2>&1")
    local db = base and sh("lua5.1 -e 'require(\"bit32\")' >/dev/null 2>&1 && command -v git >/dev/null 2>&1")
    local profile = os.getenv("NQ_M2_BASELINE_PROFILE") or "historical"
    assert(profile == "historical" or profile == "stage5-current", "unknown M2 baseline profile")
    local cases = {
        { "v2 builder and round trip (synthetic, negative, tamper)", "lua5.1 tests/test_nquestie_m2_v2_builder.lua", base },
        { "M1 parity with frozen v1 (synthetic matrix)", "lua5.1 tests/test_nquestie_m2_v2_m1_parity.lua", base },
        { "v2 serialiser and export pipeline (synthetic)", "lua5.1 tests/test_nquestie_m2_v2_export.lua", base },
        { "v2 verify clean-checkout gate (synthetic + temp git repo)", "lua5.1 tests/test_nquestie_m2_v2_verify_clean.lua", base },
        { "v2 verify clean-checkout gate through the CLI (temp clone)", "bash tests/test_nquestie_m2_v2_verify_cli.sh", db },
        { "no-write guard", "lua5.1 tests/test_nquestie_m2_no_write_guard.lua", base },
        { "frozen v1 exporter byte-identical to base", "lua5.1 tests/test_nquestie_m2_v1_frozen.lua", base },
        { "mutation test (every mutant killed)", "bash tests/test_nquestie_m2_v2_mutation.sh", base },
    }
    if profile == "historical" then
        -- Historical assertions are unchanged; on Stage 5 CI the same two
        -- scripts run at their pinned original revision in historical-baseline.
        cases[#cases + 1] = { "real-DB read-only round trip (9159 / 8401 / 758 / 0 diffs)", "bash tests/test_nquestie_m2_v2_roundtrip_integration.sh", db }
        cases[#cases + 1] = { "real-DB v2 export acceptance F1-F8 (written file, private temp dirs)", "bash tests/test_nquestie_m2_v2_export_integration.sh", db }
    else
        -- The current profile is explicit and fail-closed. Do not treat missing
        -- dependencies as a pass or a pending result in this mandatory profile.
        it("current database regression (9164 quests; full V2, V1 and coverage)", function()
            assert.is_true(db, "current M2 regression requires Lua 5.1, GNU realpath, bit32 and git")
            assert.is_true(sh("bash tests/test_nquestie_m2_current_baseline.sh"))
        end)
    end
    for _, t in ipairs(cases) do
        if t[3] then
            it(t[1], function() assert.is_true(sh(t[2] .. " >/dev/null 2>&1")) end)
        elseif profile == "stage5-current" then
            it(t[1], function() error("mandatory current M2 test dependency unavailable") end)
        else
            pending(t[1] .. " (lua5.1, GNU realpath, git or bit32 not available in this runner)")
        end
    end
end)
