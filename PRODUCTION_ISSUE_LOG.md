# GeminiPod production issue log

Persistent incident and improvement register. All times Central (America/Chicago). Record observed symptoms, evidence, action taken, verification, and remaining work. Keep entries even after resolution. Never record credentials or full source articles.

**Maintenance rule:** append a dated entry for each production failure, missed schedule, unexpected slowdown, publication problem, or material editorial/audio defect. Update its status when verified; link the actual run, report, commit, or issue. Distinguish a successful episode from proof that a particular fix ran. Do not change production settings merely because an item is logged.

## Issue register

| ID | First observed / recorded | Problem | Status |
|---|---|---|---|
| GP-001 | Dec 7 | Short assembled script rejected despite validated individual stories | Dec 15 recovery failure tracked in GP-010 |
| GP-002 | Dec 7 | Scheduled 10:45 a.m. run absent; watchdog had to dispatch | Open; investigation deferred by Steven |
| GP-003 | Dec 7 | Intermittent Gemini API 503/504 errors | Open; model-selection changes deferred by Steven |
| GP-004 | Dec 7 | Dependency installation and audio rendering slow despite cache hit | Open; efficiency investigation |
| GP-005 | Dec 6–7 | Duplicate topics, weak editorial coverage, betting/prediction/filler | Open; Phase 3 |
| GP-006 | Dec 6 | GDELT discovery 429/timeouts, inadequate source discovery | GDELT removed Dec 8 (pending merge); source discovery still open, GitHub issue #1 |
| GP-007 | Dec 4–6 | Speech pronunciation and transition problems; temporal wording | Speech fix released; listen for regressions; chronology work remains open |
| GP-008 | Dec 4 | Podcast duration missing until playback | Previously addressed; monitor retained feed metadata |
| GP-009 | Dec 7 | Confirmed wrong college football bowl matchup in published episode | Open; factual validation defect |
| GP-010 | Dec 15 | Short-script recovery crashed while selecting an extra story | Fixed and tested offline. Live use pending |
| GP-011 | Dec 17 | Open-Meteo rate limit aborted production before research | Fallback implemented; 53 offline tests passed; live verification pending |

## 2026-12-07 — Production incident and successful recovery

**Outcome:** Episode published and publicly verified; Steven confirmed receipt at approximately 11:56 a.m. Final episode: 2,844 spoken words, 11 stories, 21 minutes 33 seconds. Recovery production run completed successfully at 11:52:29 a.m.

### Timeline
| Central time | Event |
|---|---|
| 10:45 a.m. | Scheduled primary run expected; no corresponding run appeared before watchdog activation. Later scheduled slots were not yet due. |
| 10:57:02 a.m. | Independent watchdog invoked; public RSS check found zero entries for Dec 7. |
| 10:57:42 a.m. | Watchdog dispatched recovery attempt 1 of 3. |
| 11:10:57 a.m. | Draft failed final word-count gate: 2,642 words vs required 2,700–4,000; 58 words short. Validated stories and diagnostics preserved. |
| 11:11:04 a.m. | Failed production workflow concluded. No audio or episode published. |
| 11:32:06 a.m. | New production run triggered by merge of script-length repair PR #3. |
| 11:32:26–11:32:56 a.m. | Python/Kokoro cache hit and restore (~30 seconds). |
| 11:32:56–11:36:48 a.m. | Dependency installation (~3 min 52 sec), despite cache hit. Torch 2.15.0 and CUDA-related packages present in install output. |
| 11:36:48–11:40:47 a.m. | Draft generation/validation (~3 min 59 sec); 10 restored stories plus one new NFL story. One politics slot remained unfilled. |
| 11:40:49–11:51:52 a.m. | Audio rendering (~11 min 3 sec). |
| 11:51:55 a.m. | Audio validated and RSS updated. |
| 11:52:29 a.m. | Production and deployment completed, including public feed/audio verification. |
| ~11:56 a.m. | Steven confirmed episode received. |

### GP-001 — Word-count gate / length recovery
- Root failure: individually valid stories did not guarantee total length; missing stories and API instability contributed.
- Steven rejected reducing the minimum and explicitly approved three changes only: target 3,200 words; evidence-backed expansion of underlength drafts; add distinct researched stories if expansion is insufficient.
- PR #3 merged, commit `e0375ea770527255d800cbf69c9bd9c70aeef923`. Hard range remains 2,700–4,000. The new recovery path is bounded (up to five additional stories), checkpoints progress, and retains validation.
- Offline tests passed, including simulated 2,642- and 2,200-word drafts, unavailable evidence, and additional-story fallback.
- **Verification caveat:** the live recovery run succeeded with 2,844 words, but archived report has `length_recovery: []` and `target_met: false`. Ordinary missing-slot recovery was enough to pass the existing hard minimum. The newly implemented expansion/additional-story logic was not exercised live. Keep this item open for live-path verification; do not claim it resolved the actual incident by expansion.
- Follow-up: inspect a future genuine underlength recovery; consider an isolated replay with real evidence if explicitly approved. Do not lower the floor.

### GP-002 — Missed schedule
- No primary 10:45 a.m. scheduled production run was recorded before the 10:57 watchdog check. Cause not established.
- Watchdog successfully found the missing episode and triggered recovery, so it performed its intended function.
- Steven declined scheduling changes/investigation in the Dec 7 repair scope. Keep logged; no schedule/watchdog changes.

### GP-003 — Gemini API failures
- Failed run logs show 21 HTTP 503 responses and 2 HTTP 504 responses. All three configured model choices experienced intermittent failures; successful calls also occurred.
- The successful recovery still encountered four API errors among eight story-generation attempts.
- Steven declined model-selection changes in the Dec 7 repair scope. Keep open for tracking; no model ordering, retry, or provider changes made.

### GP-004 — Production speed / dependency installation
- Steven observed slow dependency installation. Logs confirm ~30 sec cache restore, ~3 min 52 sec dependency install, ~4 min draft and ~11 min audio render. End-to-end recovery run ~20 min 23 sec.
- Cache was a hit, but package installation still occurred; caching downloads does not eliminate installation. Torch and CUDA-related dependencies were installed. Actual hardware use and whether those packages are necessary have not been established.
- Follow-up (not yet implemented): benchmark current dependency and rendering costs, evaluate CPU-only Torch compatibility and safe reusable environment/model caching, measure total runtime before/after; preserve known-good production behavior. No production change authorized by logging this.

### GP-005 — Editorial quality observations
- The Dec 7 archived report lists two separate business stories covering the Tesla/SpaceX merger talks ending. This is confirmed duplicate-topic selection, despite technical validation.
- The report also lists an NFL early betting-odds story, contrary to the preference for substantive sports coverage without gambling promotion; review actual script before judging wording. One politics slot was unfilled.
- Earlier Dec 6 experimental review found duplicate Nvidia coverage, weak Chiefs coverage, MLB historical filler, and college football speculation (see handoff).
- Follow-up: Phase 3 research and cross-category deduplication; evaluate actual script quality, source diversity, chronology and priority coverage. No fix claimed.

### Evidence
- [Failed production run](https://github.com/alfduck77/GeminiPod/actions/runs/47872853300)
- [Watchdog run](https://github.com/alfduck77/GeminiPod/actions/runs/47872720895)
- [Script-length repair PR #3](https://github.com/alfduck77/GeminiPod/pull/3)
- [Successful recovery/deploy](https://github.com/alfduck77/GeminiPod/actions/runs/47879921558)
- [Archived Dec 7 production report](scripts/2026-12-07-report.json) and [script](scripts/2026-12-07.txt)

## Earlier issues — carried forward from development handoff and prior listener reports

### GP-006 — News discovery (open)
GDELT returned 429 on its first targeted request in Dec 6 integration run 47666910819; earlier timeouts reported. Experimental circuit breaker is not a production discovery fix. Keep [Phase 3 issue #1](https://github.com/alfduck77/GeminiPod/issues/1) open until alternatives demonstrate better source yield, relevance, reliability, and cost. Dec 6 integration run failed with no college football; experimental recovery generated 3,031 words/11 stories but editorial quality still needed work.

**Dec 8, GDELT removed.** Production records for Dec 4 to Dec 8 (`scripts/2026-12-0*-report.json`) show 53 GDELT targeted searches and zero successes; every request timed out. Each attempt also waited on a 5.2-second throttle, so the searches only added run time. GDELT is removed from `story_pipeline.py`, `production.py` and the allowed-domain list in `research_pipeline.py`; stories now come only from the publisher feeds. Do not re-add GDELT. Better source discovery remains open under issue #1: prefer additional publisher RSS feeds that GitHub runners can read and that serve full article text.

### GP-007 — Speech and chronology (partially addressed)
Earlier listener reports: Kelce mispronounced, ERA spoken incorrectly, stretched category transitions, temperatures spoken as "F" rather than Fahrenheit, and a Chiefs game described as upcoming after it had occurred. Speech-only release [PR #2](https://github.com/alfduck77/GeminiPod/pull/2) merged Dec 6 with listener approval. Pronunciation and transition tests passed; ongoing listening is necessary. Chronology/score validation and research improvements remain separate, experimental work. Do not imply speech changes fixed stale news.

### GP-008 — Missing episode duration (monitor)
Earlier listener reported Pocket Casts did not show episode length until playback. Duration metadata was addressed previously; Dec 7 workflow explicitly passed "Include measured duration for every retained episode." Monitor for recurrence; no claim that every client displays it correctly.

## Template for future entries
- ID / date / time / status:
- Symptom and impact:
- Run/report links:
- Confirmed cause (or unknown):
- Action taken and changes explicitly deferred:
- Verification and remaining work:

Related: [development handoff](DEVELOPMENT_HANDOFF.md), [Phase 3 issue #1](https://github.com/alfduck77/GeminiPod/issues/1).

## 2026-12-07, 12:43 p.m. — GP-009: Incorrect Gator Bowl matchup (confirmed)

- Listener report: Steven identified that today's published episode incorrectly paired Missouri with Louisville in the Gator Bowl.
- Archived script confirms the error: the college football segment says the Dec 30 Gator Bowl is Louisville against Missouri. This is a script-generation/validation issue, not speech rendering.
- Correct matchups: Louisville vs. Auburn, TaxSlayer Gator Bowl, Dec 30, 2026; Missouri vs. Baylor, Kinder's Texas Bowl, Dec 31, 2026. Both were officially announced Dec 6, before production.
- Official verification: [Auburn Athletics announcement](https://auburntigers.com/news/2026/12/06/auburn-returns-to-gator-bowl-after-52-years-to-face-louisville), [Missouri Athletics announcement](https://mutigers.com/news/2026/12/06/mizzou-headed-to-houston-for-kinders-texas-bowl-vs-baylor), [SEC bowl assignments](https://www.secsports.com/news/2026/12/2026-27-sec-football-bowl-season-assignments-announced).
- Source manifest: college story used only CBS Sports source S551, [bowl game rankings](https://www.cbssports.com/college-football/news/college-football-bowl-game-rankings-2026-27-every-postseason-matchup). Original article text could not be independently retrieved during incident review; whether the error originated in the source or the model's interpretation is not established.
- Confirmed validation gap: `model_pipeline.validate_section` checks citation IDs, numeric literals, length, and dialogue structure, but does not verify team-opponent-event relationships. A cited sentence containing an incorrect matchup can pass those checks.
- Recommended repair (not yet implemented): ingest official bowl/sports schedules as structured records; cross-check teams, opponents, event name, date, and status as a linked tuple, not isolated words or numbers. Reject or regenerate conflicting turns; omit unverified matchups rather than guess. Add regression fixtures for this exact wrong pairing and the two correct pairings; audit other bowl claims from today's script. Tie into Phase 3 and GP-007 chronology work. Retain existing validation and length requirements.
- Evidence: [archived script](scripts/2026-12-07.txt), [source manifest](scripts/2026-12-07-sources.json), [successful production run](https://github.com/alfduck77/GeminiPod/actions/runs/47879921558).
- Status: confirmed/open. No production code changed; published audio not replaced.

### GP-009 follow-up — Dec 7, 6:48 p.m. Central
Steven inspected the original CBS Sports article and confirmed it correctly identifies Louisville vs. Auburn. This shifts the evidence toward a model-generation/interpretation error rather than a source reporting error. Auburn and Missouri both use the Tigers nickname; Steven identified possible mascot/entity confusion. This is a plausible hypothesis, not a demonstrated internal cause. Add a regression case for shared team nicknames: resolve teams to canonical school/team IDs, use full school names in matchup validation, and reject cross-team substitutions even when mascot names match. No production code changed.

## 2026-12-15 — GP-010 — Short-script recovery

[Run 72](https://github.com/alfduck77/GeminiPod/actions/runs/49546163817/job/152547990017) stopped at 7:20 a.m. Central. During recovery, the extra-story callback passed an obsolete sixth argument to `build_pack`. The earlier tests substituted a test callback and missed this error. [Run 73](https://github.com/alfduck77/GeminiPod/actions/runs/49549013206) verified the public feed and MP3 at 7:42 a.m. The [published report](scripts/2026-12-15-report.json) records 3,669 words across 12 stories. This happened before the fix.

Removed the unused argument. Expand existing stories first and stop recovery at 2,700 words. If needed, accept up to two additional validated stories across attempts. The normal 3,200-word goal and publication requirements remain unchanged.

The offline draft test reproduced the original TypeError before the change. All 47 tests passed afterward, including rejection of a short story, recovery from a saved draft, and enforcement of the two-story cap. Check the next naturally occurring short draft's `length_recovery` events for live verification.


## 2026-12-17 — GP-011 — Weather provider single point of failure

- [Watchdog run 94](https://github.com/alfduck77/GeminiPod/actions/runs/50107390291) found no December 17 entry in the public RSS feed at 10:57 a.m. Central and dispatched recovery attempt 1 of 3.
- [Production run 81](https://github.com/alfduck77/GeminiPod/actions/runs/50107558823) passed all 47 preflight tests, then Open-Meteo returned HTTP 429 on three weather attempts from 11:00 to 11:01 a.m. Central. No stories, audio, or publication resulted. This was not a Gemini API or length-recovery failure. No scheduled primary run was visible in the checked workflow list (see GP-002).
- Steven approved the fix: attempt Open-Meteo once, then the National Weather Service point forecast for Yorkville if the first provider errors or returns no usable data. If both fail, give a brief factual unavailability notice and continue news production. Forecast data is labeled as such, not presented as a current observation. Provider choice and failure reasons are saved in the draft report.
- Offline regression: 53 tests passed, including simulated 429, fallback success, both providers failing, empty response, NWS point/forecast HTTP contract and production draft validation with both providers unavailable. No Gemini calls, audio generation, or live NWS request used for these tests. Existing quality gates, story counts and length limits unchanged.
- Live verification pending: inspect next production run and its archived report to confirm actual weather provider and public feed/audio. A successful episode with Open-Meteo alone is not live proof of NWS fallback.
