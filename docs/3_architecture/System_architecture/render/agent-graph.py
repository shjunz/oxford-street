"""
agent-graph.py - Write the LangGraph graph of oxs.agent_hypothesis as PlantUML, from its nodes and edges.
"""

# Usage: agent-graph.py OUTPUT.puml (make agent-graph also renders it to
# src/oxs/agent_hypothesis/agent-graph.svg). Needs the agent extra; calls no
# model and no outside service.

# %%
# Imports
import sys
from datetime import date
from pathlib import Path

from oxs.agent_hypothesis.agents.supervisor import MOVES
from oxs.agent_hypothesis.common.llm import Llm, load_config
from oxs.agent_hypothesis.engines.graph import Team

# %%
# Constants

# Text of each node: name, file and what it does; a node without a text fails the run
NODES = {
    "supervisor": ("Supervisor", "agents/supervisor.py", "用 LLM 选下一步，代码检查规则"),
    "hypothesis": ("Hypothesis agent", "agents/hypothesis.py", "提出假设，按批评修改"),
    "critic": ("Critic agent", "agents/critic.py", "逐条给出 accept、revise、reject 和理由"),
    "record": ("Record", "engines/graph.py", "按 D3 schema 校验，交给 HY3 写出"),
}

STYLE = """skinparam defaultFontName "PingFang SC"
skinparam defaultFontSize 15
skinparam shadowing false
skinparam nodesep 90
skinparam ranksep 80
skinparam ArrowColor #707070
skinparam rectangle {
  BackgroundColor #EEF5FC
  BorderColor #3C7FC0
  RoundCorner 12
}
skinparam rectangle<<code>> {
  BackgroundColor #F2F2F2
  BorderColor #999999
}
hide stereotype"""

# %%
# Diagram

# PlantUML text of the graph
def plantuml():
    """
    The graph as PlantUML: a solid arrow is always taken, a dashed one is a
    choice of the supervisor, with the move that leads there.

    Returns
    -------
    text : str
        PlantUML source.
    """

    config, today = load_config(), date.today()
    graph = Team(Llm(config, today), today, [], {}, []).graph().get_graph()
    lines = ["@startuml", STYLE, "title LangGraph 流程：engine 是 langgraph 时怎么提出假设（HY2）"]
    for name in graph.nodes:
        if name not in ("__start__", "__end__"):
            title, file, text = NODES[name]
            kind = " <<code>>" if name == "record" else ""
            lines.append(f'rectangle "<b>{title}</b>\\n<size:12>{file}</size>\\n{text}" as {name}{kind}')
    lines += ['rectangle "开始" as start_ <<code>>', 'rectangle "结束" as end_ <<code>>']
    ends = {"__start__": "start_", "__end__": "end_"}
    for edge in graph.edges:
        source, target = ends.get(edge.source, edge.source), ends.get(edge.target, edge.target)
        moves = "、".join(m for m, node in MOVES.items() if node == edge.target) if edge.conditional else ""
        lines.append(f"{source} {'..>' if edge.conditional else '-->'} {target}{' : ' + moves if moves else ''}")
    lines += ["legend bottom", "实线 = 固定的下一步；虚线 = supervisor 选的下一步",
              f"规则：没有批评的假设不能 finish；最多 revise {config['max_revisions']} 次", "endlegend", "@enduml"]

    return "\n".join(lines) + "\n"

if __name__ == "__main__":
    Path(sys.argv[1]).write_text(plantuml())
