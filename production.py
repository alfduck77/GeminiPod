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
from model_pipeline import SECTIONS,TOTAL_MIN,TOTAL_MAX,word_count,generate_section,clean,REF,SectionUnavailable,length_plan,validate_section,numbers,evidence,normalized_numbers
from podcast_health import retry
from research_pipeline import collect,manifest
from site_state import SITE,RECORDS,update_feed,probe
import story_pipeline as stories
from speech_prep import prepare_speech, transition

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
          and report.get("pipeline_version")==stories.VERSION
          and stories.TOTAL_MIN<=word_count(script)<=stories.TOTAL_MAX
          and report.get("story_count",0)>=stories.MIN_STORIES and bool(sources["sources"]))
    except (OSError,ValueError,KeyError,TypeError):
        return False


def load_checkpoint(path,slug):
    try:
        data=json.loads(path.read_text(encoding="utf-8"))
        if data.get("date")==slug and data.get("version")==1 and isinstance(data.get("sections"),dict):
            return data
    except (OSError,ValueError,TypeError):
        pass
    return {"date":slug,"version":1,"sections":{}}


def restore_section(category,checkpoint):
    try:
        saved=checkpoint["sections"][category]
        raw=saved["text"]
        if saved["sha256"]!=hashlib.sha256(raw.encode()).hexdigest():
            return None
        sources=saved["sources"]
        if any(s["category"]!=category for s in sources):
            return None
        # Persist only source metadata and numeric tokens, not article bodies.
        evidence_rows=[{"id":s["id"],"title":s.get("title","")} for s in sources]
        # Old checkpoints were already validated with the literal-number checker.
        # Keep them usable without misinterpreting their stored numeric tokens.
        errors,refs,count=validate_section(raw,evidence_rows,length_plan(category)[-1][1],SECTIONS[category][2],
            number_index=saved["numeric_evidence"],legacy=saved.get("number_format")!="normalized-v2")
        if errors:
            return None
        return raw,refs,count,sources
    except (KeyError,TypeError,ValueError,AttributeError):
        return None


def weather_intro(day, report):
    """Weather is optional; never bypass validation of the remaining briefing."""
    from generate_podcast import fetch_yorkville_weather, fetch_nws_weather
    welcome = f"HOST1: Welcome to the Gemini Daily Briefing for {day}."
    weather_report = report["weather"] = {"status": "unavailable", "source": None, "failures": []}
    for source, fetch in (("Open-Meteo", fetch_yorkville_weather),
                          ("National Weather Service", fetch_nws_weather)):
        try:
            # Switch providers promptly rather than hammering a rate-limited API.
            weather = fetch()
            lines = [line.strip() for line in weather.splitlines() if line.strip()]
            if not lines:
                raise ValueError("Empty weather forecast")
        except Exception as exc:
            LOG.warning("Weather provider %s unavailable: %s", source, exc)
            weather_report["failures"].append({"source": source, "error": str(exc)})
            continue
        weather_report.update(status="available", source=source)
        intro = [f"{welcome} Let's start with the local weather. {lines[0]}"]
        if len(lines) > 1:
            intro.append("HOST2: " + " ".join(lines[1:]))
        return intro
    LOG.warning("Both weather providers unavailable; proceeding without weather")
    return [f"{welcome} The local weather forecast is unavailable today, so let's move on to the news."]


def draft(slug):
    RECORDS.mkdir(exist_ok=True)
    started=time.monotonic()
    provider=os.environ.get("MODEL_PROVIDER","gemini")
    report={"date":slug,"pipeline_version":stories.VERSION,"provider":provider,
            "sections":{},"attempts":[],"research":[],"draft_validated":False}
    report_path=RECORDS/f"{slug}-report.json"
    checkpoint_path=RECORDS/f"{slug}-stories.json"
    checkpoint={"date":slug,"pipeline_version":stories.VERSION,"stories":{}}
    try:
        saved=json.loads(checkpoint_path.read_text(encoding="utf-8"))
        if saved.get("date")==slug and saved.get("pipeline_version")==stories.VERSION:
            checkpoint=saved
    except (OSError,ValueError,TypeError):
        pass
    completed=[]
    slot=0
    restored={}
    slots=[]
    for category,(amount,_,_,_) in stories.PLAN.items():
        for _ in range(amount):
            slots.append((category,slot))
            old=stories.restore_story(category,slot,checkpoint["stories"].get(str(slot),{}))
            if old:
                restored[slot]=old
            slot+=1
    # Reuse extra stories from an earlier recovery, keeping their citation slots.
    base_slots=len(slots)
    for i in range(base_slots,base_slots+stories.MAX_EXTRA_STORIES):
        saved=checkpoint["stories"].get(str(i),{})
        category=saved.get("category")
        if category in stories.PLAN:
            old=stories.restore_story(category,i,saved)
            if old and not any(stories.same_story(old["lead"],x["lead"]) for x in restored.values()):
                restored[i]=old
                slots.append((category,i))
    excluded=[v["lead"] for v in restored.values()]
    missing_categories=list(dict.fromkeys(k for k,i in slots if i not in restored))
    try:
        date=dt.date.fromisoformat(slug)
        day=f"{date:%A, %B} {date.day}, {date.year}"
        intro=weather_intro(day,report)
        def assemble(items):
            chunks=list(intro)
            for category in stories.PLAN:
                group=sorted((x for x in items if x["category"]==category),key=lambda x:x["slot"])
                if group:
                    chunks.append(transition(category))
                    chunks.extend(clean(x["text"]) for x in group)
            chunks.append("HOST2: That's our Gemini Daily Briefing. Thanks for listening.")
            return "\n\n".join(chunks).strip()+"\n"

        def persist(item):
            checkpoint["stories"][str(item["slot"])]=item
            save_json(checkpoint_path,checkpoint)
        pools={}
        now=dt.datetime.now(dt.timezone.utc)
        if missing_categories:
            pools,feed_reports,now=stories.collect_pools(missing_categories)
            report["research"].extend(feed_reports)
        for category,slot in slots:
            item=restored.get(slot)
            if not item:
                lead,pack=stories.build_pack(category,pools[category],excluded,now,report["research"])
                if lead:
                    excluded.append(lead)
                    pack=stories.pack_ids(pack,slot)
                    result=stories.generate_story(category,lead,pack,report["attempts"],provider)
                    if result:
                        item=stories.saved_story(category,slot,lead,pack,result)
                        checkpoint["stories"][str(slot)]=item
                        save_json(checkpoint_path,checkpoint)
            if item:
                completed.append(item)

            else:
                report["sections"].setdefault(category,[]).append({"status":"no_validated_story","slot":slot})

        def extra(category,slot,items):
            nonlocal now
            if category not in pools:
                fresh,feed_reports,now=stories.collect_pools([category])
                pools.update(fresh)
                report["research"].extend(feed_reports)
            excluded_leads=excluded+[x["lead"] for x in items]
            for _ in range(2):
                lead,pack=stories.build_pack(category,pools[category],excluded_leads,now,
                                             report["research"])
                if not lead:
                    break
                excluded_leads.append(lead)
                excluded.append(lead)
                pack=stories.pack_ids(pack,slot)
                result=stories.generate_story(category,lead,pack,report["attempts"],provider)
                if result:
                    return stories.saved_story(category,slot,lead,pack,result)
            return None

        report["length_recovery"]=[]
        stories.repair_short_script(completed,assemble,
            lambda item,target:stories.expand_story(item,target,report["attempts"],provider),
            extra,persist,report["length_recovery"])
        for item in completed:
            report["sections"].setdefault(item["category"],[]).append({
                "title":item["lead"]["title"],"words":item["words"],
                "restored":restored.get(item["slot"])==item,
                "research_body_words":item.get("research_body_words"),
                "source_ids":[a["id"] for a in item["sources"] if a["used"]]})
        script=assemble(completed)
        report.update(spoken_words=word_count(script),story_count=len(completed),
                      target_words=list(stories.TARGET),target_center=stories.TARGET_WORDS)
        count=stories.quality_gate(script,completed)
        if any(not line.startswith(("HOST1: ","HOST2: ")) for line in script.splitlines() if line.strip()):
            raise ValueError("Invalid dialogue turn in assembled script")
        report.update(target_met=stories.TARGET[0]<=count<=stories.TARGET[1],
                      script_sha256=hashlib.sha256(script.encode()).hexdigest(),draft_validated=True)
        (RECORDS/f"{slug}.txt").write_text(script,encoding="utf-8")
        LOG.info("Validated draft: %d words across %d stories",count,len(completed))
    finally:
        report["draft_seconds"]=round(time.monotonic()-started,2)
        save_json(report_path,report)
        save_json(RECORDS/f"{slug}-sources.json",{"pipeline_version":stories.VERSION,
             "sources":[source for item in completed for source in item["sources"]],
             "research":report["research"]})


AUDIO_CACHE=Path("audio-cache")


def audio_checkpoint_valid(slug):
    """Bind the preserved MP3 to this exact validated script."""
    try:
        if not draft_valid(slug):
            return False
        audio=AUDIO_CACHE/f"{slug}.mp3"
        saved=json.loads((AUDIO_CACHE/f"{slug}.json").read_text())
        script=(RECORDS/f"{slug}.txt").read_bytes()
        spoken=prepare_speech(script.decode("utf-8"))
        return (saved["date"]==slug
            and saved.get("spoken_sha256")==hashlib.sha256(spoken.encode()).hexdigest()
            and saved["script_sha256"]==hashlib.sha256(script).hexdigest()
            and saved["audio_bytes"]==audio.stat().st_size
            and saved["audio_sha256"]==hashlib.sha256(audio.read_bytes()).hexdigest()
            and audio.stat().st_size>0)
    except (OSError,ValueError,KeyError,TypeError):
        return False


def render(slug):
    if not draft_valid(slug):
        raise RuntimeError("No validated draft; refusing audio production")
    if audio_checkpoint_valid(slug):
        try:
            probe(AUDIO_CACHE/f"{slug}.mp3")
            LOG.info("Restored completed MP3; skipping Kokoro")
            return
        except Exception:
            LOG.warning("Recovered MP3 failed integrity checks; rendering a replacement")
    import generate_podcast as legacy
    start=time.monotonic()
    AUDIO_CACHE.mkdir(exist_ok=True)
    legacy.EPISODES_DIR=AUDIO_CACHE
    script=(RECORDS/f"{slug}.txt").read_text(encoding="utf-8")
    spoken=prepare_speech(script)
    (RECORDS/f"{slug}-spoken.txt").write_text(spoken,encoding="utf-8")
    audio=retry("Render audio",lambda:legacy.render_audio(spoken,slug),attempts=2,delay=10)
    # Record the completed audio before any publication or decoding checks.
    save_json(AUDIO_CACHE/f"{slug}.json",{"date":slug,
        "script_sha256":hashlib.sha256((RECORDS/f"{slug}.txt").read_bytes()).hexdigest(),
        "spoken_sha256":hashlib.sha256(spoken.encode()).hexdigest(),
        "audio_bytes":audio.stat().st_size,"audio_sha256":hashlib.sha256(audio.read_bytes()).hexdigest(),
        "render_seconds":round(time.monotonic()-start,2)})
    LOG.info("Completed MP3 ready for durable artifact upload: %d bytes",audio.stat().st_size)


def publish(slug):
    import shutil
    if not audio_checkpoint_valid(slug):
        raise RuntimeError("Missing or mismatched audio checkpoint; refusing publication")
    audio=AUDIO_CACHE/f"{slug}.mp3"
    duration=probe(audio)
    meta=json.loads((AUDIO_CACHE/f"{slug}.json").read_text())
    report_path=RECORDS/f"{slug}-report.json"
    report=json.loads(report_path.read_text())
    report.update(audio_seconds=round(duration,2),audio_bytes=meta["audio_bytes"],
                  audio_sha256=meta["audio_sha256"],render_seconds=meta["render_seconds"],
                  audio_validated=True)
    save_json(report_path,report)
    (SITE/"episodes").mkdir(parents=True,exist_ok=True)
    shutil.copy2(audio,SITE/"episodes"/f"{slug}.mp3")
    update_feed(slug)
    LOG.info("Audio validated and feed updated, %.1f seconds, %d bytes",duration,audio.stat().st_size)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["draft","render","publish","draft-valid"])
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
    elif args.mode=="render":
        render(args.date)
    else:
        publish(args.date)


if __name__=="__main__":
    main()
