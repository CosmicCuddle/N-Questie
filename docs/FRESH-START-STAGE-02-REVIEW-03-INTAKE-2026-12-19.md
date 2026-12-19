# Fresh programme — Stage 1/2 completion review and Stage 3 intake

19 December 2026 | Owner: CosmicCuddle | Development branch only.

## Acceptance boundary

Evidence checkpoint: cb835b52bdd6dbee84de1fe8511788bb953a17c4. All three workflows succeeded: overlay 50482693758, M0 50482693779, CI 50482693825. M0 239 checks, 82,458 quest fields compared without mismatch, 88,597 compiled pointers; overlay includes 543 whole-table checks (70 cache-related) and 36 compiler/validator checks. Do not add these totals as independent coverage.

- Stage 1: eight owner-reported foundation checks passed. MultiBot and DungeonClear errors were not attributed to N-Questie; complete cross-addon compatibility and automatic Windows installation are not established.
- Stage 2: retained 2001, 1207, 1208, 1209 tested by owner. Northwatch availability and progression checklists passed; missing objectives resolved by enableObjectives setting, not quest changes. Ravenclaw eight regression checks passed. No proof of exhaustive individual officer availability or every turn-in, abandon/reaccept, IP gate, live patrol or respawn timing.
- Original quest 1207 native validation warning resolved after corrected compiler loaded. Native normal cache migration and warm reload six checks passed. Isolated automatic structural recovery passed 13 scenarios and failed-rebuild retry. Arbitrary same-length payload corruption, deliberate native damaged-cache tests, RAM/GC, legacy rollback and separate full M2 parity not established.
- No server changes, stable merge, public release or deletion of existing archives. Coordination #17 and #19 remain open/blocked; #19 has a Maintenance update awaiting acknowledgement.

**Recommended disposition:** accept the demonstrated Stage 1 foundation and Stage 2 four-quest functional proof as scoped stages, with outstanding risks carried forward, only on owner approval. Do not call the twelve essential milestones accepted automatically. The original Master Project Specification PDF could not be retrieved in this session; this review uses the recorded roadmap and previously documented approvals, not a fresh page-by-page specification verification.

## Stage 3 audit preparation (read-only; no new gameplay or imports)

1. Use the owner-provided dated world snapshot, not an inferred live database. Record date, hash, schema, source provenance and any changes since snapshot. Reuse private 15 December export if available, request replacement only if missing/stale for the required decision.
2. Compare effective compiled N-Questie against server IDs, rather than the raw WotLK Lua alone. Existing tools: cli/validate-335.lua, tools/validation/EffectiveExportV2.lua, tools/validation/Coverage.lua and tools/audit_world_quest_levels.py. The last tool uses only literal legacy level fixes, so it is triage only, not effective parity. Coverage measures representability, not gameplay correctness. Verify V2 schema/export and private output safeguards before use.
3. Catalogue by explicit evidence: server-only, addon-only, shared matching, shared differing, deliberately excluded, unsupported representation, unresolved. Keep a separate era/progression eligibility classification; levels, zone and ID alone cannot prove Vanilla eligibility.
4. Review field differences (title, levels, race/class, chain/prerequisite, starts/ends, objective IDs/counts, source loot/spawns, flags, event/phase and eligibility where evidenced). Separate real discrepancy, intentional correction, representation difference and unknown. Do not infer missing objective quantities from Questie codec when not represented.
5. Preserve retained four quests, existing 28 reviewed level corrections, protected IP PvP IDs and other custom modifications. Approved removals and Plainsrunning integration must follow their separately documented scope and stage; do not revive historical drafts wholesale.
6. Store raw SQL, private exports, per-record reconciliation and unpublished server facts outside public repository. Public commits contain synthetic tests, generic tooling and safe documentation only. No automatic import or deletion; present reviewed candidate batches and regression gates.

No catalogue counts claimed before an actual comparison. Formal Stage 3 implementation awaits owner acceptance of prior stages; read-only intake and source review may proceed.
