"""
native.py - The native engine of oxs_hypothesis: step HY2, the hypothesis agent alone, on Llm.turn.
"""

# The agent starts from the day's relevant summaries and decides, round by
# round, which tools of the desk to call. It ends with record_hypotheses, at
# the latest in round max_rounds, which may only call that tool. When the
# conversation would pass max_input_tokens, the article texts read so far are
# dropped from it.

# %%
# Imports
import json

from oxs.agent_hypothesis.agents.hypothesis import SYSTEM
from oxs.agent_hypothesis.common.desk import DROPPED, FINAL_TOOL, Desk, tools
from oxs.agent_hypothesis.common.llm import CHARS_PER_TOKEN, REQUEST_OVERHEAD_TOKENS
from oxs.runtime.task import print_event

# %%
# Agent

# One run of the agent
class Agent(Desk):
    """
    HY2 The hypothesis agent of one run: the desk and the conversation.

    Parameters
    ----------
    *args, **kwargs
        As in desk.Desk.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.messages = []

    # The rounds
    def work(self):
        """
        HY2 Run the rounds until the model records the hypotheses, the day's
        cost limit is reached or max_rounds is used; the last round may only
        call record_hypotheses.

        Returns
        -------
        hypotheses : list of dict or None
            Hypotheses recorded, with hypothesis_id; None if the day's cost
            limit stopped the agent before record_hypotheses.

        Raises
        ------
        LlmError
            If Bedrock refused a request or the model did not answer with a tool.
        """

        config = self.config
        system = SYSTEM.format(instruments=", ".join(config["instruments"]), day=self.day,
                               max_hypotheses=config["max_hypotheses"], max_read=config["max_read_articles"],
                               max_rounds=config["max_rounds"])
        specs = tools(config)
        final = [s for s in specs if s["toolSpec"]["name"] == FINAL_TOOL]
        room = (config["max_input_tokens"] - REQUEST_OVERHEAD_TOKENS) * CHARS_PER_TOKEN
        self.messages = [{"role": "user", "content": [{"text": self.opening()}]}]
        while self.hypotheses is None and self.rounds < config["max_rounds"]:
            self.rounds += 1
            last = self.rounds == config["max_rounds"]
            # Drop the texts read so far when the conversation would not fit the input limit
            if len(json.dumps(self.messages, ensure_ascii=False)) + len(system) + len(json.dumps(specs)) > room:
                for content in self._reads:
                    for article in content["json"]["articles"]:
                        article["text"] = DROPPED
                self._reads = []
            message = self.llm.turn(f"HY2 agent round {self.rounds}", system, self.messages,
                                    final if last else specs, FINAL_TOOL if last else None)
            if message is None:
                break
            self.messages.append(message)
            uses = [c["toolUse"] for c in message["content"] if "toolUse" in c]
            self.messages.append({"role": "user", "content": [self.use(u) for u in uses]})
            print_event("agent_round", {"run_id": self.run, "agent": "hypothesis", "round": self.rounds,
                                        "tools": [u.get("name") for u in uses], "cost_usd": round(self.llm.cost, 6)})

        return self.hypotheses
