"""Fetch open jobs from public ATS job-board APIs and normalise them to one schema.

Supported: Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee. All of them publish these
endpoints so companies can show their jobs on their own websites; no login, no scraping of HTML pages.
"""
from __future__ import annotations

import asyncio
import html
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from bs4 import BeautifulSoup

ATS = ("greenhouse", "lever", "ashby", "workable", "smartrecruiters", "recruitee")
UA = "Mozilla/5.0 (compatible; company-jobs-scraper/1.0; +https://apify.com/abhi_b_m/company-jobs-scraper)"


def iso(value: Any) -> str | None:
    """Best-effort ISO 8601 (UTC) from the many date formats the platforms use."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, tz=timezone.utc).isoformat()
    s = str(value).strip().replace(" UTC", "+00:00")
    for fmt in (None, "%Y-%m-%d %H:%M:%S%z", "%Y-%m-%d"):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00")) if fmt is None else datetime.strptime(s, fmt)
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return d.astimezone(timezone.utc).isoformat()
        except ValueError:
            continue
    return s


BLOCKS = ["p", "div", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "ul", "ol", "table", "blockquote"]


def to_text(markup: str | None) -> str:
    if not markup:
        return ""
    soup = BeautifulSoup(html.unescape(markup), "html.parser")
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for li in soup.find_all("li"):
        li.insert_before("• ")
        li.append("\n")
    for tag in soup.find_all(BLOCKS):
        tag.insert_before("\n")
        tag.append("\n")
    text = soup.get_text("")
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = "\n".join(line.strip() for line in text.splitlines())
    return re.sub(r"\n{3,}", "\n\n", text).strip()


async def board_name(http, url: str, fallback: str) -> str:
    """Company display name from the public board page title (Lever and Ashby APIs don't return it)."""
    try:
        r = await http.get(url, headers={"Accept": "text/html"}, timeout=15)
        m = re.search(r"<title[^>]*>(.*?)</title>", r.text, re.S | re.I) if r.status_code == 200 else None
    except httpx.HTTPError:
        m = None
    if not m:
        return fallback
    t = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
    t = re.sub(r"^(jobs|careers|open positions|current openings)\s+(at|@)\s+", "", t, flags=re.I)
    t = re.sub(r"\s*[-|–:]?\s*(jobs|careers|job board|open positions|careers page)\s*$", "", t, flags=re.I).strip(" -|–")
    return t if 0 < len(t) <= 80 and "lever" not in t.lower() and "ashby" not in t.lower() else fallback


def guess_remote(*texts: Any) -> bool | None:
    joined = " ".join(str(t) for t in texts if t).lower()
    if not joined:
        return None
    return True if re.search(r"\bremote\b|\banywhere\b|work from home|\bwfh\b", joined) else None


def job(**kw: Any) -> dict:
    base = dict(company=None, ats=None, boardUrl=None, jobId=None, title=None, department=None, team=None,
                location=None, locations=[], country=None, remote=None, workplaceType=None, employmentType=None,
                postedAt=None, updatedAt=None, url=None, applyUrl=None, salaryMin=None, salaryMax=None,
                salaryCurrency=None, salaryPeriod=None, salaryText=None, descriptionText=None, descriptionHtml=None)
    base.update(kw)
    return base


async def get_json(http: httpx.AsyncClient, url: str, **kw: Any) -> tuple[int, Any]:
    for attempt in range(3):
        try:
            r = await http.get(url, **kw)
        except httpx.HTTPError:
            if attempt == 2:
                return 0, None
            await asyncio.sleep(1.5 * (attempt + 1))
            continue
        if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            await asyncio.sleep(2 * (attempt + 1))
            continue
        try:
            return r.status_code, r.json() if r.status_code == 200 else None
        except ValueError:
            return r.status_code, None
    return 0, None


# ------------------------------------------------------------------ per platform
async def greenhouse(http, slug, want_desc):
    st, board = await get_json(http, f"https://boards-api.greenhouse.io/v1/boards/{slug}")
    if st != 200 or not isinstance(board, dict):
        return None
    st, data = await get_json(http, f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
                              params={"content": "true" if want_desc else "false", "pay_transparency": "true"})
    if st != 200 or not isinstance(data, dict):
        return None
    name = board.get("name") or slug
    out = []
    for j in data.get("jobs") or []:
        loc = (j.get("location") or {}).get("name")
        offices = [o.get("name") for o in j.get("offices") or [] if o.get("name")]
        pay = (j.get("pay_input_ranges") or [None])[0] or {}
        content = html.unescape(j.get("content") or "") if want_desc else None
        out.append(job(company=j.get("company_name") or name, ats="greenhouse",
                       boardUrl=f"https://job-boards.greenhouse.io/{slug}", jobId=str(j.get("id")),
                       title=j.get("title"), department=", ".join(d.get("name") for d in j.get("departments") or [] if d.get("name")) or None,
                       location=loc, locations=offices or ([loc] if loc else []), remote=guess_remote(loc, j.get("title")),
                       postedAt=iso(j.get("first_published")), updatedAt=iso(j.get("updated_at")),
                       url=j.get("absolute_url"), applyUrl=j.get("absolute_url"),
                       salaryMin=(pay.get("min_cents") or 0) / 100 or None if pay else None,
                       salaryMax=(pay.get("max_cents") or 0) / 100 or None if pay else None,
                       salaryCurrency=pay.get("currency_type") if pay else None,
                       salaryText=pay.get("title") if pay else None,
                       descriptionHtml=content, descriptionText=to_text(content) if want_desc else None))
    return name, out


async def lever(http, slug, want_desc):
    for host in ("api.lever.co", "api.eu.lever.co"):
        st, data = await get_json(http, f"https://{host}/v0/postings/{slug}", params={"mode": "json"})
        if st == 200 and isinstance(data, list):
            break
    else:
        return None
    out = []
    name = await board_name(http, f"https://jobs.lever.co/{slug}", slug)
    wp = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On-site"}
    for j in data:
        cat = j.get("categories") or {}
        sal = j.get("salaryRange") or {}
        parts = [j.get("description") or ""] + [f"<h3>{l.get('text')}</h3><ul>{l.get('content')}</ul>" for l in j.get("lists") or []] + [j.get("additional") or ""]
        body = "".join(parts) if want_desc else None
        w = (j.get("workplaceType") or "").lower()
        out.append(job(company=name, ats="lever", boardUrl=f"https://jobs.lever.co/{slug}", jobId=j.get("id"),
                       title=j.get("text"), department=cat.get("department"), team=cat.get("team"),
                       location=cat.get("location"), locations=cat.get("allLocations") or ([cat.get("location")] if cat.get("location") else []),
                       country=j.get("country"), workplaceType=wp.get(w), remote=True if w == "remote" else (False if w in ("onsite", "hybrid") else guess_remote(cat.get("location"))),
                       employmentType=cat.get("commitment"), postedAt=iso(j.get("createdAt")),
                       url=j.get("hostedUrl"), applyUrl=j.get("applyUrl"),
                       salaryMin=sal.get("min"), salaryMax=sal.get("max"), salaryCurrency=sal.get("currency"),
                       salaryPeriod=sal.get("interval"), descriptionHtml=body,
                       descriptionText=(j.get("descriptionPlain") or to_text(body)) if want_desc else None))
    return name, out


async def ashby(http, slug, want_desc):
    st, data = await get_json(http, f"https://api.ashbyhq.com/posting-api/job-board/{slug}", params={"includeCompensation": "true"})
    if st != 200 or not isinstance(data, dict) or "jobs" not in data:
        return None
    out = []
    name = await board_name(http, f"https://jobs.ashbyhq.com/{slug}", slug)
    wp = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On-site"}
    for j in data["jobs"]:
        if j.get("isListed") is False:
            continue
        comp = j.get("compensation") or {}
        salary = next((c for c in comp.get("summaryComponents") or [] if c.get("compensationType") == "Salary"), {}) or {}
        addr = ((j.get("address") or {}).get("postalAddress") or {})
        locs = [j.get("location")] + [s.get("location") for s in j.get("secondaryLocations") or []]
        w = (j.get("workplaceType") or "").lower()
        out.append(job(company=name, ats="ashby", boardUrl=f"https://jobs.ashbyhq.com/{slug}", jobId=j.get("id"),
                       title=j.get("title"), department=j.get("department"), team=j.get("team"),
                       location=j.get("location"), locations=[l for l in locs if l], country=addr.get("addressCountry"),
                       remote=bool(j.get("isRemote")) if j.get("isRemote") is not None else None, workplaceType=wp.get(w),
                       employmentType=j.get("employmentType"), postedAt=iso(j.get("publishedAt")),
                       url=j.get("jobUrl"), applyUrl=j.get("applyUrl"),
                       salaryMin=salary.get("minValue"), salaryMax=salary.get("maxValue"), salaryCurrency=salary.get("currencyCode"),
                       salaryPeriod=salary.get("interval"), salaryText=comp.get("compensationTierSummary"),
                       descriptionHtml=j.get("descriptionHtml") if want_desc else None,
                       descriptionText=(j.get("descriptionPlain") or to_text(j.get("descriptionHtml"))) if want_desc else None))
    return name, out


async def workable(http, slug, want_desc):
    st, data = await get_json(http, f"https://apply.workable.com/api/v1/widget/accounts/{slug}",
                              params={"details": "true" if want_desc else "false"})
    if st != 200 or not isinstance(data, dict) or "jobs" not in data:
        return None
    name = data.get("name") or slug
    out = []
    for j in data["jobs"]:
        locs = [", ".join(x for x in (l.get("city"), l.get("region"), l.get("country")) if x) for l in j.get("locations") or [] if not l.get("hidden")]
        loc = ", ".join(x for x in (j.get("city"), j.get("state"), j.get("country")) if x) or (locs[0] if locs else None)
        out.append(job(company=name, ats="workable", boardUrl=f"https://apply.workable.com/{slug}", jobId=j.get("shortcode"),
                       title=j.get("title"), department=j.get("department") or None, location=loc, locations=locs or ([loc] if loc else []),
                       country=j.get("country"), remote=bool(j.get("telecommuting")), workplaceType="Remote" if j.get("telecommuting") else None,
                       employmentType=j.get("employment_type") or None, postedAt=iso(j.get("published_on")), updatedAt=iso(j.get("created_at")),
                       url=j.get("url"), applyUrl=j.get("application_url"),
                       descriptionHtml=j.get("description") if want_desc else None,
                       descriptionText=to_text(j.get("description")) if want_desc else None))
    return name, out


async def smartrecruiters(http, slug, want_desc, limit=None, full=True):
    """Pages through all postings when filters are used; otherwise stops once enough jobs are collected."""
    out, name, offset, total = [], slug, 0, 0
    while True:
        st, data = await get_json(http, f"https://api.smartrecruiters.com/v1/companies/{slug}/postings",
                                  params={"limit": 100, "offset": offset})
        if st != 200 or not isinstance(data, dict):
            return None if offset == 0 else (name, out)
        items = data.get("content") or []
        total = data.get("totalFound") or total
        if offset == 0 and not total:
            return None
        for j in items:
            name = (j.get("company") or {}).get("name") or name
            loc = j.get("location") or {}
            wp = "Remote" if loc.get("remote") else ("Hybrid" if loc.get("hybrid") else ("On-site" if "remote" in loc else None))
            out.append(job(company=name, ats="smartrecruiters", boardUrl=f"https://jobs.smartrecruiters.com/{slug}",
                           jobId=str(j.get("id")), title=j.get("name"), department=(j.get("department") or {}).get("label"),
                           location=loc.get("fullLocation") or ", ".join(x for x in (loc.get("city"), loc.get("region"), loc.get("country")) if x),
                           country=(loc.get("country") or "").upper() or None, remote=bool(loc.get("remote")), workplaceType=wp,
                           employmentType=(j.get("typeOfEmployment") or {}).get("label"), postedAt=iso(j.get("releasedDate")),
                           url=f"https://jobs.smartrecruiters.com/{slug}/{j.get('id')}", applyUrl=None, _ref=j.get("ref")))
            out[-1]["locations"] = [out[-1]["location"]] if out[-1]["location"] else []
        offset += len(items)
        if not items or offset >= total or (not full and limit and len(out) >= limit) or offset >= 10000:
            break
    out.sort(key=lambda j: j.get("postedAt") or "", reverse=True)
    return name, out, total


async def smartrecruiters_details(http, j):
    ref = j.pop("_ref", None)
    if not ref:
        return j
    st, d = await get_json(http, ref)
    if st == 200 and isinstance(d, dict):
        secs = (d.get("jobAd") or {}).get("sections") or {}
        body = "".join(f"<h3>{s.get('title') or ''}</h3>{s.get('text') or ''}" for s in secs.values() if isinstance(s, dict) and s.get("text"))
        j["descriptionHtml"] = body
        j["descriptionText"] = to_text(body)
        j["url"] = d.get("postingUrl") or j["url"]
        j["applyUrl"] = d.get("applyUrl")
    return j


async def recruitee(http, slug, want_desc):
    st, data = await get_json(http, f"https://{slug}.recruitee.com/api/offers/")
    if st != 200 or not isinstance(data, dict) or "offers" not in data:
        return None
    out, name = [], slug
    for j in data["offers"]:
        name = j.get("company_name") or name
        sal = j.get("salary") or {}
        wp = "Remote" if j.get("remote") else ("Hybrid" if j.get("hybrid") else ("On-site" if j.get("on_site") else None))
        body = ((j.get("description") or "") + (j.get("requirements") or "")) if want_desc else None
        locs = [", ".join(x for x in (l.get("city"), l.get("state"), l.get("country")) if x) for l in j.get("locations") or []]
        out.append(job(company=name, ats="recruitee", boardUrl=f"https://{slug}.recruitee.com", jobId=str(j.get("id")),
                       title=j.get("title"), department=j.get("department"), location=j.get("location"),
                       locations=locs or ([j.get("location")] if j.get("location") else []), country=j.get("country"),
                       remote=bool(j.get("remote")), workplaceType=wp, employmentType=j.get("employment_type_code"),
                       postedAt=iso(j.get("published_at")), updatedAt=iso(j.get("updated_at")),
                       url=j.get("careers_url"), applyUrl=j.get("careers_apply_url"),
                       salaryMin=float(sal["min"]) if sal.get("min") else None, salaryMax=float(sal["max"]) if sal.get("max") else None,
                       salaryCurrency=sal.get("currency"), salaryPeriod=sal.get("period"),
                       descriptionHtml=body, descriptionText=to_text(body) if want_desc else None))
    return name, out


FETCHERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "workable": workable,
            "smartrecruiters": smartrecruiters, "recruitee": recruitee}
