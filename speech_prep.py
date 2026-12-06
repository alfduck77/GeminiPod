"""Deterministic speech preparation; never modify the validated source script."""
import json
import re
from pathlib import Path

OVERRIDES = Path(__file__).with_name("pronunciation_overrides.json")
TRANSITIONS = {
    "business": "Now let's look at the latest developments in business and the financial markets.",
    "politics": "Let's turn to the latest developments in United States politics.",
    "nfl": "Now let's move to the National Football League, including news about the Kansas City Chiefs.",
    "mlb": "Turning to Major League Baseball, let's look at the latest developments.",
    "college": "Finally, let's turn our attention to college football.",
}

def prepare_speech(text, overrides=None):
    if overrides is None:
        overrides = json.loads(OVERRIDES.read_text(encoding="utf-8"))
    text = re.sub(r"(?<=\d)\s*°\s*F\b", " degrees Fahrenheit", text, flags=re.I)
    text = re.sub(r"(?<=\d)\s*mph\b", " miles per hour", text, flags=re.I)
    text = re.sub(r"(?<=\d)\s*%", " percent", text)
    text = re.sub(r"\bERA\b", "earned run average", text)
    text = re.sub(r"\b(NFL|MLB|GDP|CPI|CEO|FBI|SEC|AI|UAW)\b", lambda m: " ".join(m[0]), text)
    text = re.sub(r"\$(\d[\d,.]*)\s*(billion|million|trillion|[BMT]\b)", lambda m: m[1]+" "+{"b":"billion","m":"million","t":"trillion"}.get(m[2].lower(),m[2].lower())+" dollars", text, flags=re.I)
    text = re.sub(r"\b(\d+)-(\d+)(?:-(\d+))?(\s+(?:overall\s+)?record\b)", lambda m: m[1]+" wins and "+m[2]+" losses"+(" and "+m[3]+" ties" if m[3] else "")+m[4], text, flags=re.I)
    # Apply once, with word boundaries and longest matching name first.
    names = sorted(overrides, key=len, reverse=True)
    if names:
        pattern = r"(?<!\w)(?:" + "|".join(re.escape(n) for n in names) + r")(?!\w)"
        lookup = {k.casefold():v for k,v in overrides.items()}
        text = re.sub(pattern, lambda m: "["+m[0]+"](/"+lookup[m[0].casefold()]["phonemes"]+"/)", text, flags=re.I)
    return text

def transition(category):
    return "HOST2: " + TRANSITIONS[category]
