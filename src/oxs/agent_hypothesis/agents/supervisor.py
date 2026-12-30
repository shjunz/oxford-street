"""
supervisor.py - The supervisor agent: step HY2, chooses whether the team proposes, criticises, revises or finishes.
"""

# The choice is an LLM call, but only a move that keeps two rules is followed:
# no hypothesis is recorded without a critique, and hypotheses go back for a
# revision at most max_revisions times. Otherwise the allowed move is taken.

# %%
# Imports
from oxs.agent_hypothesis.common.chat_agent import run_agent

# %%
# Constants

# Tool of the supervisor
SUPERVISOR_TOOL = "next_move"

# Move of the supervisor -> node of the graph it leads to
MOVES = {"propose": "hypothesis", "criticise": "critic", "revise": "hypothesis", "finish": "record"}

# Prompt; change it only together with prompt_version in config.yaml
SYSTEM = """\
You lead a small research team at a futures trading desk: a hypothesis agent that proposes economic \
hypotheses from today's news, and a critic agent that judges them. Choose the team's next move with \
the tool next_move:
- propose: the hypothesis agent proposes hypotheses. Only when none were proposed yet.
- criticise: the critic judges the hypotheses without a critique. Every new or revised hypothesis \
needs one before the work can finish.
- revise: the hypothesis agent rewrites the hypotheses with the verdict revise. Only while revisions \
are left; choose it when the critic's point can be fixed, and say in instructions what matters most.
- finish: hand the hypotheses and critiques to the researcher. Only when every one has a critique."""

# %%
# Supervisor

# Moves the rules allow
def allowed_moves(state, max_revisions):
    """
    Moves that keep the two rules in some state; the first one is taken when
    the supervisor chooses another.

    Parameters
    ----------
    state : dict
        graph.State before the move.
    max_revisions : int
        Most revisions of a run.

    Returns
    -------
    moves : list of str
        Keys of MOVES.

    Examples
    --------
    >>> allowed_moves({"proposed": True, "hypotheses": [{"hypothesis_id": "a"}], "revisions": 0}, 2)
    ['criticise']
    >>> judged = {"proposed": True, "hypotheses": [{"critique": {"verdict": "revise"}}], "revisions": 1}
    >>> allowed_moves(judged, 2), allowed_moves(judged, 1)
    (['revise', 'finish'], ['finish'])
    """

    if not state["proposed"]:
        return ["propose"]
    if any("critique" not in h for h in state["hypotheses"]):
        return ["criticise"]
    if state["revisions"] < max_revisions and any(h["critique"]["verdict"] == "revise" for h in state["hypotheses"]):
        return ["revise", "finish"]

    return ["finish"]

# Next move of the team
def choose(llm, desk, state):
    """
    HY2 Let the supervisor choose the next move; a move the rules do not
    allow is replaced by the first allowed one.

    Parameters
    ----------
    llm : Llm
        Calls of this run.
    desk : Desk
        The run's articles and tools.
    state : dict
        graph.State before the move.

    Returns
    -------
    move : str
        Key of MOVES.
    instructions : str
        For a revision: what matters most; may be empty.
    overruled : bool
        True if the supervisor chose a move the rules do not allow.
    rounds : int
        Model calls used.

    Raises
    ------
    Stopped
        If the day's cost limit was reached.
    LlmError
        If Bedrock refused a request or the model did not answer with a tool.
    """

    chosen = {}

    # next_move: any known move is taken here and checked below
    def record(given):
        if given.get("move") not in MOVES:
            raise ValueError(f"move is one of {', '.join(MOVES)}")
        chosen.update(given)
        return {"move": given["move"]}

    schema = {"type": "object", "required": ["move"], "properties": {
        "move": {"type": "string", "enum": list(MOVES)},
        "instructions": {"type": "string", "description": "for revise: what matters most in the revision"}}}
    spec = {"toolSpec": {"name": SUPERVISOR_TOOL, "description": "Choose the team's next move",
                         "inputSchema": {"json": schema}}}
    limit = llm.config["max_revisions"]
    waiting = [h["hypothesis_id"] for h in state["hypotheses"] if "critique" not in h]
    text = (f"Hypotheses proposed: {'yes' if state['proposed'] else 'not yet'}\n"
            f"Without a critique: {', '.join(waiting) or 'none'}\n"
            f"Revisions left: {limit - state['revisions']}\n\nHYPOTHESES\n{desk.show(state['hypotheses'])}")
    rounds = run_agent(llm, "supervisor", SYSTEM, text, [spec], SUPERVISOR_TOOL,
                       lambda use, number: desk.use(use, {SUPERVISOR_TOOL: record}, "supervisor", number),
                       lambda: bool(chosen))

    allowed = allowed_moves(state, limit)
    move = chosen.get("move")
    overruled = move not in allowed
    if overruled:
        print(f"HY2 supervisor chose {move}, not allowed now; {allowed[0]} instead")
        move = allowed[0]
    print(f"HY2 supervisor: {move}")

    return move, str(chosen.get("instructions") or ""), overruled, rounds
