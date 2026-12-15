# GeminiPod

Daily two-host briefing (Yorkville weather, business, politics, NFL/Chiefs, MLB/Royals, college football). Feed: https://alfduck77.github.io/GeminiPod/feed.xml

## Publishing and recovery
Set Settings > Pages > Source to **GitHub Actions**. The workflow explicitly deploys a Pages artifact. Initial migration preserves existing audio and feed, and deletes tracked legacy files under docs only after the public episode is verified. No history rewrite is needed; old commits still contain the first two audio files.

- 10:45 AM, 11:15 AM, 12:15 PM Central: production or recovery; 1:15 PM: public watchdog. Schedule timezone is America/Chicago.
- A published current episode with archived records skips generation. Force regeneration is an opt-in manual input.
- A validated draft artifact is saved before audio rendering. A full site snapshot is saved before deployment. On a later run, recover the prior state from the Actions artifact or from the live feed, preserving up to eight episodes. Never discard existing episodes if recovery fails.
- Only text records (script, source metadata and execution report) are committed to main; generated audio and RSS are not committed. Site and diagnostic artifacts expire automatically.
- Existing feed URLs/GUIDs are preserved. A failed deployment can be retried without another model call if its snapshot survives.
- All workflows depend on GitHub availability; the watchdog is separate from production but not independent of GitHub outages.

## Research and content quality
Research fetches up to 20 items per feed, filters dated articles to 72 hours with preference for the last 24, expands searches where evidence is sparse, ranks and deduplicates, extracts bounded article text, checks similar earlier coverage, and records feed failures. Related headlines from different publishers are only a corroboration heuristic. Selected sources and their IDs are recorded without retaining full third-party article text.

GeminiPod plans 12 individually validated stories across five categories, plus weather. The usual goal is 3,200 spoken words. Publication requires 2,700–4,000 words, at least ten stories, all five categories, at least three business stories and at least two politics stories.

If the script falls below 2,700 words, the system first tries to expand existing stories using their original sources. If it still falls short, it can add at most two distinct stories across all attempts for that draft. Each must pass the same research, citation and length checks as a regular story. Recovery stops as soon as the script reaches 2,700 words. A shorter draft cannot proceed to audio.

Every news turn must cite supplied IDs before speech cleanup, and digit-form numerical literals must appear in cited evidence. This is a mechanical grounding check, not proof that all claims are factually correct. Missing coverage is disclosed rather than invented; the system will fail if the resulting script is too short. Reports include source IDs, counts, model attempts, timings, validation, audio duration and checksums. Show notes contain links to used sources.

## Models
Default: Gemini using GEMINI_API_KEY; existing model fallback order is retained. The OpenAI-compatible adapter is opt-in: set repository variable MODEL_PROVIDER=openai-compatible and COMPATIBLE_MODEL, and secrets COMPATIBLE_BASE_URL (API base ending in /v1) and optionally COMPATIBLE_API_KEY. The configured endpoint must be reachable by the GitHub-hosted runner. No model endpoint is provided by this repository; do not expose a private home inference server without appropriate network/authentication protections. The manual Compare Gemini and compatible model workflow compares the two providers on the same evidence without publishing. It consumes their API quotas. The default remains Gemini until an alternative is configured and benchmarked.

## Maintenance
requirements.txt pins direct dependencies and important transitive packages from the successful December 2 run, not a complete lockfile. Dependencies and the downloaded model are cached. Test compilation and unit tests run before production without API calls. Review Actions summaries and diagnostic artifacts if a run fails. GitHub Pages settings and real model availability must be verified by successful execution.
