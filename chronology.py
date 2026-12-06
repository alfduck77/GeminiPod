"""Independent game-status evidence and conservative chronology checks."""
import concurrent.futures as cf
import datetime as dt
import re
from zoneinfo import ZoneInfo

CENTRAL=ZoneInfo("America/Chicago")
LEAGUES={"nfl":"football/nfl","college":"football/college-football","mlb":"baseball/mlb"}
MONTHS="January February March April May June July August September October November December".split()
PREVIEW=re.compile(r"\b(?:tonight|tomorrow|upcoming|will face|will play|set to face|set to play)\b",re.I)
GAME=re.compile(r"\b(?:game|matchup|match-up|kickoff|kick off|contest|face|play|inactive list)\b",re.I)

def central_now():
    return dt.datetime.now(CENTRAL)

def scoreboard(category, now, get=None):
    """Fetch independently of news articles. Never treat failures as no games."""
    if get is None:
        import requests
        get=requests.get
    url="https://site.api.espn.com/apis/site/v2/sports/"+LEAGUES[category]+"/scoreboard"
    day=now.astimezone(CENTRAL).date()
    dates=(day-dt.timedelta(days=3),day+dt.timedelta(days=2))
    out={"source":url,"as_of":now.isoformat(),"status":"unavailable","games":[],"requests":[]}
    # ESPN no longer reliably accepts date ranges. Request individual dates.
    def fetch_day(d):
        params={"dates":d.strftime("%Y%m%d"),"limit":300}
        if category=="college":
            params["groups"]=80
        result={"date":d.isoformat(),"status":"unavailable","games":[]}
        try:
            response=get(url,params=params,timeout=(5,12))
            response.raise_for_status()
            for event in response.json()["events"]:
                comp=event["competitions"][0]
                status=comp["status"]["type"]
                when=dt.datetime.fromisoformat(event["date"].replace("Z","+00:00")).astimezone(CENTRAL)
                teams=[{"name":t["team"]["displayName"],"short":t["team"].get("name",""),
                        "score":t.get("score")} for t in comp["competitors"]]
                result["games"].append({"id":event["id"],"start":when.isoformat(),
                    "state":status["state"],"completed":status["completed"],
                    "detail":status.get("description",""),"teams":teams})
            result["status"]="ok"
        except Exception as exc:
            result.update(error=type(exc).__name__,http_status=getattr(getattr(exc,"response",None),"status_code",None),games=[])
        return result
    days=[dates[0]+dt.timedelta(days=i) for i in range((dates[1]-dates[0]).days+1)]
    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        results=list(pool.map(fetch_day,days))
    unique={}
    for result in results:
        for game in result.pop("games"):
            unique[game["id"]]=game
    out["games"]=list(unique.values())
    out["requests"]=results
    if all(r["status"]=="ok" for r in results):
        out["status"]="ok"
    elif any(r["status"]=="ok" for r in results):
        out["status"]="partial"
    if out["status"]!="ok" and category=="mlb":
        # Official MLB service is independent of ESPN; offseason empty schedules are valid.
        alternate="https://statsapi.mlb.com/api/v1/schedule"
        try:
            response=get(alternate,params={"sportId":1,"startDate":dates[0].isoformat(),"endDate":dates[1].isoformat()},timeout=(5,10))
            response.raise_for_status()
            rows=response.json()["dates"]
            for row in rows:
                for game in row["games"]:
                    state=game["status"]["abstractGameState"]
                    status={"Preview":"pre","Live":"in","Final":"post"}.get(state,"unknown")
                    when=dt.datetime.fromisoformat(game["gameDate"].replace("Z","+00:00")).astimezone(CENTRAL)
                    teams=[]
                    for side in ("away","home"):
                        item=game["teams"][side]
                        name=item["team"]["name"]
                        teams.append({"name":name,"short":name.split()[-1],"score":item.get("score")})
                    out["games"].append({"id":str(game["gamePk"]),"start":when.isoformat(),"state":status,"completed":status=="post","detail":game["status"].get("detailedState",""),"teams":teams})
            out.update(source=alternate,status="ok",games=list({g["id"]:g for g in out["games"]}.values()))
        except Exception as exc:
            out["fallback_error"]=type(exc).__name__
            out["fallback_http_status"]=getattr(getattr(exc,"response",None),"status_code",None)
            # Preserve successful individual ESPN dates even if MLB fallback fails.
    return out

def mentions(team,text):
    return any(n and re.search(r"(?<!\w)"+re.escape(n)+r"(?!\w)",text,re.I) for n in (team["name"],team["short"]))

def relevant_games(context, text):
    return [g for g in context.get("games",[]) if all(mentions(t,text) for t in g["teams"])]

def chronology_errors(text,now,category,context=None):
    """Reject obvious regressions, not a substitute for independent claim review."""
    now=now.astimezone(CENTRAL)
    errors=[]
    # An explicitly future date cannot be described as already having occurred.
    for line in text.splitlines():
        for m in re.finditer(r"\b("+"|".join(MONTHS)+r") (\d{1,2})(?:,? (\d{4}))?\b",line):
            if not m[3]:
                continue
            try:
                date=dt.date(int(m[3]),MONTHS.index(m[1])+1,int(m[2]))
            except ValueError:
                continue
            if date>now.date() and re.search(r"\b(?:occurred|happened|was held|did not present|released|announced)\b",line,re.I) and not re.search(r"\b(?:scheduled|planned|expected|will|future)\b",line,re.I):
                errors.append("Future dated event described as completed: "+m[0])
        # Known regression: a January 13 milestone six weeks after a current December lockout.
        if category=="mlb" and now.month==12 and re.search(r"\bJanuary 13\b",line,re.I) and re.search(r"\b(?:proposal|negotiat|six weeks)\w*",line,re.I) and not re.search(r"\b(?:2022|2021|previous|prior|historical|earlier lockout)\b",line,re.I):
            errors.append("January 13 labor milestone needs explicit historical year/context")
    # Check individual turns, including present-tense previews such as "Bills visit New England".
    preview_turns=[line for line in text.splitlines() if ((PREVIEW.search(line) and GAME.search(line)) or re.search(r"\b(?:visit|visits|host|hosts|face|faces|take on|takes on)\b",line,re.I) and re.search(r"\b(?:today|Sunday|Monday|Thursday|Saturday|quarterback|Week \d+|divisional|matchup)\b",line,re.I))]
    if category in LEAGUES and context is not None and preview_turns:
        if context.get("status") not in ("ok","partial"):
            errors.append("Game preview cannot be independently verified: scoreboard unavailable")
        else:
            for line in preview_turns:
                games=relevant_games(context,line) or relevant_games(context,text)
                if games and all(g["completed"] or g["state"]!="pre" or dt.datetime.fromisoformat(g["start"])<=now for g in games):
                    errors.append("Game preview conflicts with independent scoreboard: matchup is not upcoming")
                elif not games:
                    errors.append("Game preview has no matching independently verified matchup")
    return list(dict.fromkeys(errors))
