"""Search relevance: Google News search matches the article body, so a search for ISRO can return
headlines that never mention it. `matchTitle` keeps only rows whose headline (or publisher name) has the terms.

The feed below is a constructed fixture in Google News RSS shape (the sandbox cannot reach news.google.com and the
20 Dec run's dataset was not saved). First item is the real row from that run; the others stand in for the loose ones.
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.gnews import filter_by_title, parse_feed, title_matches  # noqa: E402

FEED = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>"ISRO" - Google News</title>
<item><title>GSLV-F18/NVS-03 Mission - Press Information Bureau</title><link>https://news.google.com/rss/articles/A1</link>
<guid>A1</guid><pubDate>Sun, 20 Dec 2026 01:39:07 GMT</pubDate><description>x</description>
<source url="https://www.pib.gov.in">Press Information Bureau</source></item>
<item><title>ISRO sets date for next navigation satellite launch - The Hindu</title><link>https://news.google.com/rss/articles/A2</link>
<guid>A2</guid><pubDate>Sat, 19 Dec 2026 10:00:00 GMT</pubDate><description>x</description>
<source url="https://www.thehindu.com">The Hindu</source></item>
<item><title>Private rocket startups raise new funding round - Mint</title><link>https://news.google.com/rss/articles/A3</link>
<guid>A3</guid><pubDate>Sat, 19 Dec 2026 09:00:00 GMT</pubDate><description>x</description>
<source url="https://www.livemint.com">Mint</source></item>
<item><title>\u0907\u0938\u0930\u094b \u0915\u093e \u0928\u092f\u093e \u092e\u093f\u0936\u0928 - Aaj Tak</title><link>https://news.google.com/rss/articles/A4</link>
<guid>A4</guid><pubDate>Sat, 19 Dec 2026 08:00:00 GMT</pubDate><description>x</description>
<source url="https://www.aajtak.in">Aaj Tak</source></item>
<item><title>Misrouted parcel reaches owner after a year - Example Daily</title><link>https://news.google.com/rss/articles/A5</link>
<guid>A5</guid><pubDate>Sat, 19 Dec 2026 07:00:00 GMT</pubDate><description>x</description>
<source url="https://example.com">Example Daily</source></item>
</channel></rss>"""


def titles(items):
    return [i["title"] for i in items]


def test_feed_has_headlines_without_the_term():
    items = parse_feed(FEED)
    assert len(items) == 5
    assert sum(bool(re.search(r"\bisro\b", i["title"], re.I)) for i in items) == 1


def test_match_title_keeps_only_headlines_with_the_term():
    kept, dropped = filter_by_title(parse_feed(FEED), "ISRO")
    assert titles(kept) == ["ISRO sets date for next navigation satellite launch"]
    assert dropped == 4


def test_whole_word_only():
    assert not title_matches("ISRO", "Misrouted parcel reaches owner", None)
    assert title_matches("isro", "ISRO: launch on Friday", None)
    assert not title_matches("AI", "Minister said talks will continue", None)


def test_publisher_name_counts():
    assert title_matches("Reuters", "Markets close higher", "Reuters")


def test_all_words_needed_and_phrases():
    assert title_matches("electric vehicles India", "India cuts tax on electric vehicles", None)
    assert not title_matches("electric vehicles India", "Electric vehicles sales rise in Europe", None)
    assert title_matches('"electric vehicles" India', "India: electric vehicles get cheaper", None)
    assert not title_matches('"electric vehicles" India', "India: vehicles go electric", None)


def test_or_means_any_side():
    assert title_matches("ISRO OR NASA", "NASA delays launch", None)
    assert not title_matches("ISRO OR NASA", "ESA delays launch", None)


def test_operators_are_ignored_but_intitle_counts():
    assert title_matches("ISRO site:thehindu.com when:7d -cricket", "ISRO names new chief", None)
    assert title_matches("intitle:ISRO launch", "ISRO launch moved", None)
    assert not title_matches("intitle:ISRO", "Space agency launch moved", None)


def test_query_with_only_operators_keeps_everything():
    kept, dropped = filter_by_title(parse_feed(FEED), "site:pib.gov.in when:7d")
    assert len(kept) == 5 and dropped == 0


def test_other_scripts_match_in_their_own_script():
    assert title_matches("\u0907\u0938\u0930\u094b", "\u0907\u0938\u0930\u094b \u0915\u093e \u0928\u092f\u093e \u092e\u093f\u0936\u0928", None)
