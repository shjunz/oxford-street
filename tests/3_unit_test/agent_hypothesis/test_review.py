"""
test_review.py - Unit tests of oxs.agent_hypothesis.review and the list and review commands (HY4, HY5).
"""

# %%
# Imports
import json
from datetime import date, datetime, timezone

import pytest

from oxs.agent_hypothesis import __main__ as cli
from oxs.agent_hypothesis import review, workflow_hy
from oxs.etl import paths
from tests.schema_check import schema_errors

# %%
# Helpers

DAY = date(2026, 12, 28)
ID = "2026-12-28-01"

# One run file with one hypothesis
@pytest.fixture
def proposed(data_dir):
    """
    A run of 2026-12-28 that proposed hypothesis ID.
    """

    folder = paths.HYPOTHESIS_DIR / "date=2026-12-28"
    folder.mkdir(parents=True)
    (folder / "20261228T231500Z.json").write_text(json.dumps({
        "run_id": "20261228T231500Z", "trading_day": "2026-12-28", "created_at": "2026-12-28T23:16:40Z",
        "model": "amazon.nova-micro-v1:0", "prompt_version": "v1", "cost_usd": 0.001, "capped": False,
        "proposed": True, "hypotheses": [{
            "hypothesis_id": ID, "economic_logic": "Held rates support equities.", "mechanism": "Valuations.",
            "instruments": ["MES"], "expected_direction": "up", "horizon_days": 5,
            "cited_news_ids": ["https://fed.test/a1.htm"]}]}))

# A review time on the next day (UTC)
def _at(hour):
    """
    Review time on 2026-12-29 (UTC).
    """

    return datetime(2026, 12, 29, hour, tzinfo=timezone.utc)

# %%
# Review

def test_review_appends_and_latest_wins(proposed):
    """
    Each review is a new file matching its schema; the latest one is the
    status.
    """

    first = review.review(ID, "rejected", "already priced in", "qr", _at(9))
    review.review(ID, "adopted", None, "qr", _at(10))
    files = sorted((paths.HYPOTHESIS_REVIEW_DIR / ID).glob("*.json"))
    assert [f.name for f in files] == ["2026-12-29T09:00:00Z.json", "2026-12-29T10:00:00Z.json"]
    assert json.loads(files[0].read_text()) == first and schema_errors("hypothesis-review", first) == []
    hypothesis, = workflow_hy.past_hypotheses(DAY, 30)
    assert (hypothesis["status"], hypothesis["reason"]) == ("adopted", "")

def test_reject_needs_a_reason(proposed):
    """
    rejected without a reason is refused and nothing is written.
    """

    with pytest.raises(ValueError, match="reason"):
        review.review(ID, "rejected", None, "qr", _at(9))
    assert not (paths.HYPOTHESIS_REVIEW_DIR / ID).exists()

def test_unknown_hypothesis_is_refused(proposed):
    """
    A review of a hypothesis no run proposed is refused.
    """

    with pytest.raises(KeyError, match="no hypothesis 2026-12-28-09"):
        review.review("2026-12-28-09", "adopted", None, "qr", _at(9))

def test_commands(proposed, capsys, monkeypatch):
    """
    review records a status; list prints the hypotheses with it; a review
    the schema refuses exits with 1.
    """

    frozen = type("Frozen", (datetime,), {"now": classmethod(lambda cls, tz=None: _at(9))})
    monkeypatch.setattr(cli, "datetime", frozen)
    assert cli.main(["review", ID, "--status", "rejected", "--reason", "no edge", "--reviewer", "qr"]) == 0
    assert cli.main(["review", ID, "--status", "rejected"]) == 1
    assert cli.main(["list", "--status", "rejected"]) == 0
    out = capsys.readouterr().out
    assert f"{ID}  [rejected (no edge)]  MES up, 5 days" in out and "1 hypotheses" in out
