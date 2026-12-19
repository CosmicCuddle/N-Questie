# Fresh programme — Stage 5 Windows Quest Manager intake

Owner: CosmicCuddle. 19 December 2026. Isolated development only.

## Authorisation and carried obligations

Owner explicitly approved scoped Stage 4 engineering acceptance and commencement of Stage 5, carrying forward all native gameplay, compatibility, catalogue and acceptance requirements without waiver. Four of eight development stages scoped accepted (50% by count only); formal E01–E12 acceptance remains 0/12. Exact Stage 4 client 4a4876767d68a9c313e5a8a703e270e8a53cbc28 and paired IP adapter 8586976f993ae51fc6d88052a8b3034741f4a4c6. Client 829 progression / 673 effective DB checks, 82,476 compared fields zero mismatches, all three CI workflows green. 32 integrated development restrictions and 19 protected static blacklist entries in the verified direct-condition set. Core+IP full link does not prove native gameplay or all-module compatibility. E02/E04/E05, 212 numerical discrepancies, 64 IP PvP IDs, remaining custom/Plainsrunning/raid/AQ content and all existing native QA remain open. Later Blood Knight spell target discrepancy is not a manager defect.

## Verified Stage 5 baseline

The rolling handover identifies Stage 5 as the basic Windows Quest Manager, governed by the original Master Project Specification v1.0 (previously verified SHA256 c8fbc578d34068340962c5242c91e612f2f211bdeb64c3a55f88d1c26e9dbd78, NQ247 and relevant requirements/acceptance sections to reread). The actual PDF is unavailable in the current conversation/library search; historical references are not enough to reconstruct its detailed requirements. No framework, UX, editor capabilities, storage, distribution or milestone acceptance is assumed.

Tree inspection of the exact fresh head and protected archive 239f9aefb9599a36230345575a9bac4458453a9a found no manager-named source, .cs/.csproj/.sln, PowerShell or Windows installer files. This is a bounded filename inspection, not proof that no prototype exists elsewhere. Historical Windows manual-copy workaround after Directory.Move denial is not a manager implementation. Preserve archive and existing packaging/installation workflows.

## Reusable technical inventory (not a feature decision)

| Existing component | Confirmed boundary | Implication for manager review |
|---|---|---|
| tools/export_world_quests.py | Local selected quest metadata from HeidiSQL SQL/ZIP, no live server access; narrow parser | Potential offline read adapter only; do not silently broaden parser or import all private data |
| tools/generate_custom_quests.py | Legacy v1 reviewed JSON to small Lua overlay, requires positive quest level, bounded starter/ender/kill fields | Cannot be assumed to cover scaled quests, provided items, object/item objectives, restored pair or new progression rules; do not reuse as general editor |
| tools/audit_world_quest_levels.py | Offline raw/literal level comparison; does not evaluate dynamic corrections/IP | Review-only audit, not runtime truth or patch |
| cli/validate-335.lua and existing compiler | Actual effective 335 correction/compile path and preservation checks; current head green | Preserve as downstream validation authority; do not invent a second game rules engine |
| docs/NQ-VALIDATION-M2.1-INPUT-SCHEMA.md and existing validation modules | Data-only parser, strict version/schema, explicit IDs and unknown flags | Candidate import validation building blocks; recheck actual compatibility before reuse |
| docs/NQ-VALIDATION-M2-V2-EXPORTER-SPEC.md | Compiled objective structure, no full text/markers/server comparison | Existing schema boundary, not complete manager data contract |
| docs/NQ-VALIDATION-M2.2-SAFE-WRITER.md | Linux-specific GNU coreutils, no-clobber, private paths, documented races | Cannot claim Windows compatibility; preserve guarantees, test Windows separately if required |

## Bounded implementation gate

Recover the original PDF and trace Stage 5 requirements to explicit acceptance cases before choosing implementation architecture. Verify intended Windows versions/framework, import formats, read-only vs editing actions, output/approval workflow, safety boundaries and any UI requirements directly from that source. Use synthetic fixtures and isolated paths first. Do not execute imported Lua/SQL, connect to production, expose private data, overwrite user profiles, install addons, or edit approved gameplay rules. Any write path needs explicit scope, preview/validation, no silent overwrite and rollback. These are conservative engineering safeguards, not invented product requirements.

First implementation slice after source recovery: smallest spec-backed functional feature with regression checks, keeping manager code separate from addon runtime and old branches. No speculative application skeleton, release package, dependency installation, native installation or server change at intake. Existing exact Stage 4 candidate remains protected; source code unchanged here.

No stable merge, release or deployment. Request the original specification from owner or Information through existing coordination. 
