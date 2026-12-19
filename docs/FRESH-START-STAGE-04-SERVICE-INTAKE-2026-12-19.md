# Stage 4 — isolated progression-service foundation (19 December 2026)

Owner accepted scoped Stage 3 audit and authorised isolated Stage 4 development/testing. No live installation, stable merge or release. Original specification NQ79–93, NQ94–107, NQ246 and E04/E05 governs.

## Historical dependencies

IP draft [#186](https://github.com/CosmicCuddle/mod-individual-progression/pull/186) at 7665413a9b943fdd7b52578f433bbeb64845246e and Companion draft [#9](https://github.com/CosmicCuddle/Individual-Progression-Companion/pull/9) at c8ae76b78737228f0c3af92b03c72ed4ece1f2d4 remain unmerged. Their raw stage-only notification and named chat reply cannot guarantee freshness or convey effective access. Current IP master 3246f8e078888eddea06bdb0c246b26cb436ca23 distinguishes raw earned progression, effective access, configured progressionLimit (zero means no cap), and enabled. Do not infer one from another. Preserve drafts and existing consumer API; do not use legacy chat replies as authority.

## This increment

The actual isolated Lua module provides a transport-independent state machine and read-only snapshots. It is deliberately **not in the TOC** and has no runtime registration, event driver or network transport. Test the real module with injected clock/send and synthetic server-origin envelope validation. Normal interval 180s; timeout10s; age360s; retry30/60/180s; one pending correlated request; invalidation on stop/session switch; unchanged state refreshes freshness only. A trusted change hint requests verification, coalesces during a pending lookup, and cannot directly publish a stage. The version field here is an internal typed-envelope version, not an approved wire protocol. The future event driver must supply unique session tokens across reloads, monotonic time, and one shared instance. No authentication or anti-spoofing claim is made from synthetic origin flags.

## Separate adapter approval gate

Propose read-only self-only silent request/response transport with correlation token, session/character/realm, raw/effective stage, configured limit and enabled. A server-origin hint triggers a fresh query; polling recovers missed hints from out-of-band writers and changes to paid access. Verify supported core ingress and server-origin delivery, ordinary/GM branch, rate limit and strict bounded parsing before selecting wire representation. No chat command polling or mutation, no account/other-player lookup, no credentials. No permanent Companion UI dependency. Need explicit adapter approval per NQ84 before IP/core edits; verify exact current installed core/IP versions and cross-project development branches first. Server/client authenticity and native event semantics not yet proven.

## Next

Implement central reviewed eligibility rules and targeted refresh with accepted/history protection; do not guess stage assignments. Recover authoritative PvP list and keep all Stage 3 carry-forward obligations. E02/E04/E05 remain open. Native matrix: login/reload, same-character stale replies, foreign/malformed, GM branch, timeouts/expiry, decrease/cap/disabled, entitlement change, missed hint, no Companion, active/history preservation, original settings and custom quests. Scope tests proportionately.
