"""
test_dashboard_filters.py - Unit tests of docs/render/dashboard_filters/build.py: the two pictures of what each filter shows.
"""

# %%
# Imports
import importlib.util

import pytest

pytest.importorskip("aws_cdk")

from tests.schema_check import ROOT

# %%
# Pictures

# The script that draws the pictures
@pytest.fixture(scope="module")
def build():
    """
    docs/render/dashboard_filters/build.py as a module.
    """

    spec = importlib.util.spec_from_file_location("dashboard_filters", ROOT / "docs/render/dashboard_filters/build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_pictures_are_up_to_date(build, synth, make_env, name):
    """
    The SVG in docs/6_fund_record is what infra/dashboards.py gives now; if not, run make dashboard-filters.
    """

    bodies = build.read_bodies(synth(make_env())["ops"])
    assert build.OUT[name].read_text(encoding="utf-8") == build.draw(name, bodies[name])

@pytest.mark.parametrize("query, owner, workflows, containers", [
    ("SOURCE '/ecs/oxs-live' | filter oxs_event = \"rebalance\"\n| __oxs_fund__", "all", ["RB"], None),
    ("SOURCE '/ecs/oxs-live' | SOURCE '/ecs/oxs-data-update' | filter component = \"ETL\"\n| __oxs_fund__ __oxs_container__",
     "part", ["RB", "MD", "FN"], ["ETL"]),
    ("SOURCE '/ecs/ib-gateway' | filter @message like /x/\n| __oxs_workflow__", "none", ["RB", "PF", "MD"], None),
    ("SOURCE '/aws/events/oxs-task-stopped' | filter x\n| __oxs_workflow__", "none", ["RB", "PF", "DS", "MD", "FN", "HY"], None)])
def test_marks_of_a_table(build, query, owner, workflows, containers):
    """
    The marks come from the log groups and the first filter of a query: an event, a component, or a task's text.
    """

    marks = build.table_marks(query + '\n| filter coalesce(oxs_table, "Ops") like /__oxs_role__/')
    assert marks == {"owner": owner, "workflows": workflows, "containers": containers, "roles": ["Ops"]}

def test_a_table_without_filters_has_no_marks(build):
    """
    A table no filter changes, like the last errors, has no marks.
    """

    assert build.table_marks("SOURCE '/ecs/oxs-live' | filter @message like /error/") is None
