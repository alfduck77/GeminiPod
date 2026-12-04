"""Maintain an eight-episode Pages snapshot outside of Git."""
import argparse
import datetime as dt
import email.utils
import html
import json
import logging
import re
import shutil
import subprocess
import time
from pathlib import Path
from urllib.request import Request,urlopen
from xml.etree import ElementTree as ET
from podcast_health import BASE, MIN_BYTES, retry, public_check

LOG=logging.getLogger(__name__)
KEEP=8
SITE=Path("site")
RECORDS=Path("records")
LEGACY=Path("docs")
RECOVERY=Path("recovery")
ITUNES="http://www.itunes.com/dtds/podcast-1.0.dtd"
ET.register_namespace("itunes",ITUNES)
SLUG=re.compile(r"\d{4}-\d{2}-\d{2}")


def item_date(item):
    url=item.findtext("guid","")
    prefix=BASE+"/episodes/"
    if not url.startswith(prefix) or not url.endswith(".mp3"):
        raise ValueError(f"Unexpected episode GUID: {url}")
    slug=url[len(prefix):-4]
    if not SLUG.fullmatch(slug):
        raise ValueError("Invalid episode date")
    dt.date.fromisoformat(slug)
    return slug


def feed_items(root):
    return ET.parse(root/"feed.xml").getroot().findall("./channel/item")


def validate(root=SITE,require_duration=False):
    items=feed_items(root)
    slugs=[item_date(i) for i in items]
    if not slugs or len(slugs)>KEEP or slugs!=sorted(set(slugs),reverse=True):
        raise ValueError("Invalid episode count, order, or duplicate GUID")
    paths={p.stem for p in (root/"episodes").glob("*.mp3")}
    if paths!=set(slugs):
        raise ValueError("RSS and audio file lists differ")
    for item,slug in zip(items,slugs):
        enclosure=item.find("enclosure")
        if enclosure is None or enclosure.get("url")!=BASE+f"/episodes/{slug}.mp3" or enclosure.get("type")!="audio/mpeg":
            raise ValueError("Invalid enclosure")
        if require_duration:
            durations=item.findall(f"{{{ITUNES}}}duration")
            if len(durations)!=1 or not re.fullmatch(r"[1-9][0-9]*",durations[0].text or ""):
                raise ValueError(f"Missing or invalid duration for {slug}")
        size=int(enclosure.get("length","0"))
        if size<MIN_BYTES or (root/"episodes"/f"{slug}.mp3").stat().st_size!=size:
            raise ValueError(f"Invalid MP3 size for {slug}")
    LOG.info("Validated site snapshot: %s",", ".join(slugs))
    return slugs


def get(url,limit):
    request=Request(url,headers={"User-Agent":"GeminiPod/2.0","Cache-Control":"no-cache","Accept-Encoding":"identity"})
    with urlopen(request,timeout=40) as response:
        data=response.read(limit+1)
    if len(data)>limit:
        raise ValueError("Unexpectedly large public response")
    return data


def public_snapshot(root):
    root.mkdir(parents=True,exist_ok=True)
    (root/"episodes").mkdir(exist_ok=True)
    tree=ET.fromstring(get(BASE+f"/feed.xml?v={time.time_ns()}",1_000_000))
    channel=tree.find("channel")
    if channel is None:
        raise ValueError("Missing channel")
    items=sorted(channel.findall("item"),key=item_date,reverse=True)
    for item in items[KEEP:]:
        channel.remove(item)
    for item in items[:KEEP]:
        slug=item_date(item)
        enclosure=item.find("enclosure")
        if enclosure is None or enclosure.get("url")!=BASE+f"/episodes/{slug}.mp3":
            raise ValueError("Untrusted enclosure URL")
        size=int(enclosure.get("length","0"))
        if not MIN_BYTES<=size<=100_000_000:
            raise ValueError("Invalid advertised MP3 size")
        data=retry(f"Recover {slug}",lambda:get(enclosure.get("url"),size),attempts=2,delay=5)
        if len(data)!=size:
            raise ValueError(f"Incorrect download size: {slug}")
        (root/"episodes"/f"{slug}.mp3").write_bytes(data)
    ET.ElementTree(tree).write(root/"feed.xml",encoding="utf-8",xml_declaration=True)
    validate(root)


def hydrate():
    RECORDS.mkdir(exist_ok=True)
    candidates=[]
    for root in (RECOVERY/"site",LEGACY):
        if not (root/"feed.xml").exists():
            continue
        try:
            slugs=validate(root)
            candidates.append((slugs[0],len(slugs),root))
        except (OSError,ValueError,ET.ParseError) as exc:
            LOG.warning("Snapshot %s is invalid: %s",root,exc)
    # Artifacts usually contain the entire current site. Public recovery is
    # the durable fallback if Actions artifacts have expired.
    if not candidates or not any(c[2]==RECOVERY/"site" for c in candidates):
        try:
            public_snapshot(Path("public-recovery"))
            slugs=validate(Path("public-recovery"))
            candidates.append((slugs[0],len(slugs),Path("public-recovery")))
        except Exception as exc:
            LOG.warning("Public snapshot unavailable: %s",exc)
    if not candidates:
        raise RuntimeError("No intact prior episode snapshot; refusing to discard published episodes")
    # Prefer recovered artifact when dates and counts tie.
    _,_,source=max(candidates,key=lambda c:(c[0],c[1],c[2]==RECOVERY/"site"))
    shutil.copytree(source,SITE,dirs_exist_ok=True)
    if (RECOVERY/"records").is_dir():
        for path in (RECOVERY/"records").iterdir():
            if path.is_file() and path.suffix in (".txt",".json"):
                shutil.copy2(path,RECORDS/path.name)
    validate()
    LOG.info("Restored snapshot from %s",source)


def update_feed(slug,root=SITE,records=RECORDS):
    dt.date.fromisoformat(slug)
    audio=root/"episodes"/f"{slug}.mp3"
    tree=ET.parse(root/"feed.xml")
    channel=tree.getroot().find("channel")
    old={item_date(i):i for i in channel.findall("item")}
    old_date=old[slug].findtext("pubDate") if slug in old else None
    item=ET.Element("item")
    ET.SubElement(item,"title").text=f"Gemini Daily Briefing - {slug}"
    url=BASE+f"/episodes/{slug}.mp3"
    ET.SubElement(item,"guid",isPermaLink="false").text=url
    ET.SubElement(item,"pubDate").text=old_date or email.utils.format_datetime(dt.datetime.now(dt.timezone.utc))
    ET.SubElement(item,"enclosure",url=url,length=str(audio.stat().st_size),type="audio/mpeg")
    sources=json.loads((records/f"{slug}-sources.json").read_text())
    report=json.loads((records/f"{slug}-report.json").read_text())
    sections=", ".join(k for k,v in report.get("sections",{}).items()
        if (any(isinstance(story,dict) and story.get("words",0) for story in v)
            if isinstance(v,list) else isinstance(v,dict) and v.get("words",0)))
    links=[]
    for a in sources["sources"]:
        if a.get("used"):
            links.append(f'<li><a href="{html.escape(a["url"],quote=True)}">{html.escape(a["publisher"]+": "+a["title"])}</a></li>')
    ET.SubElement(item,"description").text=f"<p>Today's briefing covers {html.escape(sections)} and Yorkville weather.</p><p>{report['spoken_words']} spoken words. Sources:</p><ul>{''.join(links)}</ul>"
    old[slug]=item
    for existing in channel.findall("item"):
        channel.remove(existing)
    keep=sorted(old,reverse=True)[:KEEP]
    for day in keep:
        channel.append(old[day])
    for mp3 in (root/"episodes").glob("*.mp3"):
        if mp3.stem not in keep:
            mp3.unlink()
    tree.write(root/"feed.xml",encoding="utf-8",xml_declaration=True)
    validate(root)


def measure_duration(audio):
    duration=float(subprocess.check_output(["ffprobe","-v","error","-select_streams","a:0","-show_entries","format=duration","-of","default=nw=1:nk=1",str(audio)],text=True).strip())
    if not 0<duration<float("inf"):
        raise ValueError(f"Invalid audio duration: {audio}")
    return duration


def backfill_durations(root=SITE):
    # Only change episode duration tags; leave audio, GUIDs, dates and privacy settings intact.
    validate(root)
    tree=ET.parse(root/"feed.xml")
    for item in tree.getroot().findall("./channel/item"):
        slug=item_date(item)
        seconds=round(measure_duration(root/"episodes"/f"{slug}.mp3"))
        if seconds<=0:
            raise ValueError(f"Invalid rounded duration for {slug}")
        for previous in item.findall(f"{{{ITUNES}}}duration"):
            item.remove(previous)
        ET.SubElement(item,f"{{{ITUNES}}}duration").text=str(seconds)
        LOG.info("RSS duration: %s = %d seconds",slug,seconds)
    temp=root/"feed.xml.tmp"
    tree.write(temp,encoding="utf-8",xml_declaration=True)
    temp.replace(root/"feed.xml")
    validate(root,require_duration=True)


def probe(audio):
    duration=measure_duration(audio)
    if not 720<=duration<=2400:
        raise ValueError(f"Audio duration outside 12–40 minute safety range: {duration:.1f}s")
    subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(audio),"-map","0:a:0","-f","null","-"],check=True)
    return duration


def verify_public(root):
    expected=validate(root,require_duration=True)
    staged={item_date(i):i.findtext(f"{{{ITUNES}}}duration") for i in feed_items(root)}
    actual=ET.fromstring(get(BASE+f"/feed.xml?v={time.time_ns()}",1_000_000)).findall("./channel/item")
    if [item_date(i) for i in actual]!=expected:
        raise ValueError("Published feed does not match the complete retained snapshot")
    for item,slug in zip(actual,expected):
        if int(item.find("enclosure").get("length","0"))!=(root/"episodes"/f"{slug}.mp3").stat().st_size:
            raise ValueError("Public RSS size differs from the staged snapshot")
        if item.findtext(f"{{{ITUNES}}}duration")!=staged[slug]:
            raise ValueError(f"Public RSS duration differs from staged snapshot for {slug}")
        public_check(slug)
    LOG.info("All %d retained episodes verified on Pages",len(expected))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["hydrate","validate","contains","verify-public","backfill-durations"])
    p.add_argument("--date")
    p.add_argument("--root",type=Path,default=SITE)
    args=p.parse_args()
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    if args.mode=="hydrate":
        hydrate()
    elif args.mode=="validate":
        validate(args.root,require_duration=True)
    elif args.mode=="backfill-durations":
        backfill_durations(args.root)
    elif args.mode=="verify-public":
        retry("Verify complete public snapshot",lambda:verify_public(args.root),attempts=3,delay=15)
    elif args.date not in validate():
        raise SystemExit(1)


if __name__=="__main__":
    main()
