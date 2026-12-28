"""
test_news.py - Unit tests of oxs.etl.provider.fed.news: the Fed news data update (FN1, FN2).
"""

# %%
# Imports
import json
from datetime import date

import pytest

from oxs.etl.provider.fed import news
from tests.schema_check import schema_errors

# %%
# Fake Website

TODAY = date(2026, 12, 28)

# RSS document of some items: (guid, pubDate)
def _rss(items):
    entries = "".join(f"<item><title>T {guid}</title><link>https://fed.test/{guid}.htm</link>"
                      f"<guid>https://fed.test/{guid}.htm</guid><category>Monetary Policy</category>"
                      f"<pubDate>{published}</pubDate></item>" for guid, published in items)
    return f"<rss><channel>{entries}</channel></rss>".encode()

# Article page with a text of some bytes
def _page(text):
    return f'<html><div id="nav">Menu</div><div id="article"><p>{text}</p></div></html>'.encode()

# Website that serves two feeds and their pages, recording every request
class FakeWebsite:
    """
    press_all with p1, p2 and speeches with s1; each page's text is `size` bytes.
    """

    def __init__(self, size=10, broken=()):
        self.feeds = {
            news.FEEDS["press_all"]: _rss([("p1", "Mon, 28 Dec 2026 15:00:00 GMT"),
                                           ("p2", "Wed, 23 Dec 2026 21:00:00 GMT")]),
            news.FEEDS["speeches"]: _rss([("s1", "Thu, 24 Dec 2026 14:00:00 GMT")]),
        }
        self.size, self.broken, self.asked = size, set(broken), []

    def get(self, url):
        self.asked.append(url)
        if url in self.feeds:
            return self.feeds[url]
        if url.rsplit("/", 1)[-1][:-4] in self.broken:
            raise OSError("503 Service Unavailable")
        return _page("x" * self.size)

def _run(website, today=TODAY):
    return news.data_update_fed(today, website.get, pause=0)

def _jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()]

# %%
# Feed and Text

def test_feed_items_in_utc_in_feed_order():
    """
    Every item keeps the feed's order; pubDate becomes UTC, the guid is the news_id.
    """

    items = news.parse_feed("press_all", _rss([("b", "Mon, 28 Dec 2026 10:00:00 -0500"), ("a", "Sun, 27 Dec 2026 "
                                                                                             "09:00:00 GMT")]))
    assert [i["news_id"] for i in items] == ["https://fed.test/b.htm", "https://fed.test/a.htm"]
    assert items[0]["published_at"] == "2026-12-28T15:00:00Z" and items[0]["feed"] == "press_all"

def test_text_is_only_the_article_block():
    """
    Text outside id="article" is left out, nested elements are kept, entities decoded.
    """

    page = '<p>Skip</p><div id="article"><div><h3>FOMC</h3><p>Rates &amp; balance</p></div></div><p>Footer</p>'
    assert news.article_text(page) == "FOMC Rates & balance"
    assert news.article_text("<p>no article block</p>") == ""

# %%
# Download and Save

def test_files_of_the_first_day(data_dir):
    """
    Every article goes into its feed's bronze file with the text and a DownloadRecord, and into the
    day's news index without the text; each line matches news-article.schema.json.
    """

    assert _run(FakeWebsite()) == 3
    bronze = data_dir / "providers" / "fed" / "bronze" / "news"
    press = _jsonl(bronze / "20261228_feed=press_all.jsonl")
    assert [r["news_id"] for r in press] == ["https://fed.test/p1.htm", "https://fed.test/p2.htm"]
    assert press[0]["body"] == "x" * 10 and press[0]["body_bytes"] == 10
    record = json.loads((bronze / "20261228_feed=press_all.json").read_text())
    assert record["filters"] == {"feed": "press_all"} and record["articles"] == 2 and record["capped"] is False
    assert not schema_errors("download-record", record)

    index = _jsonl(data_dir / "research" / "news" / "date=2026-12-28" / "index.jsonl")
    assert len(index) == 3 and all("body" not in row for row in index)
    for row in [*press, *index]:
        assert not schema_errors("news-article", row)

def test_an_article_is_downloaded_once(data_dir):
    """
    The next day only asks for the feeds: every item is already in a news index.
    """

    _run(FakeWebsite())
    website = FakeWebsite()
    assert _run(website, date(2026, 12, 29)) == 0
    assert website.asked == list(news.FEEDS.values())
    assert not (data_dir / "research" / "news" / "date=2026-12-29").exists()

def test_daily_limit_stops_the_day(data_dir, monkeypatch):
    """
    At the limit the rest is left for the next day and the records say so; a later run on the same day
    downloads nothing more, the next day downloads the rest.
    """

    monkeypatch.setattr(news, "DAILY_LIMIT", 25)
    assert _run(FakeWebsite()) == 2
    record = json.loads((data_dir / "providers/fed/bronze/news/20261228_feed=press_all.json").read_text())
    assert record["capped"] is True and record["body_bytes"] == 20
    assert _run(FakeWebsite()) == 0
    assert _run(FakeWebsite(), date(2026, 12, 29)) == 1

def test_a_page_not_read_is_left_for_the_next_run(data_dir, capsys):
    """
    A page that fails is skipped without stopping the run, and downloaded the next time.
    """

    assert _run(FakeWebsite(broken={"p2"})) == 2
    assert "p2.htm: not read" in capsys.readouterr().out
    assert _run(FakeWebsite()) == 1
    index = _jsonl(data_dir / "research" / "news" / "date=2026-12-28" / "index.jsonl")
    assert [r["news_id"][-6:] for r in index] == ["p1.htm", "s1.htm", "p2.htm"]

def test_feed_not_read_stops_the_run(data_dir):
    """
    A feed that cannot be read raises: the task fails and is alerted on.
    """

    website = FakeWebsite()
    website.feeds.pop(news.FEEDS["speeches"])

    def get(url):
        if url == news.FEEDS["speeches"]:
            raise OSError("timed out")
        return website.get(url)

    with pytest.raises(OSError):
        news.data_update_fed(TODAY, get, pause=0)

# %%
# S3

def test_index_is_glacier_instant_retrieval_on_s3(s3):
    """
    With the S3 backend the news index is written as Glacier Instant Retrieval, the bronze file as
    Standard (AD-62); the next day finds the downloaded articles through the bucket.
    """

    _run(FakeWebsite())
    client = s3._client
    index = client.head_object(Bucket="oxs-test", Key="research/news/date=2026-12-28/index.jsonl")
    bronze = client.head_object(Bucket="oxs-test", Key="providers/fed/bronze/news/20261228_feed=press_all.jsonl")
    assert index["StorageClass"] == "GLACIER_IR"
    assert bronze.get("StorageClass", "STANDARD") == "STANDARD"
    assert _run(FakeWebsite(), date(2026, 12, 29)) == 0

def test_metrics_are_printed(s3, capsys):
    """
    NewsBytes and NewsCapped go to the log as metric lines for CloudWatch (AD-62).
    """

    _run(FakeWebsite())
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith('{"oxs_metric"')]
    assert {x["oxs_metric"]: x["value"] for x in lines} == {"NewsBytes": 30.0, "NewsCapped": 0.0}
    assert {x["provider"] for x in lines} == {"fed"}
