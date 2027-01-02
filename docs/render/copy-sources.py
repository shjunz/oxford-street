"""
copy-sources.py - Keep docs/copy/ a flat copy of every hand-written file in docs/, without the generated ones.

docs/copy/ has no subfolders, so the whole folder can be dropped into a chat at once, and is git-ignored.
Each file is named after its path in docs/ with "__" between the folders, e.g.
2_Core_Entity/Data_Entity/data-dictionary.csv -> 2_Core_Entity__Data_Entity__data-dictionary.csv.

Every file keeps its own format. A file is left out if a make command writes it (every .svg, the .puml in
docs/3_architecture/Test_architecture/ written by test-diagrams.py, the run-timeline.json written by deployed-strategy.py), if
it is a report output or presentation (.pdf), a slide deck (.pptx), a Python script (.py: render scripts, provider checks
and the presentation generator), a README.md other than the one of 2_Core_Entity/, a .csv other than the
classification tables of 2_Core_Entity/ (KEEP_CSV_NAMES; report examples, provider checks),
the fund folders (PRIVATE_DIRS), the presentation previews (.preview/) or a cache (__pycache__/, .mplconfig/, .pyc, .DS_Store). Anything else in docs/copy/ is removed.

Run once by `make docs-copy`, or keep running by `make docs-copy-watch` (checks every second):

    uv run --no-project python docs/render/copy-sources.py <repo root>
    uv run --no-project python docs/render/copy-sources.py <repo root> --watch [--interval 1]
"""

# %%
# Imports
import argparse
import shutil
import sys
import time
from pathlib import Path

# %%
# Constants

# Source and copy folders, relative to the repository root
DOCS_DIR = Path("docs")
COPY_DIR = DOCS_DIR / "copy"

# Folders skipped anywhere under docs/
SKIP_DIRS = {"__pycache__", ".mplconfig", ".preview"}

# Files skipped anywhere under docs/: by suffix and by name
SKIP_SUFFIXES = {".svg", ".pdf", ".py", ".pyc", ".pptx"}
SKIP_NAMES = {".DS_Store", "run-timeline.json", "internal-functions.md", "interface-catalogue.md", "README.md"}

# The only .csv files copied: the classification tables of 2_Core_Entity/
KEEP_CSV_NAMES = {"data-dictionary.csv", "roles.csv", "role-data.csv"}

# Folders, relative to docs/, never copied: the names and money of the investors of a real fund are there
PRIVATE_DIRS = [Path("6_fund_record/fund")]

# Files, relative to docs/, copied although their name is skipped above
KEEP_FILES = {Path("2_Core_Entity/README.md")}

# Folders, relative to docs/, whose .puml files are generated (test-diagrams.py)
GENERATED_PUML_DIRS = [Path("3_architecture/Test_architecture")]

# Text between folder names in a copy's file name
SEPARATOR = "__"


# %%
# Source Files

# True if a file under docs/ is written by hand, not generated or cache
def _is_source(rel):
    if any(part in SKIP_DIRS for part in rel.parts) or any(rel.is_relative_to(d) for d in PRIVATE_DIRS):
        return False
    if rel in KEEP_FILES:
        return True
    if rel.suffix in SKIP_SUFFIXES or rel.name in SKIP_NAMES:
        return False
    if rel.suffix == ".csv" and rel.name not in KEEP_CSV_NAMES:
        return False
    if rel.suffix == ".puml" and any(rel.is_relative_to(d) for d in GENERATED_PUML_DIRS):
        return False
    return True


# File name of the copy of a file under docs/
def flat_name(rel):
    """
    File name in docs/copy/ for a file under docs/.

    Parameters
    ----------
    rel : Path
        File path relative to docs/.

    Returns
    -------
    name : str
        The path with SEPARATOR between the folders.
    """
    return SEPARATOR.join(rel.parts)


# Every hand-written file in docs/, keyed by the name of its copy
def list_sources(root):
    """
    Hand-written files in docs/, without docs/copy/ itself.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    sources : dict of str to Path
        File path relative to docs/ per file name in docs/copy/.

    Raises
    ------
    ValueError
        If two files under docs/ get the same name in docs/copy/.
    """
    docs = root / DOCS_DIR
    copy = root / COPY_DIR
    sources = {}
    for path in sorted(docs.rglob("*")):
        if not path.is_file() or path.is_relative_to(copy):
            continue
        rel = path.relative_to(docs)
        if not _is_source(rel):
            continue
        name = flat_name(rel)
        if name in sources:
            raise ValueError(f"{sources[name]} and {rel} both copy to {name}")
        sources[name] = rel
    return sources


# %%
# Sync

# True if the copy is missing or differs in size or modification time from its source
def _is_stale(src, dst):
    if not dst.exists():
        return True
    src_stat, dst_stat = src.stat(), dst.stat()
    return src_stat.st_size != dst_stat.st_size or src_stat.st_mtime_ns != dst_stat.st_mtime_ns


# One pass: copy new and changed files, remove everything else in docs/copy/
def sync(root):
    """
    Bring docs/copy/ up to date with docs/ once.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    changes : list of str
        One line per file copied or removed, e.g. "copied 2_Core_Entity__registry.md".
    """
    docs = root / DOCS_DIR
    copy = root / COPY_DIR
    sources = list_sources(root)
    copy.mkdir(parents=True, exist_ok=True)
    changes = []

    # Copy new and changed files, keeping the modification time so the next check can compare it
    for name, rel in sources.items():
        src, dst = docs / rel, copy / name
        if _is_stale(src, dst):
            shutil.copy2(src, dst)
            changes.append(f"copied {name}")

    # Remove files whose source is gone, then subfolders, so the folder stays flat
    for path in sorted(copy.rglob("*"), reverse=True):
        rel = path.relative_to(copy)
        if path.is_file() and (len(rel.parts) > 1 or rel.name not in sources):
            path.unlink()
            changes.append(f"removed {rel}")
        elif path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    return changes


# %%
# Command Line
def main():
    parser = argparse.ArgumentParser(description="Copy the hand-written files in docs/ flat into docs/copy/.")
    parser.add_argument("root", type=Path, help="repository root")
    parser.add_argument("--watch", action="store_true", help="keep running and sync on every change")
    parser.add_argument("--interval", type=float, default=1.0, help="seconds between checks with --watch")
    args = parser.parse_args()
    root = args.root.resolve()

    changes = sync(root)
    print(f"docs/copy: {len(list_sources(root))} files, {len(changes)} changed")
    if not args.watch:
        return

    # Check again every interval until stopped with Ctrl-C
    print(f"watching docs/ every {args.interval:g}s, Ctrl-C to stop")
    try:
        while True:
            time.sleep(args.interval)
            for line in sync(root):
                print(f"{time.strftime('%H:%M:%S')} {line}", flush=True)
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
