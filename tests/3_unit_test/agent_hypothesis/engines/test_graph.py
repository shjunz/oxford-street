"""
test_graph.py - Unit tests of the langgraph engine: the supervisor's rules, revisions, the critic, the cost limit and compare.
"""

# %%
# Imports
import json
from datetime import date

import pytest

pytest.importorskip("langgraph", reason="needs the agent extra")

from oxs.agent_hypothesis import compare, workflow_hy
from oxs.agent_hypothesis.common import desk, llm
from oxs.agent_hypothesis.engines import graph
from oxs.etl.extraction.news import extract_news
from oxs.etl.extraction.news.fed.extract_fed import FedNews
from oxs.runtime import storage, task
from tests.fakes import FakeBedrock
from .test_native import A1, A2, S1, S2, TODAY, _hypothesis

# %%
# Helpers

ID1, ID2 = "2026-12-28-01", "2026-12-28-02"

# Turns of the supervisor, the hypothesis agent and the critic
def _move(move, instructions=""):
    """
    Supervisor turn that chooses the next move.
    """

    return [("next_move", {"move": move, "instructions": instructions})]

def _propose(*hypotheses):
    """
    Hypothesis agent turn that records hypotheses.
    """

    return [("record_hypotheses", {"hypotheses": list(hypotheses)})]

def _judge(**verdicts):
    """
    Critic turn with one verdict per hypothesis: h1="revise" is about 2026-12-28-01.
    """

    return [("record_critiques", {"critiques": [{"hypothesis_id": f"2026-12-28-0{k[1:]}", "verdict": v, "reason": f"why {v}"}
                                                for k, v in verdicts.items()]})]

# A rewritten hypothesis
def _rewrite(hypothesis_id, logic):
    """
    The hypothesis with another economic logic.
    """

    return {**_hypothesis(), "hypothesis_id": hypothesis_id, "economic_logic": logic}

# A team over S1 and S2 answered by a script of turns
def _team(turns, **config):
    """
    The team and its fake client, answered by a script of turns.
    """

    client = FakeBedrock(turns)
    calls = llm.Llm({**llm.load_config(), **config}, TODAY, 0.0, client, "20261228T230001Z")
    return graph.Team(calls, TODAY, [S1, S2], {A1["news_id"]: A1, A2["news_id"]: A2}, []), client

# %%
# Rounds between the agents

def test_accepted_at_once(data_dir):
    """
    Propose, criticise, finish: the hypothesis is recorded with its critique
    and the counts of every agent add up.
    """

    team, client = _team([_move("propose"), [("read_articles", {"refs": ["N1"]})], _propose(_hypothesis()),
                          _move("criticise"), _judge(_1="accept"), _move("finish")])
    found, = team.work()
    assert found["hypothesis_id"] == ID1 and found["cited_news_ids"] == [A1["news_id"]]
    assert found["critique"] == {"verdict": "accept", "reason": "why accept", "revisions": 0}
    assert (team.rounds, team.llm.calls, team.tool_calls, team.checked) == (6, 6, 6, 1)
    assert (team.revisions, team.overruled, team.verdicts) == (0, 0, {"accept": 1, "revise": 0, "reject": 0})
    # The critic sees the hypothesis with refs, and the tool result went back to the hypothesis agent
    assert '"N1"' in client.requests[4]["messages"][0]["content"][0]["text"]
    result = client.requests[2]["messages"][-1]["content"][0]["toolResult"]["content"][0]["text"]
    assert json.loads(result)["articles"][0]["text"] == A1["body"]

def test_revision_replaces_only_the_criticised_one(data_dir):
    """
    A revision gets the critique and the supervisor's instructions, replaces
    the hypothesis under its id and leaves the accepted one alone.
    """

    team, client = _team([_move("propose"), _propose(_hypothesis(), _hypothesis(cited=["N2"])), _move("criticise"),
                          _judge(_1="accept", _2="revise"), _move("revise", "name the horizon"),
                          _propose(_rewrite(ID2, "Better."), _rewrite(ID1, "Not asked.")), _move("criticise"),
                          _judge(_2="accept"), _move("finish")])
    first, second = team.work()
    assert (first["economic_logic"], first["critique"]["revisions"]) == ("Held rates support equities.", 0)
    assert (second["economic_logic"], second["critique"]) == (
        "Better.", {"verdict": "accept", "reason": "why accept", "revisions": 1})
    asked = client.requests[5]["messages"][0]["content"][0]["text"]
    assert "why revise" in asked and "name the horizon" in asked
    assert "Not asked." not in client.requests[7]["messages"][0]["content"][0]["text"]

def test_revisions_end_at_the_limit(data_dir):
    """
    After max_revisions the work finishes even if the supervisor wants
    another revision; the last verdict stays on the hypothesis.
    """

    revise = [_move("revise"), _propose(_rewrite(ID1, "Again.")), _move("criticise"), _judge(_1="revise")]
    team, client = _team([_move("propose"), _propose(_hypothesis()), _move("criticise"), _judge(_1="revise"),
                          *revise, *revise, _move("revise")])
    found, = team.work()
    assert found["critique"] == {"verdict": "revise", "reason": "why revise", "revisions": 2}
    assert (team.revisions, team.overruled, len(client.requests)) == (2, 1, 13)

def test_rejected_is_recorded_with_its_reason(data_dir):
    """
    A rejected hypothesis is kept for the Quant Researcher and not revised.
    """

    team, _ = _team([_move("propose"), _propose(_hypothesis()), _move("criticise"), _judge(_1="reject"), _move("finish")])
    found, = team.work()
    assert found["critique"]["verdict"] == "reject" and team.revisions == 0

def test_supervisor_cannot_skip_the_critic(data_dir):
    """
    A supervisor that finishes before the critique is overruled: the critic
    still judges.
    """

    team, _ = _team([_move("finish"), _propose(_hypothesis()), _move("finish"), _judge(_1="accept"), _move("finish")])
    found, = team.work()
    assert found["critique"]["verdict"] == "accept" and team.overruled == 2

def test_nothing_to_propose(data_dir):
    """
    An empty proposal finishes without the critic.
    """

    team, _ = _team([_move("propose"), _propose(), _move("finish")])
    assert team.work() == []

def test_critic_is_asked_again_for_a_missing_verdict(data_dir):
    """
    The critic gets an error naming the hypothesis it left out; one still
    without a verdict after its last round is dropped.
    """

    turns = [_move("propose"), _propose(_hypothesis(), _hypothesis()), _move("criticise"), _judge(_1="accept"),
             _judge(_1="accept"), _move("finish")]
    config = llm.load_config()
    team, client = _team(turns, agents={**config["agents"], "critic": {"max_rounds": 2}})
    assert [h["hypothesis_id"] for h in team.work()] == [ID1] and team.invalid == 1
    result = client.requests[4]["messages"][-1]["content"][0]["toolResult"]
    assert result["status"] == "error" and ID2 in result["content"][0]["text"]
    assert client.choices()[3:5] == [{"any": {}}, {"tool": {"name": "record_critiques"}}]

def test_failed_rewrite_keeps_the_old_one(data_dir):
    """
    A rewrite that fails the checks leaves the old hypothesis with its
    critique.
    """

    bad = {**_rewrite(ID1, "Worse."), "instruments": ["ES"]}
    team, _ = _team([_move("propose"), _propose(_hypothesis()), _move("criticise"), _judge(_1="revise"),
                     _move("revise"), _propose(bad), _move("finish")])
    found, = team.work()
    assert found["economic_logic"] == "Held rates support equities." and found["critique"]["verdict"] == "revise"

# %%
# Limits and records

def test_daily_limit_stops_the_team(data_dir):
    """
    The limit is checked before each call of each agent: work returns None,
    the run is capped and nothing more is sent.
    """

    team, client = _team([], daily_limit_usd=0.0)
    assert team.work() is None and team.llm.capped and client.requests == []
    # Room for three calls (68.6e-6 USD each) and the worst case of the next one
    worst = llm.Llm(llm.load_config(), TODAY).price(6000, 4096)
    team, client = _team([_move("propose"), _propose(_hypothesis()), _move("criticise"), _judge(_1="accept")],
                         daily_limit_usd=worst)
    assert team.work() is None and team.llm.capped and 0 < len(client.requests) < 6

def test_own_model_and_price_of_an_agent(data_dir):
    """
    An agent with its own model is called and priced with it; a model
    without a price is refused.
    """

    price = {"input": 1.0, "output": 5.0}
    agents = {"critic": {"model": "amazon.nova-pro-v1:0", "price_per_million": price, "max_rounds": 2}}
    team, client = _team([_move("propose"), _propose(_hypothesis()), _move("criticise"), _judge(_1="accept"),
                          _move("finish")], agents=agents, additional_request_fields={})
    team.work()
    assert [r["modelId"] for r in client.requests] == ["amazon.nova-micro-v1:0"] * 3 + ["amazon.nova-pro-v1:0"] + [
        "amazon.nova-micro-v1:0"]
    assert team.llm.cost == pytest.approx((4 * (1000 * 0.049 + 100 * 0.196) + 1000 + 500) / 1e6)
    with pytest.raises(ValueError, match="price_per_million"):
        llm.agent_config({"agents": {"critic": {"model": "x"}}}, "critic")

def test_every_call_is_in_the_audit_log(data_dir, monkeypatch):
    """
    Every model call is recorded once with its agent, and a later round
    holds only the new messages.
    """

    team, client = _team([_move("propose"), [("past_hypotheses", {})], _propose(_hypothesis()), _move("criticise"),
                          _judge(_1="accept"), _move("finish")])
    monkeypatch.setattr(storage, "BUCKET", "oxs-test")
    task._LLM_CALLS.clear()
    team.work()
    calls = list(task._LLM_CALLS)
    task._LLM_CALLS.clear()
    assert [c["agent"] for c in calls] == ["supervisor", "hypothesis", "hypothesis", "supervisor", "critic", "supervisor"]
    assert len(calls) == len(client.requests) and calls[2]["step"] == "HY2 hypothesis round 2"
    assert [m["role"] for m in calls[2]["input"]["messages"]] == ["assistant", "user"]
    schema = json.loads((llm.SCHEMA_DIR / "audit-log.schema.json").read_text())
    from jsonschema import Draft202012Validator
    check = Draft202012Validator({"$ref": "#/$defs/llmCallEntry", "$defs": schema["$defs"]})
    assert [e.message for c in calls for e in check.iter_errors(c)] == []

def test_requests_keep_the_settings_of_config(data_dir):
    """
    LangChain sends the same settings as Llm.turn: temperature, longest
    answer, the model's own fields, and only tool answers.
    """

    team, client = _team([_move("propose"), _propose(), _move("finish")])
    team.work()
    request = client.requests[1]
    assert request["inferenceConfig"] == {"maxTokens": 4096, "temperature": 0}
    assert request["additionalModelRequestFields"] == {"inferenceConfig": {"topK": 1}}
    assert request["toolConfig"]["toolChoice"] == {"any": {}}
    assert "economist" in request["system"][0]["text"]

def test_refused_and_text_answers_fail(data_dir):
    """
    A refused request and an answer without a tool raise LlmError through
    the graph; the text answer is still paid.
    """

    with pytest.raises(llm.LlmError, match="refused"):
        _team([RuntimeError("AccessDeniedException")])[0].work()
    team, _ = _team([[]])
    with pytest.raises(llm.LlmError, match="without a tool"):
        team.work()
    assert team.llm.cost > 0

def test_texts_are_dropped_near_the_input_limit(data_dir):
    """
    Article texts leave the conversation when it would pass max_input_tokens.
    """

    client = FakeBedrock([_move("propose"), [("read_articles", {"refs": ["N1"]})], _propose(), _move("finish")])
    calls = llm.Llm({**llm.load_config(), "max_input_tokens": 6000}, TODAY, 0.0, client)
    team = graph.Team(calls, TODAY, [S1], {A1["news_id"]: {**A1, "body": "x" * 14000}}, [])
    assert team.work() == []
    assert client.requests[2]["messages"][-1]["content"][0]["toolResult"]["content"][0]["text"] == desk.DROPPED

# %%
# Workflow, comparison and diagram

# Turns of one batch of summaries
SUMMARIES = [("record_summaries", {"summaries": [{"ref": "N1", "relevant": True, "summary": "The FOMC held rates."}]})]

def test_workflow_uses_the_engine_of_config(data_dir, monkeypatch):
    """
    With engine langgraph the run file has the engine and the critique and
    matches its schema.
    """

    config = {**llm.load_config(), "engine": "langgraph"}
    monkeypatch.setattr(workflow_hy, "load_config", lambda: config)
    monkeypatch.setattr(workflow_hy, "run_id", lambda: "20261228T230000Z")
    extract_news.save(FedNews(), TODAY, {"press_all": [A1], "speeches": []}, False)
    workflow_hy.research_hypothesis(TODAY, FakeBedrock([SUMMARIES, _move("propose"), _propose(_hypothesis()),
                                                        _move("criticise"), _judge(_1="accept"), _move("finish")]))
    run, = workflow_hy.earlier_runs(TODAY)
    assert run["engine"] == "langgraph" and run["proposed"] and run["rounds"] == 5
    assert run["hypotheses"][0]["critique"]["verdict"] == "accept"
    with pytest.raises(ValueError, match="engine"):
        workflow_hy.make_proposer("other")

def test_compare_writes_a_blind_file(data_dir, tmp_path, monkeypatch):
    """
    Both engines propose from the same summaries; blind.md names neither
    engine nor critique, and research/ gets no new run.
    """

    monkeypatch.setattr(workflow_hy, "run_id", lambda: "20261228T230000Z")
    monkeypatch.setattr(workflow_hy, "load_config", lambda: {**llm.load_config(), "engine": "native"})
    extract_news.save(FedNews(), TODAY, {"press_all": [A1], "speeches": []}, False)
    workflow_hy.research_hypothesis(TODAY, FakeBedrock([SUMMARIES, _propose()]))
    client = FakeBedrock([_propose(_hypothesis()), _move("propose"), _propose(_hypothesis()), _move("criticise"),
                          _judge(_1="accept"), _move("finish")])
    native, team = compare.compare(TODAY, client, tmp_path / "out")
    assert (native["calls"], team["calls"], team["verdicts"]["accept"]) == (1, 5, 1)
    blind = (tmp_path / "out" / "2026-12-28" / "blind.md").read_text()
    assert blind.count("## H") == 2 and "accept" not in blind and "native" not in blind and "langgraph" not in blind
    assert len(workflow_hy.earlier_runs(TODAY)) == 1
    with pytest.raises(ValueError, match="no relevant summary"):
        compare.compare(date(2026, 12, 1), client, tmp_path / "out")

def test_graph_has_every_edge():
    """
    The graph make agent-graph draws has the supervisor's three ways, and
    every agent goes back to the supervisor.
    """

    edges = {(e.source, e.target, e.conditional) for e in _team([])[0].graph().get_graph().edges}
    assert edges == {("__start__", "supervisor", False), ("supervisor", "hypothesis", True), ("supervisor", "critic", True),
                     ("supervisor", "record", True), ("hypothesis", "supervisor", False), ("critic", "supervisor", False),
                     ("record", "__end__", False)}
