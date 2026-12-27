"""
test_dashboard_example.py - Unit tests of docs/render/dashboard_example/build.py against infra/dashboards.py: every
table column and metric line of the two dashboards has an example value, and none is left over.
"""

# %%
# Imports
import doctest
import importlib.util
import json

import pytest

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

    widget = next(w for w in bodies[0]["widgets"] if w["type"] == "log")
    widget["properties"]["query"] += "\n| stats count(*) as brand_new_column"
    with pytest.raises(ValueError, match="column brand_new_column: no example"):
        build.check(bodies)

def test_every_section_has_its_widgets(build, bodies):
    """
    Each section title starts a section; every other widget belongs to the section above it, with y counted
    from the row under the title.
    """

    for body in bodies:
        sections = build.sections(body)
        titles = [w for w in body["widgets"] if w["type"] == "text" and w["properties"]["markdown"].startswith("## ")]
        assert len(sections) == len(titles)
        assert sum(len(widgets) for _, widgets in sections) == len(body["widgets"]) - len(titles)
        assert all(w["y"] >= 0 for _, widgets in sections for w in widgets)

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

    def texts(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, (list, dict)):
            for v in value.values() if isinstance(value, dict) else value:
                yield from texts(v)

    for name in build.DASHBOARDS:
        doc = json.loads((ROOT / build.OUT_DIR / f"{name}.json").read_text())
        assert [t for t in texts(doc) if build.redact(t) != t] == []

def test_docstring_examples(build):
    """
    The Examples in the script's docstrings hold (docs/ is not in the pytest testpaths, so they run here).
    """

    result = doctest.testmod(build)
    assert result.attempted > 0 and result.failed == 0
