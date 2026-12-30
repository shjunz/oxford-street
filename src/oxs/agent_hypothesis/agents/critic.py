"""
critic.py - The critic agent: step HY2, a verdict and a reason for every proposed hypothesis.
"""

# The critic gets the hypotheses, never the hypothesis agent's conversation,
# and checks them with the same read-only tools. Its verdict decides whether a
# hypothesis goes back for a revision; adopting one stays the Quant
# Researcher's decision (HY5).

# %%
# Imports
from oxs.agent_hypothesis.common.chat_agent import run_agent
from oxs.agent_hypothesis.common.desk import FINAL_TOOL, tools
from oxs.agent_hypothesis.common.llm import agent_config

# %%
# Constants

# Tool that ends the critic
CRITIC_TOOL = "record_critiques"

# Verdicts of the D3 schema
VERDICTS = ("accept", "revise", "reject")

# Prompt; change it only together with prompt_version in config.yaml
SYSTEM = """\
You are a sceptical senior economist reviewing the economic hypotheses of a colleague at a futures \
trading desk that trades {instruments}: US equity index, gold and crude oil futures. Today is {day}.
You get today's relevant news of the Federal Reserve Board and the hypotheses. Look for the weakest \
point of each one and check it with the tools:
- Does the cited news really say this? read_articles gives the full text.
- Does every step from the news to the price hold, and is the direction right for that instrument?
- Has the price already moved? price_history gives recent daily closes.
- Is it a repeat of an earlier hypothesis? past_hypotheses gives those with the researcher's review, \
search_news the news of the days before.
Then call record_critiques with one entry for every hypothesis_id:
- accept: no serious flaw.
- revise: a flaw the colleague can fix; say exactly what to change.
- reject: the news does not support it, it is already in the price, or it repeats an earlier one.
Give a concrete reason that names the news or the prices it rests on. Do not rewrite the hypotheses.
You have at most {max_rounds} rounds; the last one may only call record_critiques."""

# %%
# Critic

# Tool schema of record_critiques
def critique_tool(ids):
    """
    Converse tool entry of record_critiques for some hypotheses.

    Parameters
    ----------
    ids : list of str
        hypothesis_id of every hypothesis to criticise.

    Returns
    -------
    tool : dict
        {"toolSpec": {"name", "description", "inputSchema"}}.
    """

    item = {"type": "object", "required": ["hypothesis_id", "verdict", "reason"], "properties": {
        "hypothesis_id": {"type": "string", "enum": list(ids)},
        "verdict": {"type": "string", "enum": list(VERDICTS)},
        "reason": {"type": "string", "description": "the flaw or why there is none; for revise, what to change"}}}
    schema = {"type": "object", "properties": {"critiques": {"type": "array", "items": item}}, "required": ["critiques"]}

    return {"toolSpec": {"name": CRITIC_TOOL, "description": "Record a verdict on every hypothesis; ends the work",
                         "inputSchema": {"json": schema}}}

# Verdicts on some hypotheses
def criticise(llm, desk, hypotheses):
    """
    HY2 Let the critic agent judge some hypotheses.

    Parameters
    ----------
    llm : Llm
        Calls of this run.
    desk : Desk
        The run's articles and tools.
    hypotheses : list of dict
        Hypotheses to judge.

    Returns
    -------
    critiques : dict
        hypothesis_id -> {"verdict", "reason"}; without the hypotheses the
        critic gave no usable verdict on.
    rounds : int
        Model calls used.

    Raises
    ------
    Stopped
        If the day's cost limit was reached.
    LlmError
        If Bedrock refused a request or the model did not answer with a tool.
    """

    config = agent_config(llm.config, "critic")
    ids = [h["hypothesis_id"] for h in hypotheses]
    critiques = {}

    # record_critiques: keeps the usable verdicts and asks again for the missing ones
    def record(given):
        for c in given.get("critiques") or []:
            reason = str(c.get("reason") or "").strip()
            if c.get("hypothesis_id") in ids and c.get("verdict") in VERDICTS and reason:
                critiques[c["hypothesis_id"]] = {"verdict": c["verdict"], "reason": reason}
        missing = [i for i in ids if i not in critiques]
        if missing:
            raise ValueError(f"no verdict with a reason for {', '.join(missing)}")
        return {"recorded": ids}

    system = SYSTEM.format(instruments=", ".join(config["instruments"]), day=desk.day, max_rounds=config["max_rounds"])
    specs = [t for t in tools(config) if t["toolSpec"]["name"] != FINAL_TOOL] + [critique_tool(ids)]
    rounds = run_agent(llm, "critic", system, f"{desk.opening()}\n\nHYPOTHESES TO JUDGE\n{desk.show(hypotheses)}", specs, CRITIC_TOOL,
                       lambda use, number: desk.use(use, {CRITIC_TOOL: record}, "critic", number),
                       lambda: len(critiques) == len(ids))

    return critiques, rounds
