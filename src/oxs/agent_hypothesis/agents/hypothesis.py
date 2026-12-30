"""
hypothesis.py - The hypothesis agent: step HY2, proposes economic hypotheses from today's news and rewrites those the critic wants revised.
"""

# SYSTEM is the prompt of both engines. chat_agent is imported inside run, not
# above, since the native engine reads SYSTEM where LangChain is not installed
# (the oxs image).

# %%
# Imports
from oxs.agent_hypothesis.common.desk import FINAL_TOOL, tools
from oxs.agent_hypothesis.common.llm import agent_config

# %%
# Constants

# Prompts; change them only together with prompt_version in config.yaml
SYSTEM = """\
You are an economist working for a quant researcher at a futures trading desk. The desk trades \
{instruments}: US equity index, gold and crude oil futures. Today is {day}.
From today's relevant news of the Federal Reserve Board propose at most {max_hypotheses} economic \
hypotheses that the researcher could later test on futures prices. You get a summary of each relevant \
article; work with the tools:
- read_articles: the full text of some of today's articles (at most {max_read} per call), when a \
summary leaves out what you need.
- search_news: relevant news of the days before, for the context of today's.
- price_history: recent daily closes of an instrument, to see what the market already did.
- past_hypotheses: the hypotheses of the last days with the researcher's review. Look at them before \
proposing: do not repeat one; a rejected one may only come back if today's news gives a new reason.
- record_hypotheses: ends the work. Each hypothesis gives the economic logic (why the effect should \
exist), the transmission mechanism (from the news to prices, step by step), the instruments it involves \
(only from {instruments}), the expected direction (up, down, or spread for the relative strength of two \
instruments), the horizon in trading days, and the ref of every article of today it is based on (N1, \
N2, ..., only from today's list). Do not write formulas, factor definitions or trading rules. Record an \
empty list if the news gives no clear reason.
You have at most {max_rounds} rounds; the last one may only call record_hypotheses."""

REVISE_TEXT = """\
A critic judged your hypotheses. Rewrite the ones below so that they answer the critique, or make the \
claim smaller where the critic is right. Check the news or the prices again with the tools if needed. \
Then call record_hypotheses with each rewritten hypothesis and its hypothesis_id."""

# %%
# Hypothesis agent

# One conversation of the agent
def _run(llm, desk, text, specs, use, done):
    """
    HY2 Run the hypothesis agent on one first message.

    Parameters
    ----------
    llm : Llm
        Calls of this run.
    desk : Desk
        The run's articles and tools.
    text : str
        First user message.
    specs : list of dict
        Its tools, as in desk.tools.
    use, done : callable
        As in chat_agent.run_agent.

    Returns
    -------
    rounds : int
        Model calls used.
    """

    from oxs.agent_hypothesis.common.chat_agent import run_agent

    config = agent_config(llm.config, "hypothesis")
    system = SYSTEM.format(instruments=", ".join(config["instruments"]), day=desk.day,
                           max_hypotheses=config["max_hypotheses"], max_read=config["max_read_articles"],
                           max_rounds=config["max_rounds"])

    return run_agent(llm, "hypothesis", system, text, specs, FINAL_TOOL, use, done)

# First hypotheses
def propose(llm, desk):
    """
    HY2 Let the agent propose hypotheses from today's news.

    Parameters
    ----------
    llm : Llm
        Calls of this run.
    desk : Desk
        The run's articles and tools.

    Returns
    -------
    hypotheses : list of dict or None
        Hypotheses that passed the checks; None if the agent recorded nothing.
    rounds : int
        Model calls used.
    """

    rounds = _run(llm, desk, desk.opening(), tools(llm.config),
                  lambda use, number: desk.use(use, None, "hypothesis", number), lambda: desk.hypotheses is not None)

    return desk.hypotheses, rounds

# Rewritten hypotheses
def revise(llm, desk, hypotheses, instructions):
    """
    HY2 Let the agent rewrite some hypotheses so that they answer their
    critique.

    Parameters
    ----------
    llm : Llm
        Calls of this run.
    desk : Desk
        The run's articles and tools.
    hypotheses : list of dict
        Hypotheses to rewrite, each with its critique.
    instructions : str
        What the supervisor wants most; may be empty.

    Returns
    -------
    rewritten : dict
        hypothesis_id -> new hypothesis without a critique; without those
        the agent left out or that failed the checks.
    rounds : int
        Model calls used.
    """

    ids = [h["hypothesis_id"] for h in hypotheses]
    rewritten, finished = {}, []

    # record_hypotheses of a revision: each one under the id it replaces
    def record(given):
        dropped = []
        for item in given.get("hypotheses") or []:
            key = item.get("hypothesis_id")
            if key not in ids:
                dropped.append(f"{key} is not one to rewrite")
                continue
            hypothesis, problems = desk.check(item, key)
            if problems:
                dropped.append("; ".join(problems))
            else:
                rewritten[key] = hypothesis
        finished.append(True)
        return {"recorded": list(rewritten), "dropped": dropped}

    # The tool of a proposal with the id of the hypothesis it rewrites
    specs = tools(llm.config)
    item = specs[-1]["toolSpec"]["inputSchema"]["json"]["properties"]["hypotheses"]["items"]
    item["properties"]["hypothesis_id"] = {"type": "string", "enum": ids}
    item["required"] = ["hypothesis_id", *item["required"]]
    text = (f"{desk.opening()}\n\n{REVISE_TEXT}\nInstructions of the team lead: {instructions or 'none'}\n\n"
            f"HYPOTHESES TO REWRITE\n{desk.show(hypotheses)}")
    rounds = _run(llm, desk, text, specs, lambda use, number: desk.use(use, {FINAL_TOOL: record}, "hypothesis", number),
                  lambda: bool(finished))

    return rewritten, rounds
