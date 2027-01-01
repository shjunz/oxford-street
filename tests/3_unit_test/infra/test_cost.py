"""
test_cost.py - Unit tests of infra/cost.py: the two budgets of I7.
"""

# %%
# Budgets
def test_budget_lines(ops, resources):
    """
    oxs-live-budget without Amazon Bedrock: $10 forecast and $7 actual to oxs-alerts, $10 actual to oxs-cost-stop
    (AD-22, AD-47); oxs-research-budget with Amazon Bedrock only: $2 actual to oxs-alerts, $3 actual to
    oxs-research-stop (AD-65); both count usage before credits and refunds (AD-66).
    """

    topics = {t["Properties"]["TopicName"]: k for k, t in resources(ops, "AWS::SNS::Topic").items()}
    budgets = {b["Properties"]["Budget"]["BudgetName"]: b["Properties"]
               for b in resources(ops, "AWS::Budgets::Budget").values()}
    assert set(budgets) == {"oxs-live-budget", "oxs-research-budget"}

    # Topic of each notification of a budget, by its kind and amount
    def lines(name):
        return {(n["Notification"]["NotificationType"], n["Notification"]["Threshold"]): n["Subscribers"][0]["Address"]
                for n in budgets[name]["NotificationsWithSubscribers"]}

    assert lines("oxs-live-budget") == {("FORECASTED", 10): {"Ref": topics["oxs-alerts"]},
                                        ("ACTUAL", 7): {"Ref": topics["oxs-alerts"]},
                                        ("ACTUAL", 10): {"Ref": topics["oxs-cost-stop"]}}
    assert lines("oxs-research-budget") == {("ACTUAL", 2): {"Ref": topics["oxs-alerts"]},
                                            ("ACTUAL", 3): {"Ref": topics["oxs-research-stop"]}}
    bedrock = {"Dimensions": {"Key": "SERVICE", "Values": ["Amazon Bedrock"]}}
    usage = {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}
    assert budgets["oxs-live-budget"]["Budget"]["FilterExpression"] == {"And": [{"Not": bedrock}, usage]}
    assert budgets["oxs-research-budget"]["Budget"]["FilterExpression"] == {"And": [bedrock, usage]}
    assert budgets["oxs-live-budget"]["Budget"]["BudgetLimit"]["Amount"] == 10
    assert budgets["oxs-research-budget"]["Budget"]["BudgetLimit"]["Amount"] == 3
    assert [b["Budget"]["Metrics"] for b in budgets.values()] == [["UnblendedCost"]] * 2
    assert not any("CostTypes" in b["Budget"] for b in budgets.values())
