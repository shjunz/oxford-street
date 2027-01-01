"""
test_role_scope.py - Unit tests of .github/scripts/role_scope.py: who owns the files of this repo, and the status a pull
request gets.
"""

# %%
# Imports
import importlib.util
import json
from pathlib import Path

import pytest

# %%
# Helpers

SCRIPT = Path(__file__).resolve().parents[3] / ".github/scripts/role_scope.py"
RISK_FILE = "src/oxs/risk/pre_trade/order_limits.py"


@pytest.fixture
def role_scope():
    """
    The script as a module; .github/scripts is not a package.
    """
    spec = importlib.util.spec_from_file_location("role_scope", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def run(role_scope, monkeypatch, tmp_path):
    """
    Run main() on a pull request of the user of Researcher & PM, with GitHub replaced; returns the status it wrote.
    """
    author = role_scope.read_roles(role_scope.ROOT)["ResearcherPM"]["GitHub 用户名"]
    event = tmp_path / "event.json"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)

    # Run the check on a pull request and return the status it sends
    def _run(files, reviews=(), changed_files=None):
        event.write_text(json.dumps({"pull_request": {"number": 7, "head": {"sha": "new"}, "user": {"login": author},
                                                      "changed_files": changed_files or len(files)}}))
        sent = {}
        monkeypatch.setattr(role_scope, "pages", lambda path: list(files if path.endswith("/files") else reviews))
        monkeypatch.setattr(role_scope, "request", lambda path, body=None: sent.update(path=path, **body))
        assert role_scope.main() == 0
        return sent
    return _run


# %%
# Registries of the Repo

def test_every_owned_file_of_the_repo_has_a_role(role_scope):
    """
    Every owner named in the C3 diagram is a role of roles.csv or TBD; a strategy
    file has an owner too.
    """

    owners, roles = role_scope.read_owners(role_scope.ROOT), role_scope.read_roles(role_scope.ROOT)
    assert owners[RISK_FILE] == "RiskTrader"
    assert role_scope.roles_of("strategy/strategy_example/config.yaml", owners, roles)
    assert set(owners.values()) <= set(roles) | {"TBD"}


# %%
# Status of a Pull Request

def test_own_files_pass(run):
    """
    A pull request that only changes the author's own files and free documents gets
    a success status on its last commit.
    """

    status = run([{"filename": "src/oxs/research/factor/operators.py"}, {"filename": "docs/README.md"}])
    assert (status["path"], status["state"], status["context"]) == ("repos/owner/repo/statuses/new", "success", "role-scope")


def test_file_of_another_role_is_blocked(run):
    """
    A file of another role gives a failure status that names the role.
    """

    status = run([{"filename": RISK_FILE}])
    assert status["state"] == "failure"
    assert "Risk" in status["description"]


def test_moving_a_file_away_needs_its_role(run):
    """
    Renaming a file counts as changing it at its old path.
    """

    assert run([{"filename": "docs/x.md", "previous_filename": RISK_FILE}])["state"] == "failure"


def test_approval_of_the_owner_counts_for_the_last_commit_only(run, role_scope):
    """
    The owner's approval passes the check; an approval of an earlier commit does
    not.
    """

    ops = role_scope.read_roles(role_scope.ROOT)["Ops"]["GitHub 用户名"]
    review = {"user": {"login": ops}, "state": "APPROVED", "commit_id": "new"}
    assert run([{"filename": "infra/app.py"}], [review])["state"] == "success"
    assert run([{"filename": "infra/app.py"}], [{**review, "commit_id": "old"}])["state"] == "failure"


def test_incomplete_file_list_is_blocked(run):
    """
    Fewer files listed than the pull request changed gives a failure status.
    """

    assert run([{"filename": "README.md"}], changed_files=2)["state"] == "failure"
