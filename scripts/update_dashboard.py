"""Generate local SVG cards from GitHub's real API data. Standard library only."""
import datetime as dt
import html
import json
import os
from pathlib import Path
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from collections import defaultdict

USER = "abdullo-yakubov"
ROOT = Path(__file__).resolve().parents[1] / "assets"
TODAY = dt.datetime.now(dt.timezone.utc)
TOKEN = os.environ.get("GH_TOKEN", "")
BASE = "#0d192b"
ACCENT = "#a7d3ff"

def request(url, payload=None, auth=False):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-dashboard"}
    if auth:
        if not TOKEN:
            raise RuntimeError("GH_TOKEN is required for GraphQL")
        headers["Authorization"] = "Bearer " + TOKEN
    data = json.dumps(payload).encode() if payload is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=40) as response:
        return json.load(response)

def graphql(query, variables):
    r = request("https://api.github.com/graphql", {"query": query, "variables": variables}, True)
    if r.get("errors"):
        raise RuntimeError("GitHub GraphQL query failed: " + "; ".join(e["message"] for e in r["errors"]))
    return r["data"]["user"]["contributionsCollection"]

def time_range(days):
    start = (TODAY - dt.timedelta(days=days-1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return {"login": USER, "from": start.isoformat(), "to": TODAY.isoformat()}

def get_repositories():
    repos = []
    for page in range(1, 101):
        batch = request(f"https://api.github.com/users/{USER}/repos?type=owner&per_page=100&page={page}")
        repos.extend(r for r in batch if not r["private"])
        if len(batch) < 100:
            return repos
    raise RuntimeError("Repository pagination exceeded safety limit")

def text(x, y, value, size=14, color="#e8f0fb", weight=400):
    return f'<text x="{x}" y="{y}" font-family="Arial, sans-serif" font-size="{size}" fill="{color}" font-weight="{weight}">{html.escape(str(value))}</text>'

def rect(x, y, w, h, color, radius=8, stroke=None):
    border = f' stroke="{stroke}"' if stroke else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{color}"{border}/>'

def svg(h, title, content, note):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="{h}" viewBox="0 0 900 {h}" role="img">'
            f'<title>{html.escape(title)}</title>' + rect(1,1,898,h-2,BASE,16,"#304967")
            + text(25,34,title,20,ACCENT,700) + content
            + text(25,h-17,note,12,"#b7cce4") + '</svg>\n')

def overview(c, repos):
    metrics = [(len(repos),"Public repositories"),(sum(r["stargazers_count"] for r in repos),"Repository stars"),
               (c["totalCommitContributions"],"Commit contributions"),(c["totalPullRequestContributions"],"Pull requests opened"),
               (c["totalPullRequestReviewContributions"],"PR review contributions"),(c["totalIssueContributions"],"Issues opened")]
    parts = []
    for i,(n,label) in enumerate(metrics):
        x,y = 24+(i%3)*289,52+(i//3)*90
        parts += [rect(x,y,275,79,"#14253c",10,"#304967"),text(x+16,y+36,f"{n:,}",29,"#fff",700),text(x+16,y+60,label,13,"#b7cce4")]
    return svg(258,"GITHUB ENGINEERING OVERVIEW","".join(parts),"Public repositories (current) • Contribution counts: rolling 365 days • GitHub API")

def calendar(c):
    cal=c["contributionCalendar"]
    weeks=cal["weeks"]
    if not weeks or len(weeks)>54:
        raise ValueError("Unexpected calendar size")
    max_count=max((d["contributionCount"] for w in weeks for d in w["contributionDays"]),default=0)
    colors=["#22344d","#244f83","#306db0","#468fdd","#83c4ff"]
    parts=[text(25,61,f'{cal["totalContributions"]:,} contributions in the last 365 days',14)]
    for j,week in enumerate(weeks):
        for d in week["contributionDays"]:
            day=dt.date.fromisoformat(d["date"])
            value=d["contributionCount"]
            level=0 if value==0 else min(4,1+int(4*(value-1)/max(1,max_count)))
            x,y=65+j*15,78+((day.weekday()+1)%7)*15
            parts.append(f'<g><title>{day}: {value} contributions</title>{rect(x,y,12,12,colors[level],2)}</g>')
    for row,label in [(1,"Mon"),(3,"Wed"),(5,"Fri")]:
        parts.append(text(22,88+row*15,label,10,"#b7cce4"))
    for i,col in enumerate(colors):
        parts.append(rect(762+i*14,198,11,11,col,2))
    parts.append(text(730,207,"Less",10,"#b7cce4"))
    parts.append(text(835,207,"More",10,"#b7cce4"))
    return svg(245,"CONTRIBUTION CALENDAR","".join(parts),"GitHub contribution calendar • Includes contribution types beyond commits")

def commit_graph(c):
    daily=defaultdict(int)
    for item in c["commitContributionsByRepository"]:
        conn=item["contributions"]
        if conn["pageInfo"]["hasNextPage"]:
            raise ValueError("Commit contribution result truncated")
        for node in conn["nodes"]:
            daily[node["occurredAt"][:10]]+=node["commitCount"]
    if sum(daily.values()) != c["totalCommitContributions"]:
        raise ValueError("Commit totals do not reconcile; refusing to publish an incomplete chart")
    dates=[(TODAY.date()-dt.timedelta(days=89-i)).isoformat() for i in range(90)]
    counts=[daily[d] for d in dates]
    mx=max(1,max(counts))
    x0,y0,w,h=45,208,810,125
    parts=[text(25,60,f"{sum(counts):,} commit contributions • {sum(v>0 for v in counts)} active days",14)]
    for i in range(4):
        y=y0-i*h/3
        parts.append(f'<path d="M{x0} {y}H{x0+w}" stroke="#304967" stroke-dasharray="4 4"/>')
    for i,(day,n) in enumerate(zip(dates,counts)):
        x=x0+i*w/90
        bh=h*n/mx
        parts.append(f'<g><title>{day}: {n} commit contributions</title>{rect(round(x,2),round(y0-bh,2),7,round(bh,2),"#60a5fa",2)}</g>')
    parts.extend([text(x0,229,dates[0],11,"#b7cce4"),text(782,229,dates[-1],11,"#b7cce4")])
    return svg(265,"DAILY COMMIT CONTRIBUTIONS · 90 DAYS","".join(parts),"GitHub-qualified commit contributions; not all Git pushes • No simulated activity")

def popular(repos):
    eligible=[r for r in repos if not r["fork"] and not r["archived"] and r["name"].lower()!=USER.lower()]
    ranked=sorted(eligible,key=lambda r:(-r["stargazers_count"],-r["forks_count"],r["name"].lower()))[:5]
    parts=[]
    for i,r in enumerate(ranked):
        y=52+i*48
        parts.extend([rect(24,y,852,40,"#14253c",8),text(38,y+25,r["name"][:53],15,"#fff",700),
                      text(550,y+25,r["language"] or "—",13,"#b7cce4"),
                      text(700,y+25,f'Stars {r["stargazers_count"]}',13,ACCENT),
                      text(790,y+25,f'Forks {r["forks_count"]}',13,ACCENT)])
    return svg(325,"PUBLIC REPOSITORIES · BY STARS","".join(parts),"Owned, non-fork, non-archived repositories • Ties: forks, then name")

def main():
    annual=graphql("""query($login:String!,$from:DateTime!,$to:DateTime!){
      user(login:$login){contributionsCollection(from:$from,to:$to){
      totalCommitContributions totalPullRequestContributions totalPullRequestReviewContributions totalIssueContributions
      contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}
      }}}""",time_range(365))
    recent=graphql("""query($login:String!,$from:DateTime!,$to:DateTime!){
      user(login:$login){contributionsCollection(from:$from,to:$to){
      totalCommitContributions commitContributionsByRepository(maxRepositories:100){
      contributions(first:100){pageInfo{hasNextPage} nodes{occurredAt commitCount}}
      }}}}""",time_range(90))
    repos=get_repositories()
    # Build and validate all cards before overwriting any previous output.
    cards={"activity.svg":overview(annual,repos),"contributions.svg":calendar(annual),
           "commits.svg":commit_graph(recent),"popular.svg":popular(repos)}
    for content in cards.values():
        ET.fromstring(content)
    ROOT.mkdir(exist_ok=True)
    for name,content in cards.items():
        (ROOT/name).write_text(content,encoding="utf-8")
    print("Generated four SVGs from GitHub API data.")

if __name__=="__main__":
    main()
