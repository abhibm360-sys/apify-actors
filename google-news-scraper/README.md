# Google News Scraper with Real Article Links

**Who it's for:** anyone who needs fresh news as data: media monitoring and PR, newsletters and briefings, market research, and AI agents or RAG pipelines that need links they can actually open.

**What you get:** Google News results by search term, topic or country edition, one row per article, with the **real publisher URL** in place of the `news.google.com/rss/articles/...` redirect that Google's feed gives you. Optionally the **full article text, author, image and description** from the publisher's page.

| Field | What it holds |
|---|---|
| `title` | the headline |
| `source`, `sourceUrl` | the publisher's name and site |
| `url` | the article's address on the publisher's site (decoded from Google's redirect) |
| `publishedAt` | publication time, ISO 8601, UTC |
| `query` / `topic` | the search or topic that found it |
| `country`, `language` | the Google News edition, e.g. `US` · `en-US` |
| `relatedArticles` | other outlets covering the same story (topic feeds) |
| `articleText`, `author`, `image`, `articleDescription` | filled when "extract full article text" is on |
| `articleTextError` | why the text is missing, when a publisher page couldn't be read |
| `googleNewsUrl` | the original Google News link |

One real row, from a run on 20 Dec 2026 (search term `ISRO`, India edition, fields shown in the console's Articles view):

| publishedAt | title | source | url | query | country | language |
|---|---|---|---|---|---|---|
| 2026-12-20 01:39:07 UTC | GSLV-F18/NVS-03 Mission | Press Information Bureau | `https://www.pib.gov.in/FactsheetDetails.aspx?id=151153&NoteId=151153&ModuleId=16` | ISRO | IN | hi |

**What it costs:** **$4 per 1,000 articles saved** ($3.50 on the Scale plan, $3 on Business). Link decoding and full text are included; there is no extra charge for them. Set a maximum cost per run and the Actor stops there.

## Run it in three steps

1. **Say what to look for:** search terms (operators work: `"exact phrase"`, `OR`, `-exclude`, `site:reuters.com`, `intitle:`), and/or topics (Top stories, World, Nation, Business, Technology, Entertainment, Sports, Science, Health).
2. **Pick editions and a time range:** 59 country and language editions, including India in English, Hindi, Tamil, Bengali, Telugu, Marathi and Malayalam; last hour, day, week, month or year. Turn on full article text if you need it.
3. **Press Start.** Results come newest first with duplicates across searches removed. Download as JSON, CSV or Excel, or put the Actor on a [schedule](https://docs.apify.com/platform/schedules) and send new articles to Slack, email, Google Sheets or a webhook.

## Limits, and what it does not do

- **About 100 articles per search or topic feed.** That is Google News's own limit. For more, split a broad search into narrower ones, or run shorter time ranges on a schedule.
- **Search results can include headlines without your search words.** Google News matches the article's body text too, so a one-word search can bring back stories that only mention it in passing. Turn on **"Only headlines that contain the search words"** (`matchTitle`) to keep an article only when every search word or quoted phrase is in its headline or publisher name. It is off by default because it also removes relevant articles whose headline uses a different word or script (for example a Hindi headline for an English search word). It applies to search terms only, not topics or RSS URLs, and you are charged only for the articles kept.
- **Full text is not guaranteed.** Some publisher pages block automated reading or are paywalled. Those articles still come with title, source, date and link, plus a note in `articleTextError`. It does not get around paywalls or logins.
- **A link is left empty rather than guessed.** If a decoded link doesn't match the article's publisher, `url` is empty and `googleNewsUrl` still works.
- It reads Google News only, not Bing News or publishers' own archives.
- Not affiliated with Google. Article content belongs to its publishers; use it in line with their terms.

## Input example

```json
{
  "queries": ["artificial intelligence regulation", "site:techcrunch.com startup funding"],
  "topics": ["BUSINESS", "TECHNOLOGY"],
  "editions": ["US:en", "IN:en", "GB:en"],
  "timeRange": "1d",
  "maxArticlesPerQuery": 50,
  "matchTitle": false,
  "decodeUrls": true,
  "extractArticleText": false
}
```

## Use cases

- **Media monitoring and PR**: track mentions of your brand, competitors or executives every hour.
- **AI agents, RAG and newsletters**: fresh news with real links and full text for summaries and briefings.
- **Market and investment research**: follow companies, sectors and keywords across countries.
- **Content and SEO**: see what's being covered and who ranks in Google News.

Questions or ideas? Open an issue on the **Issues** tab.
