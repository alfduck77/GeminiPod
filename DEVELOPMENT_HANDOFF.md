# GeminiPod development handoff — December 6, 2026

## Resume here
Read the ongoing [production issue log](PRODUCTION_ISSUE_LOG.md) for dated incident records, verification status, and deferred work. Append new production or material editorial/audio issues there and update status only when verified. The Dec 7 incident and successful recovery are recorded there.

Read this file and open [issue #1](https://github.com/alfduck77/GeminiPod/issues/1) before continuing development. Verify actual current branch heads, recent production runs and the live feed; do not assume this snapshot remains current. Keep this document updated at meaningful milestones.

## Production release
- Original working baseline: `25975dc630e9452616a28c68f96a24a278461a26`, preserved on `baseline/2026-12-05`.
- Listener-approved speech-only release [PR #2](https://github.com/alfduck77/GeminiPod/pull/2), merged with Steven's approval on Dec 6 at `26131d1c44a7422c490690a4a235e7212994be1e`. Release tests passed in run 47668861398. Verify the first normal production episode after merge. A main-branch Python change triggers the production workflow; do not duplicate the run unnecessarily.
- Included: deterministic weather sentences, full category transitions, spoken text separate from source script, audio checkpoint hash tied to spoken text, pronunciation dictionary and regression tests. Steven approved all nine Pod Insights corrections and earlier Kelce sample. AM/PM normalization passed text tests but was intentionally not separately audio-tested; evaluate during ordinary listening. Preserve both existing voices and feed retention/privacy settings unless instructed otherwise.
- Research/story selection remains the original production implementation. Do not claim ESPN/GDELT/recovery improvements were released.

## Experimental work preserved
- `dev/accuracy-speech` head at handoff: `f324d08e1c787a6bf44ae521c0c0fed3eb0f7223`. It includes the speech improvements plus experimental chronology, independent scoreboard validation, editorial exclusions, GDELT circuit breaker and search refinements, bounded alternative-story selection, checkpoint recovery. It predates the speech-only merge; reconcile with main before further changes. Do not blindly merge the entire branch.
- ESPN single-date requests resolved date-range errors in experimental live runs. Verify per-date HTTP results; partial coverage is not proof of every game. Chronology checks remain heuristic and may falsely reject or miss claims.
- GDELT remains unavailable: HTTP 429 on first targeted request in integration run 47666910819. Circuit breaker stopped repeated attempts; it does NOT solve source quality. Previous runs repeatedly timed out. Finding better research sources is a mandatory Phase 3 requirement, not optional. See issue #1.
- Integration run 47666910819 failed final gate with 10 stories and no college football; preserved checkpoint. Targeted recovery run 47668025229 passed 57 offline tests and generated 3,031 words across 11 stories, all five categories. Actual review still found duplicate Nvidia coverage, weak Chiefs coverage, MLB historical filler and college football speculation. A successful validation is not evidence of editorial quality. Artifacts are time-limited; experiment records retained 30 days and audio 14 days. Preserve durable benchmark summaries and fixtures in GitHub.
- Remove or isolate temporary hard-coded one-off experimental recovery paths before production release. Avoid redundant API calls and audio rendering. Reuse validated checkpoints where compatible, and revalidate dates/sources when restoring. Keep automated checks, logs, original scripts and source provenance.

## Next session — priorities
1. Check post-merge main workflow and live RSS/Pocket Casts publication status; inspect production logs and actual script. Confirm no regression in production reliability. If failed, diagnose before making further changes; baseline remains available.
2. Resume Phase 3 from issue #1, not from scratch. Todoist priority 1 reminder Dec 7 7 AM Central: https://app.todoist.com/app/task/6j7Xj6f924fRH339 . Compare multiple news discovery approaches against the same representative queries and RSS-only baseline, across multiple days. Measure actual accessible evidence, editorial relevance, source diversity, freshness, extraction, duplication, reliability, runtime and cost. Verify terms/quotas; no paid commitments without approval. Persist negative results and reusable code. No Kokoro for research-only tests. Keep issue open until meaningful improvement is demonstrated and Steven approves closure.
3. Improve research and accuracy together: duplicate-topic detection across categories, prioritize Chiefs/Royals and substantive business/US politics, replace prediction/betting/filler, independent chronology/status and score checks, precise event vs publication dates, market timestamps and geography. Review actual scripts, not just automated validation results. Validate in isolated branch. Avoid weakening gates simply to pass.
4. Later: Phase 4 natural presentation and intro/outro; Phase 5 efficiency (dependency/model caching, avoid reinstalling/recomputation, segment reuse, benchmark resource use); Phase 6 longer-term reliability, targeted recovery and watchdog. Maintain working main, test independently, obtain explicit approval before merging. User wants to learn GitHub and design decisions along the way.

## Proposed editorial change — select the whole episode before drafting

Build one rundown from the collected reporting before Gemini writes any stories. Group articles about the same event across publishers and categories, assign the event to one category, and reserve alternate stories with enough readable evidence. Compare the rundown against recent **published** episodes. Keep coverage of a recurring subject only when the reporting establishes a material new development.

Keep GeminiPod's existing story-level drafting, validation, and same-day recovery. Save the rundown alongside those checkpoints so an interrupted run keeps approved stories and fills only missing slots from its alternates. Use existing search and source records as inputs. Try URL and headline/event checks first, with no mandatory extra Gemini review call. Rerank or replace a duplicate before the writer sees it.

### Verification

- Replay the [December 7 script and sources](scripts/2026-12-07.txt): the Tesla/SpaceX merger talks ending should receive one assignment, even when covered by different outlets.
- Replay the [December 8 script](scripts/2026-12-08.txt): the Guardians pitch-rigging verdict should be assigned once across Politics and MLB. Merge overlapping coverage of the Nvidia counsel's testimony into one story, allowing a separately sourced material development if it warrants its own slot.
- Use a prior-day story with a fresh source link but no material development as a negative control. Use a genuine follow-up as a positive control.
- Confirm a saved same-day rundown can resume without rewriting approved stories. Run a script-only pilot and review coverage, repetition, source support, length, and Gemini call count before considering production changes.

This proposal borrows BTH's episode-wide story assignment and prior-episode comparison. [BTH draft PR #4](https://github.com/alfduck77/beyond-the-headlines/pull/4) also shows why the completed script still needs a read for missed repeats. This is separate from news discovery research in [Phase 3 #1](https://github.com/alfduck77/GeminiPod/issues/1).

## Operating preferences
Free or low-cost APIs, substantial factually supported daily news, nonpartisan politics, Yorkville weather, Chiefs/Royals focus, college football, no gambling promotions or padding. Aim for meaningful 20–30 minute episodes without rigidly sacrificing reliability or accuracy. Private/unlisted feed, retain eight episodes. Never promise assistant work between chats; GitHub workflows can run independently. Report real outcomes and blockers. Update this handoff and issue #1 as investigation progresses.
