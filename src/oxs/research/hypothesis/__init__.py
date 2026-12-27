'''
oxs.research.hypothesis - oxs_hypothesis: news summaries and economic hypotheses for the Quant Researcher.

Modules:
    llm         Amazon Bedrock calls (Converse API, a summary batch or an agent round per call), the daily cost limit, schema checks
    workflow    research_hypothesis: steps ②.3-②.5; the fixed summary batches of ②.4
    agent       the hypothesis agent of ②.4: its read-only tools and rounds
    review      the Quant Researcher's review: step ②.7

Runs in the oxs image (task oxs-research), so it must not import the modules
of oxs.research that need the research extra (scipy, statsmodels, numba).
'''
