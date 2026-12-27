'''
news.py - Federal Reserve Board news data update (data_update_fed): steps ②.1, ②.2.

    ②.1 download  the RSS feeds press_all (every press release, FOMC
                  statements included) and speeches, then the page of every
                  article not downloaded before, taking the text of its
                  id="article" block; stop for the day at DAILY_LIMIT bytes
    ②.2 save      the articles with their text into
                  providers/fed/bronze/news/ (deleted after 15 days, AD-62),
                  one file per feed and download date with its DownloadRecord;
                  every field but the text into the news index
                  research/news/date={YYYY-MM-DD}/index.jsonl (kept)

The Board's website content is in the public domain; the source is the Board.
No login, no API key and no IB Gateway. An article whose page cannot be read
is left for the next run; a feed that cannot be read stops the run.

Run:
    python -m oxs.etl.provider.fed.news
'''

# %%
# Imports
import argparse
import json
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

from oxs.etl.paths import NEWS_DIR, bronze_path, news_index_path
from oxs.runtime import storage
from oxs.runtime.task import print_event, print_provider_metric, run_task
from oxs.runtime.timing import timed

# %%
# Constants

# This provider and its one dataset
PROVIDER = "fed"
DATASET = "news"

# RSS feeds, in download order: feed name -> address (AD-62)
FEEDS = {
    "press_all": "https://www.federalreserve.gov/feeds/press_all.xml",
    "speeches": "https://www.federalreserve.gov/feeds/speeches.xml",
}

# Most UTF-8 bytes of article text downloaded per day (AD-62)
DAILY_LIMIT = 1_000_000

# The download date is the date in Chicago, where the schedule runs
TIMEZONE = ZoneInfo("America/Chicago")

# HTTP: who is asking, how long to wait, and the pause before each article page
USER_AGENT = "oxs-news/1.0"
REQUEST_TIMEOUT = 30
PAUSE_SECONDS = 0.5

# id of the HTML element that holds an article's text
ARTICLE_ID = "article"

# Elements without an end tag, which do not open a level
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

# Fields of a news index line: every NewsArticle field but the text (RES-1)
INDEX_FIELDS = ("provider", "news_id", "feed", "title", "link", "category", "published_at", "body_bytes",
                "downloaded_at")

# Module that writes the files
PRODUCER = "oxs.etl.provider.fed.news"

# %%
# Feeds

# One HTTP GET
def _get(url):
    """
    Body of one HTTP GET.

    Parameters
    ----------
    url : str
        Address.

    Returns
    -------
    body : bytes
        Response body.

    Raises
    ------
    OSError
        If the request failed or the answer is not 2xx (urllib.error.URLError).
    """

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        return response.read()

# Items of one RSS feed
def parse_feed(feed, xml):
    """
    Articles of one RSS feed, without their text, in the feed's order.

    Parameters
    ----------
    feed : str
        Feed name, a key of FEEDS.
    xml : bytes
        RSS document.

    Returns
    -------
    articles : list of dict
        provider, news_id (the guid, else the link), feed, title, link,
        category and published_at (UTC, ISO 8601) per item.

    Examples
    --------
    >>> rss = (b"<rss><channel><item><title>FOMC statement</title>"
    ...        b"<link>https://www.federalreserve.gov/a.htm</link><category>Monetary Policy</category>"
    ...        b"<pubDate>Wed, 09 Dec 2026 19:00:00 GMT</pubDate></item></channel></rss>")
    >>> item, = parse_feed("press_all", rss)
    >>> item["news_id"], item["published_at"]
    ('https://www.federalreserve.gov/a.htm', '2026-12-09T19:00:00Z')
    """

    articles = []
    for item in ET.fromstring(xml).iter("item"):
        link = (item.findtext("link") or "").strip()
        published = parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc)
        articles.append({
            "provider": PROVIDER,
            "news_id": (item.findtext("guid") or link).strip(),
            "feed": feed,
            "title": (item.findtext("title") or "").strip(),
            "link": link,
            "category": (item.findtext("category") or "").strip(),
            "published_at": published.strftime("%Y-%m-%dT%H:%M:%SZ"),
        })

    return articles

# %%
# Article Text

# Text of the element with id="article"
class _ArticleText(HTMLParser):
    """
    Collects the text inside the element whose id is ARTICLE_ID.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if self.depth:
            self.depth += tag not in VOID_TAGS
        elif dict(attrs).get("id") == ARTICLE_ID:
            self.depth = 1

    def handle_endtag(self, tag):
        if self.depth and tag not in VOID_TAGS:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.parts.append(data)

# Text of one article page
def article_text(html):
    """
    Text of an article page's id="article" block, whitespace collapsed.

    Parameters
    ----------
    html : str
        Article page.

    Returns
    -------
    text : str
        The block's text; empty if the page has no such block.

    Examples
    --------
    >>> article_text('<div id="nav">Menu</div><div id="article"><p>Rates  are</p><br><p>unchanged.</p></div>')
    'Rates are unchanged.'
    """

    parser = _ArticleText()
    parser.feed(html)

    return " ".join(" ".join(parser.parts).split())

# %%
# Saved News

# Rows of a JSON Lines file
def _read_lines(path):
    """
    Rows of a JSON Lines file; empty if it does not exist.

    Parameters
    ----------
    path : Path
        File.

    Returns
    -------
    rows : list of dict
        One per line.
    """

    body, _ = storage.read(path)

    return [json.loads(line) for line in (body or b"").decode().splitlines() if line.strip()]

# Rows as JSON Lines
def _lines(rows):
    """
    Rows as JSON Lines text.

    Parameters
    ----------
    rows : list of dict
        Rows.

    Returns
    -------
    text : str
        One JSON object per line.
    """

    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)

# Articles in the news indexes of earlier downloads
def known_ids(since):
    """
    news_id of every article in the news indexes from a download date on.

    Parameters
    ----------
    since : datetime.date
        First download date to read: an item of the feeds can only have been
        downloaded on or after the day it was published.

    Returns
    -------
    ids : set of str
        news_id already downloaded.
    """

    files = [f for f in storage.list_files(NEWS_DIR, "date=*/index.jsonl")
             if f.parent.name >= f"date={since:%Y-%m-%d}"]
    ids = set()
    for body, _ in storage.read_many(files):
        ids |= {json.loads(line)["news_id"] for line in (body or b"").decode().splitlines() if line.strip()}

    return ids

# Bronze file of one feed and date
def bronze_file(download_date, feed):
    """
    Bronze file of one feed's articles downloaded on one date.

    Parameters
    ----------
    download_date : datetime.date
        Download date.
    feed : str
        Feed name.

    Returns
    -------
    path : Path
        providers/fed/bronze/news/{YYYYMMDD}_feed={feed}.jsonl.
    """

    return bronze_path(PROVIDER, DATASET, download_date, {"feed": feed}, ".jsonl")

# %%
# Download

# Download the new articles of every feed
def download(today, get=_get, pause=PAUSE_SECONDS):
    """
    ②.1 The new articles of every feed with their text, in feed order, until
    the day's text reaches DAILY_LIMIT, counting the articles already
    downloaded today.

    Parameters
    ----------
    today : datetime.date
        Download date.
    get : callable
        url -> response body; _get, or a fake in tests.
    pause : float
        Seconds to wait before each article page.

    Returns
    -------
    articles : dict
        Feed name -> new articles (NewsArticle rows with body).
    used : int
        Bytes of text downloaded today, earlier runs of the day included.
    capped : bool
        True if an article was left out because of DAILY_LIMIT.

    Raises
    ------
    OSError
        If a feed cannot be read.
    """

    items = {feed: parse_feed(feed, get(url)) for feed, url in FEEDS.items()}
    published = [a["published_at"][:10] for feed in items.values() for a in feed]
    seen = known_ids(min(date.fromisoformat(min(published)), today) if published else today)
    used = sum(r["body_bytes"] for feed in FEEDS for r in _read_lines(bronze_file(today, feed)))

    articles = {feed: [] for feed in FEEDS}
    capped = False
    for feed, feed_items in items.items():
        for item in feed_items:
            if item["news_id"] in seen:
                continue
            if used >= DAILY_LIMIT:
                capped = True
                break
            time.sleep(pause)
            try:
                text = article_text(get(item["link"]).decode("utf-8", errors="replace"))
            except OSError as error:
                print(f"②.1 {item['link']}: not read ({error}); left for the next run")
                continue
            size = len(text.encode())
            if used + size > DAILY_LIMIT:
                capped = True
                break
            used += size
            seen.add(item["news_id"])
            downloaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            articles[feed].append({**item, "body": text, "body_bytes": size, "downloaded_at": downloaded_at})
        if capped:
            break

    return articles, used, capped

# Save the day's articles
def save(today, articles, capped):
    """
    ②.2 Append the new articles to the day's bronze file of each feed, with
    its DownloadRecord, and to the day's news index.

    Parameters
    ----------
    today : datetime.date
        Download date.
    articles : dict
        Feed name -> new articles, as download returns them.
    capped : bool
        True if the day's downloads stopped at DAILY_LIMIT; written in the
        DownloadRecord of each feed saved.

    Returns
    -------
    count : int
        New articles saved.
    """

    new = [a for feed in FEEDS for a in articles[feed]]
    if not new:
        return 0

    for feed in FEEDS:
        if not articles[feed]:
            continue
        path = bronze_file(today, feed)
        rows = _read_lines(path) + articles[feed]
        storage.save(path, _lines(rows), PRODUCER)
        record = {"provider": PROVIDER, "table": DATASET, "filters": {"feed": feed}, "columns": None,
                  "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "articles": len(rows), "body_bytes": sum(r["body_bytes"] for r in rows), "capped": capped}
        storage.save(path.with_suffix(".json"), json.dumps(record, indent=2), PRODUCER)

    index = news_index_path(today)
    rows = _read_lines(index) + [{k: a[k] for k in INDEX_FIELDS} for a in new]
    storage.save(index, _lines(rows), PRODUCER)

    return len(new)

# %%
# Data Update

# Nightly news data update entry point
def data_update_fed(today=None, get=_get, pause=PAUSE_SECONDS):
    """
    The nightly Fed news update: steps ②.1, ②.2, then the day's text size and
    whether it hit the limit as the metrics NewsBytes and NewsCapped.

    Parameters
    ----------
    today : datetime.date or None
        Download date; the date in Chicago if None.
    get : callable
        url -> response body.
    pause : float
        Seconds to wait before each article page.

    Returns
    -------
    count : int
        New articles saved.

    Raises
    ------
    OSError
        If a feed cannot be read.
    """

    today = today or datetime.now(TIMEZONE).date()
    with timed("②.1 download"):
        articles, used, capped = download(today, get, pause)
    with timed("②.2 save"):
        count = save(today, articles, capped)
    print(f"②.1-②.2 {count} new articles, {used} bytes of text today{' (daily limit reached)' if capped else ''}")

    print_provider_metric(PROVIDER, "NewsBytes", used)
    print_provider_metric(PROVIDER, "NewsCapped", int(capped))
    print_event("news", {"provider": PROVIDER, "download_date": today.isoformat(), "new_articles": count,
                         **{f"{feed}_articles": len(articles[feed]) for feed in FEEDS},
                         "body_bytes": used, "capped": capped})

    return count

# Command line
def main(argv=None):
    """
    Run data_update_fed from the command line.

    Parameters
    ----------
    argv : list of str
        Arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        Process exit code: 0 on success.
    """

    parser = argparse.ArgumentParser(description="Federal Reserve Board news data update (steps ②.1, ②.2)")
    argv = sys.argv[1:] if argv is None else argv
    parser.parse_args(argv)

    def run():
        data_update_fed()

    return run_task(run, " ".join(["python -m oxs.etl.provider.fed.news", *argv]), provider=PROVIDER)

if __name__ == "__main__":
    sys.exit(main())
