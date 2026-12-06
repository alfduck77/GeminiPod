"""One-time editorial listening copy: reuse Dec 6 artifact, no Gemini calls.
Original files stay intact. This is not a production validation or publication.
"""
from pathlib import Path
import hashlib
import json
from experimental_audio import prepare, render

ROOT=Path("records")
DATE="2026-12-06"

def replace_between(text,start,end,replacement):
    if text.count(start)!=1 or text.count(end)!=1:
        raise ValueError("Expected unique editorial anchors")
    i=text.index(start)
    j=text.index(end,i)
    return text[:i]+replacement.strip()+"\n\n"+text[j:]

def reviewed(text):
    text=text.replace("Welcome to the Gemini Daily Briefing for Sunday, December 6, 2026.", "Welcome to this experimental listening edition of the Gemini Daily Briefing, prepared on Sunday, December 6, 2026.")
    text=text.replace("Today, expect overcast", "Today, expect overcast").replace("Tomorrow, expect overcast,", "Tomorrow, expect overcast skies,")
    text=text.replace("Starting Sunday evening in the United States, U.S. stock trading is expanding to a new schedule known as 23/5.", "Starting at 9 p.m. Eastern Time Sunday, December 6, five United States exchanges, including Nasdaq and NYSE Arca, plan to expand trading to 23 hours a day, five days a week.")
    text=text.replace("Major U.S. stock exchanges like the Nasdaq and New York Stock Exchange are driving this push", "Participating exchanges, including Nasdaq and NYSE Arca, are driving this push")
    text=replace_between(text,"HOST2: That matchup comes with quarterback intrigue,","HOST2: Turning to Major League Baseball,", """HOST2: Turning to Kansas City, Thursday night's game is already in the books. The Chiefs beat the Los Angeles Rams on December 3, by a final score of 17 to 10.

HOST1: That result improved Kansas City's record to 9 wins and 3 losses. Their next scheduled game is on December 13 against the Cincinnati Bengals. So the Chiefs are not playing again on this Sunday.

HOST2: That extra time between games is an opportunity to prepare for Cincinnati. Rather than speculate about injuries or playoff odds before the next game, we'll follow the team's updates as the week progresses.""")
    text=replace_between(text,"HOST1: Major League Baseball history features several notable December 6 birthdays,","HOST2: Finally, let's turn our attention to college football.", """HOST1: The major baseball story remains the labor dispute. The owners locked out players early on December 2 after the collective bargaining agreement expired. The league wants a salary cap, while the players' union opposes that approach. The disagreement puts the timing of next season in question.

HOST2: For Kansas City, the immediate consequence is uncertainty over normal offseason roster building. The major league portion of the winter meetings and the Rule 5 draft were called off. That makes it especially important to distinguish actual roster announcements from speculation about what the Royals might do once normal transactions resume.

HOST1: There is also real baseball news today away from the labor negotiations. The Baseball Hall of Fame's Contemporary Baseball Era Committee will consider eight former managers, executives and umpires for election to the class of 2027. The results are due this evening at 8 p.m. Eastern Time.

HOST2: Candidates need at least 12 of the 16 votes to qualify. This election is separate from the annual writers' ballot for former players, and it provides a route to recognition for people who shaped baseball off the field as well as on it.""")
    return text

def main():
    src=ROOT/f"{DATE}.txt"
    original=src.read_text(encoding="utf-8")
    report=json.loads((ROOT/f"{DATE}-report.json").read_text())
    if hashlib.sha256(original.encode()).hexdigest()!=report["script_sha256"]:
        raise ValueError("Archived script hash mismatch")
    dest=ROOT/f"{DATE}-reviewed.txt"
    dest.write_text(reviewed(original),encoding="utf-8")
    (ROOT/"editorial-review.json").write_text(json.dumps({
        "original_script_sha256":report["script_sha256"],
        "reviewed_script_sha256":hashlib.sha256(dest.read_bytes()).hexdigest(),
        "scope":"Experimental audio listening copy; original draft not independently verified claim by claim; do not publish.",
        "changes":["Remove NFL wagering segment","Replace MLB birthdays with lockout and current Hall of Fame ballot","Add confirmed Chiefs result and next game","Clarify participating exchanges and start time","Identify experimental edition"],
        "references":["https://www.nfl.com/schedules/2026/by-team/kansas-city-chiefs","https://www.chiefs.com/game-day/2026/reg-week13/chiefs-at-rams/","https://apnews.com/article/220b246da55c482cba2f517a3cf3e371","https://baseballhall.org/news/2027-contemporary-baseball-era-committee-ballot-to-be-considered-this-sunday","https://www.nasdaq.com/23-5-trading","https://www.investing.com/news/stock-market-news/factboxwall-street-gears-up-for-235-trading-what-investors-need-to-know-5066220","https://apnews.com/article/86b4e21dcd4ce4789098598a59b01f34","https://fbschedules.com/college-football-conference-championship-games/"]
    },indent=2)+"\n",encoding="utf-8")
    render(prepare(dest),dest.stem)

if __name__=="__main__":
    main()
