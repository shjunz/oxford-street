"""
test_dashboard_example.py - Unit tests of docs/render/dashboard_example/build.py against infra/dashboards.py: every
table column and metric line of the two dashboards has an example value, and none is left over.
"""

# %%
# Imports
import doctest
import importlib.util
import json
import re

import pytest
import yaml

from tests.schema_check import ROOT

# %%
# Build Script

# docs/render/dashboard_example/build.py as a module
@pytest.fixture(scope="module")
def build():
    """
    The sample script, loaded from its path (docs/ is not a package); skipped without matplotlib.
    """

    pytest.importorskip("matplotlib")
    spec = importlib.util.spec_from_file_location("dashboard_example", ROOT / "docs/render/dashboard_example/build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

# Dashboard bodies of the synthesized oxs-ops stack; references to other resources become "REF"
@pytest.fixture
def bodies(synth, make_env, resources):
    """
    Bodies of OXS-Infra and OXS-Strategy as infra/dashboards.py builds them.
    """

    ops = synth(make_env())["ops"]
    out = []
    for b in resources(ops, "AWS::CloudWatch::Dashboard").values():
        body = b["Properties"]["DashboardBody"]
        parts = body["Fn::Join"][1] if isinstance(body, dict) else [body]
        out.append(json.loads("".join(x if isinstance(x, str) else "REF" for x in parts)))
    return out

# Dashboard bodies by dashboard name
@pytest.fixture
def named_bodies(synth, make_env, resources):
    """
    Bodies of OXS-Infra and OXS-Strategy as infra/dashboards.py builds them, by DashboardName.
    """

    ops = synth(make_env())["ops"]
    out = {}
    for b in resources(ops, "AWS::CloudWatch::Dashboard").values():
        body = b["Properties"]["DashboardBody"]
        parts = body["Fn::Join"][1] if isinstance(body, dict) else [body]
        out[b["Properties"]["DashboardName"]] = json.loads("".join(x if isinstance(x, str) else "REF" for x in parts))
    return out

# %%
# Examples

def test_every_column_and_line_has_an_example(build, bodies):
    """
    The script has an example value for every table column and metric line of both dashboards, and no
    other: a dashboard that adds or removes one stops the script until the examples follow.
    """

    build.check(bodies)

def test_a_new_column_stops_the_script(build, bodies):
    """
    A column the examples do not know is named in the error.
    """

    # A table without a display line: there the last stats line gives the columns
    widget = next(w for w in bodies[0]["widgets"] if w["type"] == "log" and "display " not in w["properties"]["query"])
    widget["properties"]["query"] += "\n| stats count(*) as brand_new_column"
    with pytest.raises(ValueError, match="column brand_new_column: no example"):
        build.check(bodies)

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_every_section_has_its_widgets(build, named_bodies, name):
    """
    Each section title starts a section; every other widget belongs to the section above it, with y counted
    from the row under the title.
    """

    body = named_bodies[name]
    sections = build.sections(body)
    titles = [w for w in body["widgets"] if w["type"] == "text" and w["properties"]["markdown"].startswith("## ")]
    assert len(sections) == len(titles)
    assert sum(len(widgets) for _, widgets in sections) == len(body["widgets"]) - len(titles)
    assert all(w["y"] >= 0 for _, widgets in sections for w in widgets)

# %%
# Reading Guide

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_reading_guide_follows_the_dashboards(build, named_bodies, name):
    """
    Every dashboard written in reading-guide.md has a reading part for each of its sections, each titled
    widget and each table column, and none for a section, widget or column the dashboard does not have.
    """

    # Columns of a table widget, none for the other kinds
    def columns(widget):
        if widget["type"] != "log":
            return []
        return build.query_columns(build.query_parts(widget["properties"]["query"])[1])

    guide = build.reading_guide((ROOT / build.GUIDE).read_text())
    assert set(guide) == set(build.DASHBOARDS)
    titles = [(title, [(w["properties"]["title"], columns(w)) for w in widgets if w["properties"].get("title")])
              for title, widgets in build.sections(named_bodies[name])]
    build.check_guide(name, guide[name], titles)

# Titles and explained columns of the reading guide of OXS-Strategy, as check_guide takes them
def _guide_titles(build):
    """
    The reading guide of OXS-Strategy and the titles check_guide compares it with.
    """

    guide = build.reading_guide((ROOT / build.GUIDE).read_text())["OXS-Strategy"]
    titles = []
    for section, blocks in guide.items():
        if section == build.COVER:
            continue
        widgets = []
        for kind, text in blocks:
            if kind == "h4":
                widgets.append((text, []))
            elif kind == "sub" and widgets:
                widgets[-1][1].extend(build._explained(text))
        titles.append((section, widgets))
    return guide, titles

def test_a_renamed_widget_stops_the_reading_guide(build):
    """
    A widget title the reading guide does not have is named in the error.
    """

    guide, titles = _guide_titles(build)
    titles[0][1][0] = ("brand new widget", [])
    with pytest.raises(ValueError, match="widget brand new widget: not in the reading guide"):
        build.check_guide("OXS-Strategy", guide, titles)

def test_an_unexplained_column_stops_the_reading_guide(build):
    """
    A table column without a sub-bullet is named in the error.
    """

    guide, titles = _guide_titles(build)
    table = next(w for _, widgets in titles for w in widgets if w[1])
    table[1].append("brand_new_column")
    with pytest.raises(ValueError, match="column brand_new_column: no `brand_new_column`： sub-bullet"):
        build.check_guide("OXS-Strategy", guide, titles)

# %%
# Redaction

def test_redact_removes_accounts(build):
    """
    AWS account ids, ARN prefixes, IBKR accounts and e-mail addresses do not reach the .json.
    """

    text = build.redact("arn:aws:cloudwatch:eu-west-2:123456789012:alarm:oxs-x DU1234567 a@b.com 123456789012")
    assert text == "oxs-x <IBKR account> <e-mail> <AWS account>"

def test_saved_samples_have_no_accounts(build):
    """
    Every text of the committed .json files is redacted.
    """

    # Every text in a JSON value, at any depth
    def texts(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, (list, dict)):
            for v in value.values() if isinstance(value, dict) else value:
                yield from texts(v)

    docs = {name: json.loads((ROOT / build.OUT_DIRS[name] / f"{name}.json").read_text()) for name in build.DASHBOARDS}
    assert [(name, t) for name, doc in docs.items() for t in texts(doc) if build.redact(t) != t] == []

def test_cover_filters(build):
    """
    The cover of the strategy sample names every filter of the dashboard, and what it says to choose is an option of
    each and finds exactly the deployment in strategy/deployments.yaml.
    """

    pytest.importorskip("aws_cdk")
    import dashboards

    registry = yaml.safe_load((ROOT / "strategy/deployments.yaml").read_text())["deployments"]
    subject, = build.SUBJECTS.values()
    assert list(subject["filters"]) == list(dashboards.VARIABLES.values())
    assert all(subject["filters"][label] in dashboards.CHOICES[key] for key, label in dashboards.VARIABLES.items())
    field = {"fund": "id", "strategy": "id", "mode": "mode"}
    found = [d["id"] for d in registry if all(
        re.search(dashboards.CHOICES[key][subject["filters"][dashboards.VARIABLES[key]]], d[field[key]])
        for key in dashboards.OWNER_KEYS)]
    assert found == [subject["deployment"]]

def test_docstring_examples(build):
    """
    The Examples in the script's docstrings hold (docs/ is not in the pytest testpaths, so they run here).
    """

    result = doctest.testmod(build)
    assert result.attempted > 0 and result.failed == 0
