"""Company Career Pages Jobs Scraper: open jobs from Workday, Greenhouse, Lever, Ashby, Workable, SmartRecruiters
and Recruitee boards, in one clean format. Input company websites, career-page URLs or names."""
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta, timezone

import httpx
from apify import Actor

from .ats import ATS, FETCHERS, UA, smartrecruiters, smartrecruiters_details, workday, workday_details
from .detect import discover, parse

EVENT = "job"


def norm_list(v) -> list[str]:
    if not v:
        return []
    if isinstance(v, str):
        v = re.split(r"[\n,]", v)
    return [str(x).strip() for x in v if str(x).strip()]


def matches(j: dict, f: dict) -> bool:
    title = (j.get("title") or "").lower()
    hay = title + " " + (j.get("department") or "").lower() + " " + (j.get("team") or "").lower()
    if f["searchDescription"]:
        hay += " " + (j.get("descriptionText") or "").lower()
    if f["keywords"] and not any(k in hay for k in f["keywords"]):
        return False
    if f["exclude"] and any(k in title for k in f["exclude"]):
        return False
    if f["departments"] and not any(d in ((j.get("department") or "") + " " + (j.get("team") or "")).lower() for d in f["departments"]):
        return False
    locs = " | ".join([j.get("location") or ""] + list(j.get("locations") or []) + [j.get("country") or ""]).lower()
    remote = j.get("remote") is True or "remote" in locs
    if f["remoteOnly"] and not remote:
        return False
    if f["locations"] and not any(l in locs for l in f["locations"]) and not (f["includeRemote"] and remote):
        return False
    if f["since"] and j.get("postedAt"):
        try:
            if datetime.fromisoformat(j["postedAt"]) < f["since"]:
                return False
        except ValueError:
            pass
    return True


def wd_filters(j: dict, f: dict) -> dict:
    """Workday boards without job families have no department, so the department filter can't apply to them."""
    return dict(f, departments=[]) if not j.get("department") else f


def wd_pre(j: dict, f: dict) -> bool:
    """Cheap first pass on a Workday job before its detail page is fetched: title keywords, department and age.
    Location, remote and description checks wait for the detail page (the list shows only '3 Locations')."""
    if f["days"] and j.get("_age") is not None and j["_age"] > f["days"]:
        return False
    g = dict(wd_filters(j, f), searchDescription=False, since=None, locations=[], remoteOnly=False)
    if f["searchDescription"]:
        g["keywords"] = []  # the keyword may be in the description, which comes with the detail page
    return matches(j, g)


async def wd_finish(http, jobs: list, f: dict, cap: int, want_desc: bool) -> list:
    """Fetch detail pages in small batches and stop once enough jobs pass every filter."""
    sem = asyncio.Semaphore(6)

    async def one(j):
        async with sem:
            return await workday_details(http, j, want_desc)
    out = []
    for i in range(0, len(jobs), 30):
        chunk = list(await asyncio.gather(*(one(j) for j in jobs[i:i + 30])))
        out += [j for j in chunk if matches(j, wd_filters(j, f))]
        if cap and len(out) >= cap:
            break
    return out[:cap] if cap else out


async def main() -> None:
    async with Actor:
        inp = await Actor.get_input() or {}
        entries = norm_list(inp.get("companies"))
        if not entries:
            await Actor.fail(status_message="Add at least one company: a website (stripe.com), a careers URL or a name.")
            return
        days = inp.get("postedWithinDays")
        f = {
            "keywords": [k.lower() for k in norm_list(inp.get("keywords"))],
            "exclude": [k.lower() for k in norm_list(inp.get("excludeKeywords"))],
            "departments": [k.lower() for k in norm_list(inp.get("departments"))],
            "locations": [k.lower() for k in norm_list(inp.get("locations"))],
            "remoteOnly": bool(inp.get("remoteOnly")),
            "includeRemote": bool(inp.get("includeRemoteInLocationFilter", True)),
            "searchDescription": bool(inp.get("searchInDescription")),
            "since": datetime.now(timezone.utc) - timedelta(days=int(days)) if days else None,
            "days": int(days) if days else None,
        }
        fmt = inp.get("descriptionFormat") or "text"
        want_desc = fmt != "none" or f["searchDescription"]
        per_company = int(inp.get("maxJobsPerCompany") or 0)
        only_new = bool(inp.get("onlyNewJobs"))
        state = await Actor.open_key_value_store(name=inp.get("stateStoreName") or "company-jobs-scraper-state") if only_new else None
        summary, total, stop = [], 0, False
        limits = httpx.Limits(max_connections=10)
        async with httpx.AsyncClient(follow_redirects=True, timeout=40, limits=limits,
                                     headers={"User-Agent": UA, "Accept": "application/json"}) as http:
            for n, entry in enumerate(entries, 1):
                if stop:
                    break
                item = parse(entry)
                boards = item["boards"] or await discover(http, item, Actor.log)
                if not boards:
                    Actor.log.warning(f"[{n}/{len(entries)}] {entry}: no Workday, Greenhouse, Lever, Ashby, Workable, SmartRecruiters "
                                      f"or Recruitee board found. For Workday, paste the careers URL (…myworkdayjobs.com/…).")
                    summary.append({"input": entry, "found": False})
                    continue
                for ats, slug in boards:
                    if stop:
                        break
                    fetch = FETCHERS[ats]
                    filtered = any(f[k] for k in ("keywords", "exclude", "departments", "locations", "remoteOnly", "since"))
                    if ats == "smartrecruiters":
                        res = await smartrecruiters(http, slug, want_desc, per_company, filtered or only_new)
                    elif ats == "workday":
                        res = await workday(http, slug, want_desc, per_company, filtered or only_new, f["departments"])
                    else:
                        res = await fetch(http, slug, want_desc)
                    if not res:
                        Actor.log.warning(f"[{n}/{len(entries)}] {entry}: {ats} board '{slug}' did not answer")
                        summary.append({"input": entry, "ats": ats, "board": slug, "found": False})
                        continue
                    name, jobs, *extra = res
                    open_jobs = extra[0] if extra else len(jobs)
                    seen_key = re.sub(r"[^A-Za-z0-9!_.'()-]", "-", f"seen-{ats}-{slug}")[:250]
                    seen = set(await state.get_value(seen_key) or []) if only_new else set()
                    if ats == "workday":
                        jobs = [j for j in jobs if wd_pre(j, f) and j["jobId"] not in seen]
                        jobs = await wd_finish(http, jobs, f, per_company, want_desc)
                        jobs.sort(key=lambda j: j.get("postedAt") or "", reverse=True)
                    else:
                        jobs = [j for j in jobs if matches(j, f)] if ats != "smartrecruiters" or not f["searchDescription"] else jobs
                        jobs.sort(key=lambda j: j.get("postedAt") or "", reverse=True)
                        jobs = [j for j in jobs if j["jobId"] not in seen]
                        if per_company:
                            jobs = jobs[:per_company]
                    if ats == "smartrecruiters" and want_desc:
                        sem = asyncio.Semaphore(6)

                        async def one(j):
                            async with sem:
                                return await smartrecruiters_details(http, j)
                        jobs = list(await asyncio.gather(*(one(j) for j in jobs)))
                        if f["searchDescription"]:
                            jobs = [j for j in jobs if matches(j, f)]
                    now = datetime.now(timezone.utc).isoformat()
                    for j in jobs:
                        for k in ("_ref", "_path", "_age", "_multi"):
                            j.pop(k, None)
                        j["companyInput"] = entry
                        j["scrapedAt"] = now
                        if fmt in ("none", "text"):
                            j.pop("descriptionHtml", None)
                        if fmt in ("none", "html"):
                            j.pop("descriptionText", None)
                    pushed, delivered = 0, []
                    for i in range(0, len(jobs), 50):
                        batch = jobs[i:i + 50]
                        res = await Actor.push_data(batch, charged_event_name=EVENT)
                        pushed += len(batch)
                        delivered += [j["jobId"] for j in batch]
                        if getattr(res, "event_charge_limit_reached", False):
                            Actor.log.warning("Your maximum cost per run was reached, so the run stops here.")
                            stop = True
                            break
                    if only_new:
                        await state.set_value(seen_key, sorted(seen | set(delivered)))
                    total += pushed
                    Actor.log.info(f"[{n}/{len(entries)}] {entry}: {name} on {ats} ({slug}): {open_jobs} open, {pushed} saved")
                    summary.append({"input": entry, "found": True, "company": name, "ats": ats, "board": slug,
                                    "openJobs": open_jobs, "saved": pushed})
        store = await Actor.open_key_value_store()
        await store.set_value("OUTPUT", {"jobsSaved": total, "companies": summary})
        found = sum(1 for s in summary if s.get("found"))
        await Actor.set_status_message(f"Saved {total} jobs from {found} of {len(entries)} companies.", is_terminal=True)
