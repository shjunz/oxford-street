"""
graph.py - The langgraph engine of oxs_hypothesis: step HY2, the supervisor, hypothesis and critic agents as a LangGraph graph.
"""

# START -> supervisor -> hypothesis or critic -> supervisor ... -> record ->
# END. The agents are in agents/, one file each; here is only what they pass
# to each other and in which order they run. A revision replaces only the
# hypotheses the critic wants revised, under the same id. Rejected hypotheses
# are recorded too, with the reason, for the Quant Researcher. make agent-graph
# draws this graph as agent-graph.svg.

# %%
# Imports
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from oxs.agent_hypothesis.agents.critic import VERDICTS, criticise
from oxs.agent_hypothesis.agents.hypothesis import propose, revise
from oxs.agent_hypothesis.agents.supervisor import MOVES, choose
from oxs.agent_hypothesis.common.chat_agent import Stopped
from oxs.agent_hypothesis.common.desk import Desk
from oxs.agent_hypothesis.common.llm import schema_errors

# %%
# State

# What the nodes pass to each other
class State(TypedDict):
    """
    State of one graph run: the hypotheses with their latest critique (none
    after a proposal or revision), whether some were asked for, the
    revisions used, how often each hypothesis_id was rewritten and the
    supervisor's instructions for the next node.
    """

    hypotheses: list[dict]
    proposed: bool
    revisions: int
    rewritten: dict[str, int]
    instructions: str

# %%
# Team

# One run of the three agents
class Team:
    """
    HY2 The supervisor, hypothesis and critic agents of one run.

    Parameters
    ----------
    llm, day, summaries, articles, past, first_number, run
        As in desk.Desk.
    """

    def __init__(self, llm, day, summaries, articles, past, first_number=1, run=None):
        self.llm = llm
        self.config = llm.config
        self.desk = Desk(llm, day, summaries, articles, past, first_number, run)
        self.rounds = 0
        self.revisions = 0
        # Moves of the supervisor the rules did not allow, and the critic's verdicts, each one counted
        self.overruled = 0
        self.verdicts = dict.fromkeys(VERDICTS, 0)

    # Counts of the desk under the names of native.Agent
    tool_calls = property(lambda self: self.desk.tool_calls)
    checked = property(lambda self: self.desk.checked)
    invalid = property(lambda self: self.desk.invalid)

    # Supervisor node
    def supervisor(self, state: State) -> Command[Literal["hypothesis", "critic", "record"]]:
        """
        HY2 Go to the node of the supervisor's next move.
        """

        move, instructions, overruled, rounds = choose(self.llm, self.desk, state)
        self.rounds += rounds
        self.overruled += overruled

        return Command(goto=MOVES[move], update={"instructions": instructions})

    # Hypothesis agent node
    def hypothesis(self, state: State) -> dict:
        """
        HY2 Propose, or rewrite the hypotheses with the verdict revise; one
        not rewritten properly stays as it was, with its critique.
        """

        if not state["proposed"]:
            hypotheses, rounds = propose(self.llm, self.desk)
            self.rounds += rounds
            if hypotheses is None:
                raise Stopped("the hypothesis agent recorded nothing")
            return {"hypotheses": hypotheses, "proposed": True}

        old = [h for h in state["hypotheses"] if h["critique"]["verdict"] == "revise"]
        rewritten, rounds = revise(self.llm, self.desk, old, state["instructions"])
        self.rounds += rounds
        self.revisions += 1
        times = {h["hypothesis_id"]: h["critique"]["revisions"] + 1 for h in old if h["hypothesis_id"] in rewritten}

        return {"hypotheses": [rewritten.get(h["hypothesis_id"], h) for h in state["hypotheses"]],
                "rewritten": {**state["rewritten"], **times}, "revisions": state["revisions"] + 1}

    # Critic agent node
    def critic(self, state: State) -> dict:
        """
        HY2 Judge the hypotheses without a critique; one the critic gives no
        verdict on is dropped, since none is recorded without.
        """

        critiques, rounds = criticise(self.llm, self.desk, [h for h in state["hypotheses"] if "critique" not in h])
        self.rounds += rounds
        judged = []
        for h in state["hypotheses"]:
            key = h["hypothesis_id"]
            if "critique" in h:
                judged.append(h)
            elif key in critiques:
                self.verdicts[critiques[key]["verdict"]] += 1
                judged.append({**h, "critique": {**critiques[key], "revisions": state["rewritten"].get(key, 0)}})
            else:
                self.desk.invalid += 1
                print(f"HY2 {key} dropped: no verdict of the critic")

        return {"hypotheses": judged}

    # Record node
    def record(self, state: State) -> dict:
        """
        HY2 Check the hypotheses with their critiques against the D3 schema.

        Raises
        ------
        ValueError
            If one does not match the schema.
        """

        document = {"run_id": "00000000T000000Z", "trading_day": self.desk.day.isoformat(),
                    "created_at": "2000-01-01T00:00:00Z", "model": self.config["model"],
                    "prompt_version": self.config["prompt_version"], "cost_usd": 0.0, "capped": False,
                    "proposed": True, "engine": "langgraph", "hypotheses": state["hypotheses"]}
        errors = schema_errors("economic-hypothesis", document)
        if errors:
            raise ValueError(f"HY2 hypotheses do not match their schema: {'; '.join(errors)}")

        return {"hypotheses": state["hypotheses"]}

    # The graph
    def graph(self):
        """
        The compiled graph of the three agents and the record step.

        Returns
        -------
        graph : langgraph.graph.state.CompiledStateGraph
            Graph over State.
        """

        builder = StateGraph(State)
        for name in ("supervisor", "hypothesis", "critic", "record"):
            builder.add_node(name, getattr(self, name))
        builder.add_edge(START, "supervisor")
        builder.add_edge("hypothesis", "supervisor")
        builder.add_edge("critic", "supervisor")
        builder.add_edge("record", END)

        return builder.compile()

    # The run
    def work(self):
        """
        HY2 Run the graph.

        Returns
        -------
        hypotheses : list of dict or None
            Hypotheses recorded, each with its critique; None if the day's
            cost limit, or an agent without a result, stopped the run before.

        Raises
        ------
        LlmError
            If Bedrock refused a request or a model did not answer with a tool.
        """

        start = {"hypotheses": [], "proposed": False, "revisions": 0, "rewritten": {}, "instructions": ""}
        # A proposal, a critique and the revisions with theirs, each after a supervisor call, plus the last two nodes
        steps = 4 * (self.config["max_revisions"] + 1) + 2
        try:
            return self.graph().invoke(start, {"recursion_limit": steps + 5})["hypotheses"]
        except Stopped as stop:
            print(f"HY2 team stopped: {stop}")
            return None
