'''
oxs.research.hypothesis - The oxs_hypothesis workflow: news summaries and economic hypotheses for the Quant Researcher.

Modules:
    llm         Amazon Bedrock calls (Converse API, one tool per call), the daily cost limit, schema checks
    workflow    research_hypothesis: steps ②.3-②.5
    review      the Quant Researcher's review: step ②.7

Runs in the oxs image (task oxs-research), so it must not import the modules
of oxs.research that need the research extra (scipy, statsmodels, numba).
'''
