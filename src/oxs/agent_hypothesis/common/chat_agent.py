"""
chat_agent.py - One LangChain agent of the langgraph engine, with the daily cost limit and the audit log around every model call.
"""

# LangChain calls the model itself, not through Llm.turn, so RoundMiddleware
# wraps each call of each agent: it checks max_input_tokens and the day's cost
# limit before the call, and gives the tokens, cost and new messages to
# Llm.record after it. The rules of a round are those of native.py: the model
# may only answer with tools, and the last round only offers the final tool.
# The tools stay the functions of desk.py; here they only get LangChain's
# wrapping. Needs the agent extra, so only the agents and engines/graph.py import this
# module, and workflow_hy.py imports engines/graph.py only for that engine.

# %%
# Imports
import json
import time
from datetime import datetime, timezone

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, hook_config
from langchain_aws import ChatBedrockConverse
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import StructuredTool, ToolException

from oxs.agent_hypothesis.common.desk import DROPPED
from oxs.agent_hypothesis.common.llm import (MODEL_ERROR, RETRIES, LlmError, agent_config, bedrock_client,
                                                estimate_tokens)
from oxs.runtime.task import print_event

# %%
# Messages

# LangChain messages in the audit log's form
def as_converse(messages):
    """
    LangChain messages as Converse messages, the form of the audit log.

    Parameters
    ----------
    messages : list of langchain_core.messages.BaseMessage
        Messages without the system prompt.

    Returns
    -------
    messages : list of dict
        {"role", "content"} with text, toolUse and toolResult blocks.

    Examples
    --------
    >>> as_converse([ToolMessage("4%", tool_call_id="t1")])
    [{'role': 'user', 'content': [{'toolResult': {'toolUseId': 't1', 'content': [{'text': '4%'}]}}]}]
    """

    found = []
    for message in messages:
        if isinstance(message, ToolMessage):
            result = {"toolUseId": message.tool_call_id, "content": [{"text": message.text}]}
            if message.status == "error":
                result["status"] = "error"
            found.append({"role": "user", "content": [{"toolResult": result}]})
        elif isinstance(message, AIMessage):
            text = [{"text": message.text}] if message.text else []
            found.append({"role": "assistant", "content": text + [
                {"toolUse": {"toolUseId": c["id"], "name": c["name"], "input": c["args"]}} for c in message.tool_calls]})
        else:
            found.append({"role": "user", "content": [{"text": message.text}]})

    return found

# %%
# Middleware

# End of the whole graph before the hypotheses are recorded
class Stopped(Exception):
    """
    The day's cost limit was reached, or the hypothesis agent used its rounds without recording.
    """

# Checks and records of every model call of one agent
class RoundMiddleware(AgentMiddleware):
    """
    The rounds of one agent: which tools each may call, the cost limit
    before it and the audit log after it.

    Parameters
    ----------
    llm : Llm
        Calls of this run; its cost is shared by all agents and the summaries.
    name : str
        Agent: supervisor, hypothesis or critic.
    config : dict
        agent_config of the agent.
    final : str
        Tool that ends the agent.
    done : callable
        Without arguments; True once the final tool has succeeded.
    """

    def __init__(self, llm, name, config, final, done):
        super().__init__()
        self.llm = llm
        self.agent = name
        self.config = config
        self.final = final
        self.done = done
        self.rounds = 0
        # Messages of the conversation already in the audit log
        self._logged = 0

    # End after the final tool or the last round
    @hook_config(can_jump_to=["end"])
    def before_model(self, state, runtime):
        """
        End the agent once its final tool has succeeded or its rounds are used.
        """

        return {"jump_to": "end"} if self.done() or self.rounds >= self.config["max_rounds"] else None

    # One model call
    def wrap_model_call(self, request, handler):
        """
        Send one round if it fits the input limit and the day's cost limit,
        and record it. Article texts read so far are dropped from the
        request if it would not fit the input limit.

        Parameters
        ----------
        request : langchain.agents.middleware.ModelRequest
            Round to send.
        handler : callable
            Sends a request.

        Returns
        -------
        response : langchain.agents.middleware.ModelResponse
            Answer with at least one tool call.

        Raises
        ------
        Stopped
            If the call would pass the day's cost limit.
        LlmError
            If the request is over max_input_tokens, Bedrock refused it, or
            the model answered without a tool.
        """

        self.rounds += 1
        step = f"HY2 {self.agent} round {self.rounds}"
        last = self.rounds >= self.config["max_rounds"]
        tools = [t for t in request.tools if t.name == self.final] if last else request.tools
        specs = json.dumps([{"name": t.name, "description": t.description, "schema": t.args_schema} for t in tools])
        system, messages = request.system_message.text, list(request.messages)
        size = lambda: estimate_tokens(system, json.dumps(as_converse(messages), ensure_ascii=False), specs)
        if size() > self.config["max_input_tokens"]:
            messages = [m.model_copy(update={"content": DROPPED}) if isinstance(m, ToolMessage) and m.name == "read_articles"
                        else m for m in messages]
        tokens = size()
        if tokens > self.config["max_input_tokens"]:
            raise LlmError(f"{step}: about {tokens} input tokens, over max_input_tokens")
        if not self.llm.fits(tokens, self.config):
            print(f"{step}: not sent, the day's LLM cost would pass ${self.config['daily_limit_usd']:.4f}")
            raise Stopped(step)

        request = request.override(messages=messages, tools=tools, tool_choice=self.final if last else "any")
        started, clock = datetime.now(timezone.utc), time.monotonic()
        for attempt in range(RETRIES + 1):
            try:
                response = handler(request)
                break
            except Exception as exc:
                code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
                if code == MODEL_ERROR and attempt < RETRIES:
                    print(f"{step}: {MODEL_ERROR}, sent again ({attempt + 1} of {RETRIES})")
                    continue
                raise LlmError(f"{step}: Bedrock refused the request: {exc}") from exc

        # Counted even when the answer cannot be used
        answer = response.result[0]
        usage = answer.usage_metadata or {}
        stop_reason = answer.response_metadata.get("stopReason", "")
        self.llm.record(self.agent, step, system, as_converse(messages[self._logged:]), [t.name for t in tools],
                        [{"name": c["name"], "input": c["args"]} for c in answer.tool_calls],
                        {"inputTokens": usage.get("input_tokens", 0), "outputTokens": usage.get("output_tokens", 0)},
                        stop_reason, started, time.monotonic() - clock, self.config)
        self._logged = len(messages)
        print_event("agent_round", {"run_id": self.llm.run_id, "agent": self.agent, "round": self.rounds,
                                    "tools": [c["name"] for c in answer.tool_calls], "cost_usd": round(self.llm.cost, 6)})
        if not answer.tool_calls:
            raise LlmError(f"{step}: the model answered without a tool (stopReason {stop_reason})")

        return response

# %%
# Agent

# Run one agent
def run_agent(llm, name, system, text, specs, final, use, done):
    """
    HY2 Run one agent from its first message until its final tool succeeds,
    at most max_rounds rounds.

    Parameters
    ----------
    llm : Llm
        Calls of this run.
    name : str
        Agent: supervisor, hypothesis or critic.
    system : str
        System prompt.
    text : str
        First user message.
    specs : list of dict
        Converse toolSpec entries, as in desk.tools.
    final : str
        Tool that ends the agent.
    use : callable
        (toolUse block, round) -> toolResult block, as Desk.use.
    done : callable
        Without arguments; True once the final tool has succeeded.

    Returns
    -------
    rounds : int
        Model calls used.

    Raises
    ------
    Stopped
        If the day's cost limit was reached.
    LlmError
        If Bedrock refused a request or the model did not answer with a tool.
    """

    config = agent_config(llm.config, name)
    rounds = RoundMiddleware(llm, name, config, final, done)

    # A tool of desk.py for LangChain: a failed call becomes an error result for the model
    def tool(spec):
        # Call the tool; an error result is raised so that LangChain handles it
        def run(**given):
            block = use({"name": spec["name"], "input": given}, rounds.rounds)["toolResult"]
            content = block["content"][0]
            if block.get("status") == "error":
                raise ToolException(content["text"])
            return json.dumps(content["json"], ensure_ascii=False)

        return StructuredTool(name=spec["name"], description=spec["description"],
                              args_schema=spec["inputSchema"]["json"], func=run, handle_tool_error=True)

    client = llm.client = llm.client or bedrock_client(config["region"])
    model = ChatBedrockConverse(model=config["model"], client=client, bedrock_client=client, region_name=config["region"],
                                temperature=0, max_tokens=config["max_output_tokens"],
                                additional_model_request_fields=config["additional_request_fields"] or None)
    agent = create_agent(model, [tool(s["toolSpec"]) for s in specs], system_prompt=system, middleware=[rounds], name=name)
    # One tool at a time, so the tools of a round run in the order the model gave
    agent.invoke({"messages": [{"role": "user", "content": text}]},
                 {"recursion_limit": 10 * config["max_rounds"] + 10, "max_concurrency": 1})

    return rounds.rounds
