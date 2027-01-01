# Dockerfile - Images oxs (ECS tasks oxs-live, oxs-data-update) and oxs-agent (oxs-research, AD-67).
#
# Build both with `make image` (linux/arm64, for Graviton Fargate, AD-2): the tag and OXS_GIT_SHA are
# the current commit (AD-31), and OXS_EXTRAS the dependencies, the only difference between the two. The task definition gives the command, e.g.
#     python -m oxs.live rebalance strategy_example --submit
#     python -m oxs.etl.workflow.workflow_md --account STRATEGY_EXAMPLE
#
# The code runs from /app/src with the repo layout (strategy/, accounts/ and data/ next to src/), as on
# the Quant Developer's machine: oxs.etl.paths finds data/ and strategy/ from the source files, and
# oxs.runtime.task puts the account folders (account fence, lock) in accounts/.

# Python and uv, pinned
FROM ghcr.io/astral-sh/uv:0.11.17-python3.12-trixie-slim

# uv: use the image's Python (pyproject.toml asks for a uv-managed one on our machines)
ENV UV_PYTHON_PREFERENCE=only-system \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# Dependencies first, from uv.lock only, so a code change does not reinstall them. Only what the tasks
# import: no research extra (scipy, statsmodels, numba). uv's download cache is a build cache mount,
# so it is not left in the image
COPY pyproject.toml uv.lock ./
ARG OXS_EXTRAS="--extra live --extra aws"
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev $OXS_EXTRAS --no-install-project

# Code and strategy configs; records/ in the image are replaced by the S3 version at task start (step TK5)
COPY src ./src
COPY strategy ./strategy
# D3 schemas: src/oxs/agent_hypothesis checks the LLM answers and its records against them
COPY docs/3_architecture/Data_architecture/D3_physical/schemas ./docs/3_architecture/Data_architecture/D3_physical/schemas

# Non-root user; data/, strategy/ and accounts/ are written during a run and emptied when the task ends
# (tests/3_unit_test/runtime/test_task.py checks every folder oxs.runtime.task writes is here).
# COPY keeps the file modes of the build machine, so src/ and docs/ are made readable for every user
RUN useradd --create-home --uid 1000 oxs && mkdir -p data accounts && chown -R oxs:oxs data strategy accounts \
    && chmod -R a+rX src docs
USER oxs

# Commit of this image, written into every audit log (oxs.runtime.storage)
ARG OXS_GIT_SHA
RUN test -n "$OXS_GIT_SHA" || (echo "build with --build-arg OXS_GIT_SHA=<commit>" && exit 1)
ENV OXS_GIT_SHA=$OXS_GIT_SHA \
    PATH=/app/.venv/bin:$PATH \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    MPLBACKEND=Agg
