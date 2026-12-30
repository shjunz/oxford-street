"""
test_extract_fed.py - Unit tests of oxs.etl.extraction.news.fed.extract_fed:
the Fed's RSS items and article text.
"""

# %%
# Imports
from oxs.etl.extraction.news.fed.extract_fed import article_text, parse_feed
from tests.unit_test.etl.extraction.news.test_extract_news import _rss

# %%
# Feed and Text

def test_feed_items_in_utc_in_feed_order():
    """
    Every item keeps the feed's order; pubDate becomes UTC, the guid is the news_id.
    """

    items = parse_feed("press_all", _rss([("b", "Mon, 28 Dec 2026 10:00:00 -0500"), ("a", "Sun, 27 Dec 2026 "
                                                                                             "09:00:00 GMT")]))
    assert [i["news_id"] for i in items] == ["https://fed.test/b.htm", "https://fed.test/a.htm"]
    assert items[0]["published_at"] == "2026-12-28T15:00:00Z" and items[0]["feed"] == "press_all"

def test_text_is_only_the_article_block():
    """
    Text outside id="article" is left out, nested elements are kept, entities decoded.
    """

    page = '<p>Skip</p><div id="article"><div><h3>FOMC</h3><p>Rates &amp; balance</p></div></div><p>Footer</p>'
    assert article_text(page) == "FOMC Rates & balance"
    assert article_text("<p>no article block</p>") == ""
