# Company Career Pages Jobs Scraper

**Who it's for:** people who need the open jobs at companies *they choose*: niche job boards and newsletters, sales teams that use hiring as a buying signal, recruiters tracking competitors, and AI agents that need clean job data.

**What you get:** every open job at each company, in one format, read live from the company's own careers platform: **Workday, Greenhouse, Lever, Ashby, Workable, SmartRecruiters and Recruitee**. One row per job, like this:

```json
{
  "company": "OpenAI",
  "ats": "ashby",
  "title": "Technical Program Manager, Compute Infrastructure",
  "department": "Technical Program Management",
  "location": "San Francisco",
  "remote": true,
  "workplaceType": "Hybrid",
  "employmentType": "FullTime",
  "postedAt": "2026-11-05T02:20:02.702000+00:00",
  "salaryMin": 207000,
  "salaryMax": 285000,
  "salaryCurrency": "USD",
  "salaryText": "$207K – $285K • Offers Equity",
  "url": "https://jobs.ashbyhq.com/openai/...",
  "descriptionText": "About the team ..."
}
```

**What it costs:** **$6 per 1,000 jobs saved** ($5 on the Scale plan, $4 on Business). You pay only for jobs that pass your filters. Companies that can't be found, or that refuse the request, cost nothing. Set a maximum cost per run and the Actor stops there.

## Run it in three steps

1. **List your companies**, in whatever form you have:
   - a company website: `stripe.com` (the Actor finds which careers platform it uses)
   - a careers page URL: `nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite`, `jobs.lever.co/palantir`, `jobs.ashbyhq.com/openai`, `boards.greenhouse.io/airbnb`, `apply.workable.com/huggingface`, `careers.smartrecruiters.com/BoschGroup`, `channable.recruitee.com`
   - a board name with its platform: `greenhouse:stripe`
   - or just a name: `openai`
2. **Add filters if you want them** (keywords, locations, remote only, departments, posted in the last N days, max jobs per company).
3. **Press Start.** Download the results as JSON, CSV or Excel, or send them on through the Apify API, integrations, Zapier or Make.

## Limits, and what it does not do

- It reads the companies **you list**. It is not a search across all companies, and it does not read LinkedIn, Indeed or other job sites.
- **Workday needs the careers URL** (the `…myworkdayjobs.com/…` address). Workday sites can't be guessed from a company name.
- **Workday is slower.** Workday limits automated requests, so its sites are read one request at a time: about 1–3 minutes for a big company. Some companies put extra bot protection in front of their Workday site; if a site refuses, the log says so, the company is skipped and you pay nothing for it. No proxies are used to get around it.
- **Salary is there only when the company publishes it** (Ashby, Lever, Recruitee and Greenhouse pay-transparency ranges).
- **iCIMS and Taleo** career sites aren't supported yet. Tell me in the Issues tab if you need one.
- Data comes from the public job-board APIs these platforms provide so companies can show jobs on their own sites. No login, no personal data.

## Every field you get

| Field | Example |
|---|---|
| `company` | OpenAI |
| `title` | Technical Program Manager, Compute Infrastructure |
| `department`, `team` | Technical Program Management |
| `location`, `locations`, `country` | San Francisco · United States |
| `remote`, `workplaceType` | true · Hybrid |
| `employmentType` | FullTime |
| `postedAt`, `updatedAt` | 2026-11-05T02:20:02+00:00 |
| `salaryMin`, `salaryMax`, `salaryCurrency`, `salaryPeriod`, `salaryText` | 207000 · 285000 · USD · 1 YEAR · "$207K – $285K • Offers Equity" |
| `url`, `applyUrl` | links to the job and the application form |
| `descriptionText` / `descriptionHtml` | the full job description |
| `ats`, `boardUrl`, `jobId`, `companyInput`, `scrapedAt` | where the job came from |

Salary is filled in whenever the company publishes it (Ashby, Lever, Recruitee and Greenhouse pay-transparency ranges).

On **Workday**, `department` comes from the site's job family (filled when you use a filter or no job cap, since the Actor then reads the site family by family), the posting date from the job page, and `jobId` is the requisition ID (e.g. JR2031794). Large Workday sites with more than 2,000 open jobs are split automatically, so you still get every job. Workday limits how fast it answers automated requests, so Workday companies are read one request at a time: about 1–3 minutes for a big company.

## Filters

- **Keywords** in the title, department or team (optionally in the description too)
- **Exclude** titles containing words like `intern` or `senior`
- **Locations** (e.g. `London`, `Germany`), with an option to keep remote jobs
- **Remote only**
- **Departments or teams**
- **Posted within the last N days**
- **Max jobs per company** (newest first)

## Monitor companies for new jobs

Turn on **Only new jobs since the last run** and put the Actor on a [schedule](https://docs.apify.com/platform/schedules) (for example every morning). Each run returns only jobs that weren't there before — perfect for alerts to Slack, email, Google Sheets or your CRM through Apify integrations, Zapier or Make.

## Use cases

- **Job boards and newsletters**: build a niche board (remote, AI, climate, a city) from the companies you choose.
- **Sales and lead generation**: find companies hiring for roles that signal they need your product (e.g. "data engineer", "SOC analyst").
- **Recruiting and talent intelligence**: track competitors' hiring, new teams and locations.
- **Job seekers**: watch your dream companies and get only the new roles.
- **AI agents and RAG**: clean, structured job data with full descriptions.
- **Market research**: salary ranges, remote share and hiring trends by company.

## Input example

```json
{
  "companies": ["stripe.com", "https://jobs.ashbyhq.com/openai", "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite"],
  "keywords": ["engineer", "data"],
  "locations": ["London", "New York"],
  "postedWithinDays": 30,
  "maxJobsPerCompany": 50,
  "descriptionFormat": "text"
}
```

A summary of which board each company uses, how many jobs are open and how many were saved is stored in the run's key-value store as `OUTPUT`.

## Good to know

- Not affiliated with Workday, Greenhouse, Lever, Ashby, Workable, SmartRecruiters or Recruitee.

Questions, bugs or a platform you'd like added? Open an issue on the **Issues** tab.
