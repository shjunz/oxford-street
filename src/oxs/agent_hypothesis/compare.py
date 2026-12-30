"""
compare.py - Run the native and the langgraph engine on the same summaries and write their hypotheses for a blind review.
"""

# Started by hand on the Quant Researcher's machine. It writes nothing into
# research/: the hypotheses go into build/agent_compare/{day}/, mixed and
# without their engine in blind.md, and with it in key.json, to open only after
# judging blind.md. Its calls are real and cost money, each engine at most the
# daily limit, but are not counted for the day of oxs-research.

# %%
# Imports
import json
import random
import time
from pathlib import Path

from oxs.agent_hypothesis.common.llm import Llm, LlmError, load_config
from oxs.agent_hypothesis.workflow_hy import _read_lines, make_proposer, past_hypotheses, todays_news
from oxs.etl.paths import news_summary_path
from oxs.runtime import storage

# %%
# Constants

ENGINES = ("native", "langgraph")

# Results, not in git
COMPARE_DIR = Path(__file__).resolve().parents[3] / "build" / "agent_compare"

# %%
# Comparison

# Both engines on one day
def compare(day, client=None, folder=COMPARE_DIR):
    """
    Let both engines propose from the relevant summaries of one day; print
    their counts, cost and time and write the two files.

    Parameters
    ----------
    day : datetime.date
        Trading day whose summaries are written.
    client : object or None
        bedrock-runtime client, or a fake in tests.
    folder : Path
        Folder of the results; one folder per day in it.

    Returns
    -------
    results : list of dict
        Per engine: engine, hypotheses, checked, invalid, rounds, tool_calls,
        calls, cost_usd, seconds, revisions, overruled, verdicts, error.

    Raises
    ------
    ValueError
        If the day has no relevant summary.
    """

    config = load_config()
    articles = {a["news_id"]: a for a in todays_news(day)}
    summaries = [s for s in _read_lines(news_summary_path(day)) if s["relevant"] and s["news_id"] in articles]
    if not summaries:
        raise ValueError(f"no relevant summary with its article on {day}")
    # Hypotheses of the day itself are left out: they come from the same news
    past = [h for h in past_hypotheses(day, config["lookback_days"]) if h["trading_day"] < day.isoformat()]

    results = []
    for engine in ENGINES:
        llm = Llm(config, day, 0.0, client)
        proposer = make_proposer(engine, llm, day, summaries, articles, past)
        started, error = time.monotonic(), None
        try:
            hypotheses = proposer.work() or []
        except LlmError as exc:
            hypotheses, error = [], str(exc)
        results.append({"engine": engine, "hypotheses": hypotheses, "checked": proposer.checked,
                        "invalid": proposer.invalid, "rounds": proposer.rounds, "tool_calls": proposer.tool_calls,
                        "calls": llm.calls, "cost_usd": round(llm.cost, 6), "seconds": round(time.monotonic() - started, 1),
                        "revisions": getattr(proposer, "revisions", 0), "overruled": getattr(proposer, "overruled", 0),
                        "verdicts": getattr(proposer, "verdicts", {}), "error": error})

    # Mixed, without the engine, the critique or the id, which would give it away
    mixed = [(r["engine"], h) for r in results for h in r["hypotheses"]]
    random.shuffle(mixed)
    blocks = [f"## H{i}\n\n- instruments: {', '.join(h['instruments'])} {h['expected_direction']}, {h['horizon_days']} days\n"
              f"- logic: {h['economic_logic']}\n- mechanism: {h['mechanism']}\n- news: {', '.join(h['cited_news_ids'])}\n"
              f"- verdict (adopted / rejected, why): \n" for i, (_, h) in enumerate(mixed, 1)]
    out = folder / day.isoformat()
    out.mkdir(parents=True, exist_ok=True)
    (out / "blind.md").write_text(f"# Blind review {day}\n\n" + "\n".join(blocks))
    (out / "key.json").write_text(json.dumps({"order": {f"H{i}": e for i, (e, _) in enumerate(mixed, 1)},
                                              "results": results}, indent=2, ensure_ascii=False))
    for r in results:
        print(f"{r['engine']}: {len(r['hypotheses'])} hypotheses, {r['invalid']} of {r['checked']} dropped, "
              f"{r['calls']} calls, ${r['cost_usd']:.5f}, {r['seconds']}s, {r['revisions']} revisions, "
              f"verdicts {r['verdicts']}, overruled {r['overruled']}{', error: ' + r['error'] if r['error'] else ''}")
    print(f"judge {out / 'blind.md'} before opening key.json")

    return results
