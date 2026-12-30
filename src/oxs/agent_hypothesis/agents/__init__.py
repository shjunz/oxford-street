'''
oxs.agent_hypothesis.agents - The three agents of the langgraph engine, one file each: its prompt, its final
tool and the function that runs it.

Files:
    supervisor.py  choose: the team's next move, under the two rules
    hypothesis.py  propose, revise: economic hypotheses from today's news; the native engine uses its prompt too
    critic.py      criticise: a verdict and a reason for every hypothesis
'''
