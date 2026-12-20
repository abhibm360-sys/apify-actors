# Google News Scraper with Real Article Links

Scrape **Google News** by search term, topic or edition and get clean article data with the **real publisher URL**, not a `news.google.com` redirect. Optionally pull the **full article text, author and image** from each publisher page.

## Why this one

- **Real links**: Google News RSS gives `news.google.com/rss/articles/...` redirect links. This Actor decodes them to the original article URL (e.g. `https://www.reuters.com/...`), so you can open, store or analyse the source directly.
- **59 editions**: every country and language Google News offers, including India in English, Hindi, Tamil, Bengali, Telugu, Marathi and Malayalam. Run the same search in several editions at once.
- **Search operators work**: `"exact phrase"`, `OR`, `-exclude`, `site:reuters.com`, `intitle:`, plus a time filter (last hour, day, week, month, year).
- **Topics**: Top stories, World, Nation, Business, Technology, Entertainment, Sports, Science, Health.
- **Full text (optional)**: main article text, author, image and description extracted from the publisher's page.
- **Clean output**: no duplicates across searches, newest first, related coverage included.

## Output

| Field | Example |
|---|---|
| `title` | Nvidia unveils new AI chips at CES |
| `source`, `sourceUrl` | Reuters · https://www.reuters.com |
| `url` | https://www.reuters.com/technology/... |
| `publishedAt` | 2026-12-20T08:00:00+00:00 |
| `query` / `topic` | the search or topic that found it |
| `country`, `language` | US · en-US |
| `relatedArticles` | other outlets covering the same story (topic feeds) |
| `articleText`, `author`, `image`, `articleDescription` | when "extract full article text" is on |
| `googleNewsUrl` | the original Google News link |

## Input example

```json
{
  "queries": ["artificial intelligence regulation", "site:techcrunch.com startup funding"],
  "topics": ["BUSINESS", "TECHNOLOGY"],
  "editions": ["US:en", "IN:en", "GB:en"],
  "timeRange": "1d",
  "maxArticlesPerQuery": 50,
  "decodeUrls": true,
  "extractArticleText": false
}
```

## Use cases

- **Media monitoring and PR**: track mentions of your brand, competitors or executives, every hour on a [schedule](https://docs.apify.com/platform/schedules).
- **AI agents, RAG and newsletters**: fresh news with real links and full text for summaries and briefings.
- **Market and investment research**: follow companies, sectors and keywords across countries.
- **Content and SEO**: see what's being covered and who ranks in Google News.
- **Alerts**: send new articles to Slack, email, Google Sheets or a webhook with Apify integrations, Zapier or Make.

## Pricing

Pay per result: **$3 per 1,000 articles** (less on higher Apify plans), including link decoding and full text. Set a maximum cost per run in the run options and the Actor stops there.

## Good to know

- Google News returns up to about 100 articles per search or topic feed. For more, split a broad search into narrower ones or use shorter time ranges on a schedule.
- A few publisher pages block automated reading or are paywalled; those articles still come with title, source, date and link, plus a note in `articleTextError`.
- Not affiliated with Google. Article content belongs to its publishers; use it in line with their terms.

Questions or ideas? Open an issue on the **Issues** tab — I reply quickly.
