"""Resumable draft and render stages for the Gemini daily briefing."""
import argparse
import datetime as dt
import hashlib
import json
import logging
import os
import time
from pathlib import Path
from zoneinfo import ZoneInfo
from model_pipeline import SECTIONS,TOTAL_MIN,TOTAL_MAX,word_count,generate_section,clean,REF
from podcast_health import retry
from research_pipeline import collect,manifest
from site_state import SITE,RECORDS,update_feed,probe

LOG=logging.getLogger(__name__)


def save_json(path,obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")


def draft_valid(slug,root=RECORDS):
    try:
        script=(root/f"{slug}.txt").read_text(encoding="utf-8")
        report=json.loads((root/f"{slug}-report.json").read_text())
        sources=json.loads((root/f"{slug}-sources.json").read_text())
        return (report.get("draft_validated") is True
          and report["date"]==slug and report["script_sha256"]==hashlib.sha256(script.encode()).hexdigest()
          and TOTAL_MIN<=word_count(script)<=TOTAL_MAX and bool(sources["sources"]))
    except (OSError,ValueError,KeyError,TypeError):
        return False


def draft(slug):
    from generate_podcast import fetch_yorkville_weather
    RECORDS.mkdir(exist_ok=True)
    start=time.monotonic()
    report={"date":slug,"provider":os.environ.get("MODEL_PROVIDER","gemini"),"sections":{},"attempts":[],"draft_validated":False}
    report_path=RECORDS/f"{slug}-report.json"
    articles=[]
    feed_reports=[]
    used=set()
    try:
        weather=retry("Weather",fetch_yorkville_weather)
        date=dt.date.fromisoformat(slug).strftime("%B %d, %Y")
        weather_lines=weather.splitlines()
        chunks=[f"HOST1: Welcome to the Gemini Daily Briefing for {date}. Let's start with Yorkville, Illinois. {weather_lines[0]}",
          "HOST2: "+" ".join(weather_lines[1:])]
        report["sections"]["weather"]={"words":word_count("\n".join(chunks))}
        articles,feed_reports=collect()
        for category in SECTIONS:
            selection=[a for a in articles if a["category"]==category]
            if not selection:
                chunks.append(f"HOST1: We don't have enough verified {category} news to report a substantive update today.")
                report["sections"][category]={"words":0,"status":"insufficient_evidence_after_fallback"}
                continue
            section,refs,count=generate_section(category,selection,report["attempts"])
            chunks.append(clean(section))
            used.update(refs)
            report["sections"][category]={"words":count,"status":"validated","source_ids":sorted(refs),
                "turn_sources":[{"turn":i,"source_ids":REF.findall(line)} for i,line in enumerate((line for line in section.splitlines() if line.strip()),1)]}
        chunks.append("HOST2: That's our Gemini Daily Briefing. Thanks for listening.")
        script="\n\n".join(chunks).strip()+"\n"
        count=word_count(script)
        if not TOTAL_MIN<=count<=TOTAL_MAX:
            raise ValueError(f"Full script {count} words; required {TOTAL_MIN}-{TOTAL_MAX}")
        if any(not line.startswith(("HOST1: ","HOST2: ")) for line in script.splitlines() if line.strip()):
            raise ValueError("Invalid dialogue turn in assembled script")
        report.update(spoken_words=count,target_words=[2000,2200],target_met=2000<=count<=2200,
                      script_sha256=hashlib.sha256(script.encode()).hexdigest(),draft_validated=True)
        (RECORDS/f"{slug}.txt").write_text(script,encoding="utf-8")
        LOG.info("Validated draft: %d words",count)
    finally:
        report["draft_seconds"]=round(time.monotonic()-start,2)
        save_json(report_path,report)
        save_json(RECORDS/f"{slug}-sources.json",manifest(articles,feed_reports,used))


def render(slug):
    import generate_podcast as legacy
    if not draft_valid(slug):
        raise RuntimeError("No validated draft; refusing audio production")
    start=time.monotonic()
    legacy.EPISODES_DIR=SITE/"episodes"
    script=(RECORDS/f"{slug}.txt").read_text(encoding="utf-8")
    audio=retry("Render audio",lambda:legacy.render_audio(script,slug),attempts=2,delay=10)
    duration=probe(audio)
    report_path=RECORDS/f"{slug}-report.json"
    report=json.loads(report_path.read_text())
    report.update(audio_seconds=round(duration,2),audio_bytes=audio.stat().st_size,
                  audio_sha256=hashlib.sha256(audio.read_bytes()).hexdigest(),
                  render_seconds=round(time.monotonic()-start,2),audio_validated=True)
    save_json(report_path,report)
    update_feed(slug)
    LOG.info("Audio validated, %.1f seconds, %d bytes",duration,audio.stat().st_size)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["draft","render","draft-valid"])
    p.add_argument("--date",required=True)
    args=p.parse_args()
    dt.date.fromisoformat(args.date)
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    if args.mode=="draft-valid":
        raise SystemExit(0 if draft_valid(args.date) else 1)
    if dt.datetime.now(ZoneInfo("America/Chicago")).date().isoformat()!=args.date:
        raise RuntimeError("Central date changed; refusing stale generation")
    if args.mode=="draft":
        draft(args.date)
    else:
        render(args.date)


if __name__=="__main__":
    main()
