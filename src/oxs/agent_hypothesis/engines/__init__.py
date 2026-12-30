'''
oxs.agent_hypothesis.engines - The two ways to propose the hypotheses of a run, chosen by engine in config.yaml.
Both have work() and the same counts.

Files:
    native.py  Agent: the hypothesis agent alone, on boto3
    graph.py   Team: supervisor, hypothesis and critic agents in a LangGraph graph (needs the agent extra)
'''
