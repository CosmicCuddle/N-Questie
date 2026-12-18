# Fresh programme — Stage 1 native QA and Stage 2 intake

Date: 18 December 2026. Owner: CosmicCuddle. Development only; not a release.

## Stage 1 evidence

Tested baseline: 401bf4201e4ab841af2ea6d691849cfe1646d46e, tree fbb3aa60699b7728288bf1ef62fa0f823cc9c016 (same tree as 335 at 26053bd28b0df3a01e5859f779d5f3cb4f57b221). Owner manually copied the verified staged addon after Windows Directory.Move access-denied errors. Original addon retained as backup; no SavedVariables reset requested. No server changes.

Owner explicitly reported PASS for all eight functional checks:
- World-map available quest icons
- Minimap quest objectives
- Quest tracker
- Questie search
- My Journey
- Previous Questie settings retained
- VoiceOver
- Marker changes on accept/complete

Lua errors enabled; owner reported only MultiBot LibDBIcon-1.0 missing LibDataBroker-1.1 and DungeonClear.lua:2226 nil schema. Neither stack directly names N-Questie. Causality/loading-order compatibility unresolved; do not change unrelated addons as part of this test. Windows installer move failure remains unresolved; manual copy succeeded. No claim of complete compatibility or formal owner milestone acceptance yet. Stage 1 functional gate passed; E01 formal acceptance pending.

## Stage 2 intake

Owner-approved retained quest handover dated 18 December 2026 defines scope: 2001 (preserve exact revision-9 record), 1207–1209 (add only after review). No server gameplay, rewards, text or progression changes.

- 2001 Ravenclaw Cleanup: existing overlay, historical native lifecycle verified; repeat regression as needed.
- 1207 The Kirin Tor Aid: min 18, level 21, Horde mask 690, Barrens 17, flags 0; Thugg NPC 1209 start/end; item 166 x20.
- 1208 Northwatch Intel: same eligibility and NPC; item 167 x15.
- 1209 WANTED: The Northwatch Guard: same eligibility and NPC; items 160,161,162 x1 each, retain item slot order.

Archived sources: item 166 NPC 3677; item 167 GO 2013; items 160/161/162 NPCs 3506/3526/3393 respectively. Current source links, coordinates, conditions/prerequisites and IP eligibility still require verification. Text discrepancies are intentionally unchanged; actual server counts authoritative.

Review existing drafts #457 (source provisioning) and #459 (owner QA packaging); do not merge or resume the previous programme. #457 reports offline source provisioning and mutation tests passing but two M2 count-pin failures. #459 pins prior source d815548cbfef88d9f0c1f429ea7e6bf48214cddc. Retrieve actual latest source, comments and prior native observations before transplanting only relevant reviewed code. Preserve 2001 and all existing corrections; verify no collisions, all-or-nothing provisioning and rollback, compiled pointers, count and marker accuracy, cache revision, IP eligibility and ordinary quest regression. Historical tests are not evidence for a new commit.

No code, workflow, database, archive branch, stable branch or installed client modification in this checkpoint. No private raw source data published. Fresh eight-stage programme governs; historic docs retained as evidence.
