"""
review.py - The Quant Researcher's review of an economic hypothesis: step HY5.
"""

# A review appends one HypothesisReview: pending, adopted, or rejected with a
# reason. Earlier reviews are never changed; the latest one is the status. The
# hypotheses stay out of git (the repository is public and they are research
# ideas): reviews go to research/hypothesis_review/ in S3.

# %%
# Imports
import getpass
import json
from datetime import datetime, timezone

from oxs.agent_hypothesis.common.llm import schema_errors
from oxs.etl.paths import HYPOTHESIS_DIR, hypothesis_review_path
from oxs.runtime import storage

# %%
# Constants

# Statuses a review can give (hypothesis-review schema)
STATUSES = ("pending", "adopted", "rejected")

# Module that writes the files
PRODUCER = "oxs.agent_hypothesis.review"

# %%
# Review

# Hypothesis by id
def find(hypothesis_id):
    """
    One hypothesis, from the run files of its trading day.

    Parameters
    ----------
    hypothesis_id : str
        {trading_day}-{NN}.

    Returns
    -------
    hypothesis : dict or None
        Hypothesis item; None if no run of that day proposed it.
    """

    folder = HYPOTHESIS_DIR / f"date={hypothesis_id[:10]}"
    for body, _ in storage.read_many(storage.list_files(folder, "*.json")):
        for h in (json.loads(body) if body else {"hypotheses": []})["hypotheses"]:
            if h["hypothesis_id"] == hypothesis_id:
                return h

    return None

# HY5 Append one review
def review(hypothesis_id, status, reason=None, reviewer=None, now=None):
    """
    HY5 Append one review of a hypothesis.

    Parameters
    ----------
    hypothesis_id : str
        Hypothesis reviewed.
    status : str
        pending, adopted or rejected.
    reason : str or None
        Why it was rejected; required with rejected.
    reviewer : str or None
        Who reviews; the login name if None.
    now : datetime.datetime or None
        Review time (UTC); the current time if None.

    Returns
    -------
    record : dict
        The HypothesisReview written.

    Raises
    ------
    KeyError
        If no run proposed the hypothesis.
    ValueError
        If the review does not match its schema, e.g. rejected without a reason.
    """

    if find(hypothesis_id) is None:
        raise KeyError(f"no hypothesis {hypothesis_id}")
    reviewed_at = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record = {"hypothesis_id": hypothesis_id, "reviewed_at": reviewed_at, "reviewer": reviewer or getpass.getuser(),
              "status": status}
    if reason:
        record["reason"] = reason
    errors = schema_errors("hypothesis-review", record)
    if errors:
        raise ValueError(f"review of {hypothesis_id}: {'; '.join(errors)}")
    storage.save(hypothesis_review_path(hypothesis_id, reviewed_at), json.dumps(record, indent=2, ensure_ascii=False),
                 PRODUCER)

    return record
