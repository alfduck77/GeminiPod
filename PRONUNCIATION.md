# Pronunciation sources and workflow

Use Kokoro's bundled Misaki lexicon first; do not duplicate it. Misaki supports
inline overrides using `[word](/phonemes/)` (https://github.com/hexgrad/misaki).
The supplemental JSON holds only reviewed exceptions with source and status.
Kokoro's phoneme alphabet is not identical to arbitrary IPA.

Prioritize primary/self-spoken pronunciations and official media guides:
- NFL: https://www.pro-football-reference.com/friv/pronunciation-guide.htm (compiled from team guides)
- MLB: https://www.baseball-reference.com/friv/baseball-player-name-pronunciation-guide.shtml
- Official MLB seasonal guide: https://www.baseballamerica.com/stories/official-mlb-player-name-pronunciations-for-2026/
- Public figures: https://www.loc.gov/nls/who-we-are/guidelines-and-specifications/say-how/
- Broadcasters: https://pronounce.voanews.com/about.php
- Athletes, politicians and other newsmakers: https://cdn.thenameengine.com/
- Machine-readable pronunciation data: https://github.com/kylebgorman/wikipron and https://github.com/open-dict-data/ipa-dict
- Candidate merged lexicon: https://github.com/JackDanger/open-english-pronouncing-dictionary

Do not bulk import any external data until license, attribution, language,
phoneme compatibility and regression performance are reviewed. These references
are lookup sources, not automatically licensed datasets. Keep verified overrides
in version control; test text replacement without Kokoro, then listen to short
audio samples before approving pronunciations. Keep the original script intact.
