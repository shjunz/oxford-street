"""
schema_check.py - Check JSON documents against the schemas in
docs/3_architecture/Data_architecture/D3_physical/schemas.
"""

# %%
# Imports
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

# %%
# Constants

# Repository root and schema folder
ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "docs" / "3_architecture" / "Data_architecture" / "D3_physical" / "schemas"

# %%
# Schema errors
def schema_errors(name, document):
    """
    Errors of a JSON document against one schema, with date and date-time
    formats checked.

    Parameters
    ----------
    name : str
        Schema name, e.g. 'run-record' for run-record.schema.json.
    document : dict
        Parsed JSON document.

    Returns
    -------
    errors : list of str
        One '<field path>: <message>' per error. Empty if the document matches.
    """

    schema = json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())

    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
            for e in validator.iter_errors(document)]
