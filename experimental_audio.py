"""Render listenable development artifacts without publishing or calling Gemini."""
import argparse
import datetime as dt
from pathlib import Path
from speech_prep import prepare_speech
import generate_podcast as renderer

RECORDS=Path("records")
AUDIO=Path("audio-cache")

SAMPLE="""HOST1: In Yorkville, the temperature is 32°F, and the wind is blowing at 15 mph.
HOST2: Now let's turn our attention to the Kansas City Chiefs. Travis Kelce is a tight end.
HOST1: Moving over to Major League Baseball, the pitcher has a 2.35 ERA and a 9-3 record.
HOST2: Let's take a look at business and the financial markets. Revenue was $2.4 billion, up 3.7%.
"""

def prepare(source):
    RECORDS.mkdir(exist_ok=True)
    text=source.read_text(encoding="utf-8")
    spoken=prepare_speech(text)
    (RECORDS/f"{source.stem}-spoken.txt").write_text(spoken,encoding="utf-8")
    return spoken

def render(text,slug):
    renderer.EPISODES_DIR=AUDIO
    return renderer.render_audio(text,slug)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["sample","archived","prepare"])
    p.add_argument("value",nargs="?")
    args=p.parse_args()
    RECORDS.mkdir(exist_ok=True)
    if args.mode=="sample":
        source=RECORDS/"sample.txt"
        source.write_text(SAMPLE,encoding="utf-8")
        spoken=prepare(source)
        render(SAMPLE,"sample-before")
        render(spoken,"sample-after")
    elif args.mode=="archived":
        date=dt.date.fromisoformat(args.value).isoformat()
        source=RECORDS/f"archived-{date}.txt"
        source.write_text((Path("scripts")/f"{date}.txt").read_text(encoding="utf-8"),encoding="utf-8")
        (RECORDS/"ARCHIVED-AUDIO-NOTICE.txt").write_text("Historical script for speech comparison only. Not newly researched or validated. Never publish to production.\n",encoding="utf-8")
        render(prepare(source),source.stem)
    else:
        prepare(Path(args.value))

if __name__=="__main__":
    main()
