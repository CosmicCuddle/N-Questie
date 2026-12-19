# Stage 5 — Windows Quest Manager acceptance checkpoint
Owner: CosmicCuddle. Isolated development, 19 December 2026.

## Verified baseline
Exact ead2b682: all four workflows passed. Windows job 155987397983: 50 passed, one Lua-only skip; portable EXE startup passed. M0 job 155987397843: real compiled objective review of quests 1203 and 2784 passed; 9,164 records, 1,399 static-hidden. Disposable MySQL job 155987397700: seven real TLS, permissions and preservation checks passed.

## Remaining native acceptance (not yet authorised or executed)
Use a disposable Windows 10/11 environment, synthetic or privately approved offline input, and a dedicated test database account only. No stable merge, release, installation into the live addon, or production access.

| Check | Evidence required |
|---|---|
| Portable executable | Exact commit/hash, startup and shutdown, actual user-facing window layout and controls at normal and increased display scaling |
| Offline review | Selected IDs/ranges, missing/protected IDs, cancel and failed import retain previous review |
| Direct read-only review | Verified TLS and correct CA, refusal of excessive privileges, source records unchanged; no credentials in evidence |
| Editing and persistence | Text/objective editing, save/reopen, source conflict refusal, current drafts preserved on unsuccessful operations |
| Objective comparison and candidate | Readable report, complete effective evidence, hidden/missing/mismatch refusal; candidate only, no activation |
| Recovery | New offline folder or file, checksum verification, original contents unchanged, no overwrite |
| Native WoW validation | Separately authorised disposable client; actual objective order, credit, source markers and progression gates |
| Master database and full generation | Recover original specification, trace requirements and verify schema before implementation; not accepted |

## Boundaries
Automated Windows GUI workflow uses actual Tk controls but substitutes synthetic file-dialog selections and programmatic draft entry. It does not establish manual accessibility, native client gameplay, Windows 10 compatibility, or the full specification. Keep all prior acceptance obligations. Stage count 4/8 scoped; formal milestone count 0/12. No executable uploaded or released.
