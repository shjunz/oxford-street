"""
test_desk.py - Unit tests of the desk: the tools every agent of HY2 uses and the checks of a hypothesis.
"""

# %%
# Imports
import json
from datetime import date

import pandas as pd

from oxs.agent_hypothesis.common import desk, llm
from oxs.etl import gold
from oxs.etl.extraction.news import extract_news
from oxs.etl.extraction.news.fed.extract_fed import FedNews
from oxs.etl.paths import news_summary_path
from oxs.runtime import storage

# %%
# Helpers

TODAY = date(2026, 12, 28)
EARLIER = date(2026, 12, 23)

# One article of the Fed press_all feed
def _article(guid, body="Rates are unchanged."):
    """
    NewsArticle of 2026-12-28 as the bronze file has it.
    """

    return {"provider": "fed", "news_id": f"https://fed.test/{guid}.htm", "feed": "press_all", "title": f"T {guid}",
            "link": f"https://fed.test/{guid}.htm", "category": "Monetary Policy",
            "published_at": "2026-12-28T19:00:00Z", "body": body, "body_bytes": len(body.encode()),
            "downloaded_at": "2026-12-28T22:45:00Z"}

A1, A2 = _article("a1"), _article("a2", "Balance sheet runoff ends.")

# Relevant summary row of one article
def _summary(article, text):
    """
    NewsSummary row of a relevant article.
    """

    return {"provider": "fed", "news_id": article["news_id"], "run_id": "20261228T230000Z", "relevant": True,
            "summary": text, "model": "amazon.nova-micro-v1:0", "prompt_version": "v3"}

S1, S2 = _summary(A1, "The FOMC held rates at 4%."), _summary(A2, "QT ends in March.")

# One hypothesis item as the model gives it, citing articles by ref
def _hypothesis(cited=("N1",), instruments=("MES",)):
    """
    Hypothesis the model gives, without an id.
    """

    return {"economic_logic": "Held rates support equities.", "mechanism": "Lower discount rate, higher valuations.",
            "instruments": list(instruments), "expected_direction": "up", "horizon_days": 5,
            "cited_news_ids": list(cited)}

# A desk over S1 and S2
def _desk(past=(), first_number=1, **config):
    """
    Desk of TODAY with today's two relevant articles.
    """

    calls = llm.Llm({**llm.load_config(), **config}, TODAY)
    return desk.Desk(calls, TODAY, [S1, S2], {A1["news_id"]: A1, A2["news_id"]: A2}, list(past), first_number,
                     "20261228T230001Z")

# One tool call of the hypothesis agent
def _use(table, name, **given):
    """
    Tool result of one call.
    """

    return table.use({"toolUseId": "t1", "name": name, "input": given}, None, "hypothesis", 1)["toolResult"]

# Result of a call that succeeds
def _result(table, name, **given):
    """
    JSON result of one call.
    """

    return _use(table, name, **given)["content"][0]["json"]

# %%
# Articles and hypotheses

def test_opening_lists_the_summaries_by_ref():
    """
    The first message of an agent lists today's relevant articles by ref
    with their title and summary.
    """

    opening = _desk().opening()
    assert "ref: N1\ntitle: T a1" in opening and "summary: QT ends in March." in opening

def test_read_articles_gives_the_text():
    """
    read_articles gives the full text by ref; refs past max_read_articles
    are not read and come back as not_read.
    """

    assert _result(_desk(max_read_articles=1), "read_articles", refs=["N1", "N2"]) == {
        "articles": [{"ref": "N1", "title": "T a1", "text": A1["body"]}], "not_read": ["N2"]}

def test_bad_hypotheses_are_dropped():
    """
    A hypothesis citing a ref that is not today's, or naming an instrument
    not in config.yaml, is dropped; the kept one gets the next id of the day
    and the news_id of its ref.
    """

    table = _desk(first_number=3)
    result = _result(table, "record_hypotheses", hypotheses=[
        _hypothesis(cited=["N9"]), _hypothesis(instruments=["ES"]), _hypothesis(cited=["N2"])])
    assert result["recorded"] == ["2026-12-28-03"] and len(result["dropped"]) == 2
    assert [h["cited_news_ids"] for h in table.hypotheses] == [[A2["news_id"]]]
    assert (table.checked, table.invalid, table.tool_calls) == (3, 2, 1)

def test_bad_calls_come_back_as_errors():
    """
    A call to an unknown article, tool or instrument gives an error result
    with the reason, not an exception.
    """

    table = _desk()
    unknown = _use(table, "read_articles", refs=["N9"])
    missing = _use(table, "delete_everything")
    instrument = _use(table, "price_history", instrument="ES", days=30)
    assert all(r["status"] == "error" for r in (unknown, missing, instrument))
    assert "N9" in unknown["content"][0]["text"] and "no tool" in missing["content"][0]["text"]
    assert "ES" in instrument["content"][0]["text"]

# %%
# Earlier News, Hypotheses and Prices

def test_past_hypotheses_filters_by_status():
    """
    past_hypotheses gives the earlier hypotheses with their review, only of
    the status asked for.
    """

    past = [{**_hypothesis(), "hypothesis_id": "2026-12-23-01", "trading_day": "2026-12-23", "status": "rejected",
             "reason": "already priced in"},
            {**_hypothesis(), "hypothesis_id": "2026-12-23-02", "trading_day": "2026-12-23", "status": "pending",
             "reason": ""}]
    item, = _result(_desk(past), "past_hypotheses", status="rejected")["hypotheses"]
    assert (item["hypothesis_id"], item["reason"]) == ("2026-12-23-01", "already priced in")

def test_search_news_finds_earlier_summaries(data_dir):
    """
    search_news returns the relevant summaries of the days before, filtered
    by keyword.
    """

    extract_news.save(FedNews(), EARLIER, {"press_all": [A1], "speeches": []}, False)
    storage.save(news_summary_path(EARLIER), json.dumps({**S1, "summary": "The FOMC held rates."}) + "\n", "test")
    assert _result(_desk(), "search_news", days=10, keyword="fomc")["news"] == [
        {"date": "2026-12-23", "title": "T a1", "published_at": "2026-12-28T19:00:00Z", "summary": "The FOMC held rates."}]
    assert _result(_desk(), "search_news", days=10, keyword="oil")["news"] == []

def test_price_history_reads_gold(data_dir):
    """
    price_history reads the continuous contract's daily closes from the gold
    and their change.
    """

    instrument = {"instrument_id": "CONTFUT:MES:CME", "sec_type": "CONTFUT", "symbol": "MES", "exchange": "CME"}
    days = pd.to_datetime(["2026-12-23", "2026-12-24"]).tz_localize("UTC") + pd.Timedelta(hours=22)
    bars = pd.DataFrame([{"instrument_id": "CONTFUT:MES:CME", "timestamp": d, "provider": "test", "close": c,
                          "volume": 1.0} for d, c in zip(days, (100.0, 102.0))]).assign(
        known_from=pd.Timestamp("2026-12-25", tz="UTC"),
        **{f: 1.0 for f in ("open", "high", "low", "close_raw", "close_adj")})
    with gold.gold_lock("test"):
        gold.update_table("instrument", pd.DataFrame([instrument]), [])
        gold.update_table("daily_bar", bars, [])
    assert _result(_desk(), "price_history", instrument="MES", days=30) == {"instrument": "MES", "change_pct": 2.0, "closes": [
        {"date": "2026-12-23", "close": 100.0}, {"date": "2026-12-24", "close": 102.0}]}
