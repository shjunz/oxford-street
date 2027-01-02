# Makefile - Common project operations. Run `make help` to list them.

# Dependencies are declared in pyproject.toml and pinned in uv.lock; uv builds .venv from the lock
VENV   := .venv
BIN    := $(VENV)/bin

# C4 diagrams: Structurizr DSL -> PlantUML -> SVG. Tools are plain Java jars (no brew needed);
# `make diagram-tools` downloads pinned versions once into TOOLS.
ARCH  := docs/3_architecture/System_architecture
# Interfaces: the function catalogue and the sequence diagrams
API   := $(ARCH)/render/api
DATA  := docs/3_architecture/Data_architecture
TEST  := docs/3_architecture/Test_architecture
INFRA := docs/3_architecture/Infra_architecture
# I0 at the top, one folder per domain (I1_Network ... I7_Cost) with its own diagrams
INFRA_PUML = $(wildcard $(INFRA)/I*.puml $(INFRA)/I*_*/I*.puml)
PUML  := build/diagrams
TOOLS ?= $(HOME)/.local/share/oxs-diagram-tools
JAVA  ?= $(firstword $(wildcard /opt/homebrew/opt/openjdk/bin/java) java)
# Graphviz gives much better layouts; without it PlantUML falls back to its built-in Smetana engine
# (macOS 14 has no brew bottle: conda create -n diagrams -c conda-forge graphviz)
DOT   ?= $(firstword $(wildcard /opt/anaconda3/envs/diagrams/bin/dot $(shell command -v dot 2>/dev/null)))
LAYOUT := $(if $(DOT),-graphvizdot $(DOT),-Playout=smetana)
# Render scripts use only the standard library; uv supplies a real interpreter (python3 is the Store stub on Windows)
PY    := uv run --no-project python
# Static views, numbers only on their arrows: C1, the full C2, the C2 of each task workflow and every C3
# (shell globs: the files exist only once the recipe copied them)
STATIC_SVGS = $(ARCH)/C1-context.svg $(ARCH)/C2_Container/C2_Container_Dataflow.svg $(ARCH)/C2_Container/9_Workflows/*/*/C2_*.svg \
	$(ARCH)/C3_Component/*/C3-*.svg
STRUCTURIZR_VERSION := 2025.11.09
PLANTUML_VERSION    := 1.2025.10

# Images (AD-30, AD-31, AD-43): built and pushed from the Quant Developer's machine to the prod ECR
# The account is the one of the current AWS login, not written in the public repo (AD-42); it is
# looked up once, only by the targets that use ECR
AWS_REGION  ?= eu-west-2
AWS_ACCOUNT ?= $(shell aws sts get-caller-identity --region $(AWS_REGION) --query Account --output text)
ECR          = $(eval ECR := $(AWS_ACCOUNT).dkr.ecr.$(AWS_REGION).amazonaws.com)$(ECR)
ECR_LOGIN    = aws ecr get-login-password --region $(AWS_REGION) | docker login --username AWS --password-stdin $(ECR)
GIT_SHA     := $(shell git rev-parse HEAD)
OXS_IMAGE   := oxs
AGENT_IMAGE := oxs-agent
IB_GATEWAY_SOURCE  := ghcr.io/gnzsnz/ib-gateway
IB_GATEWAY_VERSION ?= $(shell $(PY) -c "import json; print(json.load(open('infra/cdk.json'))['context']['environments']['prod']['ib_gateway_version'])")
.PHONY: help install lock upgrade env clean clean-bronze diagram-tools diagrams diagrams-preview api-diagrams data-diagrams test-diagrams infra-resources infra-diagrams strategy-diagrams presentation audience-decks functional-requirements role-diagram data-map dashboard-examples dashboard-filters task-report-examples fund-scorecard-example docs-copy docs-copy-watch gitnexus agent-graph alert-preview image push-image ib-gateway-image

help:  ## List available commands
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-13s %s\n", $$1, $$2}'

install:  ## Build .venv with the exact versions in uv.lock (incl. live, research and agent extras)
	uv sync --locked --extra live --extra research --extra agent

lock:  ## Re-resolve uv.lock after editing pyproject.toml by hand
	uv lock

upgrade:  ## Upgrade every package to the newest allowed version and rewrite uv.lock
	uv lock --upgrade
	uv sync --locked --extra live

env:  ## Create .env from .env.example if it does not exist yet
	@if [ -f .env ]; then echo ".env already exists, left unchanged"; \
	else cp .env.example .env && echo "Created .env, fill in your IBKR paper account IDs"; fi

clean:  ## Remove the virtual environment and build artifacts
	rm -rf $(VENV) build dist src/*.egg-info
	find . -name __pycache__ -type d -prune -not -path "./$(VENV)/*" -exec rm -rf {} +

diagram-tools:  ## Download Structurizr CLI and PlantUML (pinned versions) into TOOLS, once per machine
	mkdir -p $(TOOLS)
	curl -fsSL -o $(TOOLS)/structurizr-cli.zip https://github.com/structurizr/cli/releases/download/v$(STRUCTURIZR_VERSION)/structurizr-cli.zip
	unzip -qo $(TOOLS)/structurizr-cli.zip -d $(TOOLS)/structurizr-cli
	curl -fsSL -o $(TOOLS)/plantuml.jar https://github.com/plantuml/plantuml/releases/download/v$(PLANTUML_VERSION)/plantuml-$(PLANTUML_VERSION).jar

diagrams:  ## Render docs/3_architecture/System_architecture/render/workspace.dsl to the SVGs in docs/3_architecture/System_architecture/
	# Every document, diagram and code file must use the step numbers of workflow_registry.md
	$(PY) $(ARCH)/render/steps.py .
	# Every C3 component has one business owner; writes the owner table of each module README
	$(PY) $(ARCH)/render/owners.py .
	mkdir -p $(PUML)
	# Old outputs first, so a renamed or removed view is not copied back into its old folder
	rm -f $(PUML)/structurizr-*.puml $(PUML)/structurizr-*.svg $(PUML)/code-*.puml $(PUML)/code-*.svg
	PATH="$(dir $(JAVA)):$$PATH" bash $(TOOLS)/structurizr-cli/structurizr.sh export \
		-workspace $(ARCH)/render/workspace.dsl -format plantuml/structurizr -output $(PUML)
	# Static views keep a short label on each arrow; dynamic and deployment views show the step number, its text in a key table
	$(PY) $(ARCH)/render/compact-labels.py $$(ls $(PUML)/structurizr-*.puml | grep -v -- '-key.puml')
	# Same text colours as the D4 and I diagrams: AWS service, AWS resource type, our task, our AWS resource name
	$(PY) $(ARCH)/render/text-colors.py c4 $$(ls $(PUML)/structurizr-*.puml | grep -v -- '-key.puml')
	# C4 code views (one per C3 container) are drawn from the .py files, not from workspace.dsl
	$(PY) $(ARCH)/render/code-diagrams.py . $(PUML)
	$(JAVA) -Djava.awt.headless=true -jar $(TOOLS)/plantuml.jar -tsvg -charset UTF-8 $(LAYOUT) \
		$$(ls $(PUML)/structurizr-*.puml | grep -v -- '-key.puml') $(PUML)/code-*.puml
	# Each view goes in the folder render/place.py names: C1 in docs/3_architecture/System_architecture/, the full C2 in C2_Container/, each task
	# workflow with its own C2 in C2_Container/9_Workflows/<group>/<scene folder>/, each C3 in C3_Component/<container>/, the C4s in C4_Code/
	for f in $(PUML)/structurizr-*.svg $(PUML)/code-*.svg; do \
		n=$$(basename $$f .svg); case $$n in *-key) continue;; esac; \
		v=$${n#structurizr-}; v=$${v#code-}; \
		d=$$($(PY) $(ARCH)/render/place.py $$v) || exit 1; d=$(ARCH)/$$d.svg; \
		mkdir -p $$(dirname $$d); cp $$f $$d; \
		if grep -q 'layout-elk.puml' $(PUML)/$$n.puml; then \
			$(PY) $(ARCH)/render/fix-elk-arrowheads.py $$d; fi; \
	done
	# What each workflow does and in which order they run: hand-written, not a view of workspace.dsl
	$(JAVA) -Djava.awt.headless=true -jar $(TOOLS)/plantuml.jar -tsvg -charset UTF-8 $(LAYOUT) \
		-o ../C2_Container/9_Workflows $(ARCH)/render/workflow-overview.puml
	# Static views: key table to the right (last: the scripts above need the original coordinates)
	$(PY) $(ARCH)/render/side-by-side.py $(STATIC_SVGS)
	# Static views: arrow numbers at their natural width, so "13" does not read as "1 3"
	$(PY) $(ARCH)/render/svg-numbers.py $(STATIC_SVGS)

diagrams-preview: diagrams  ## Also render PNGs into build/diagrams/ for reviewing layouts
	$(JAVA) -Djava.awt.headless=true -jar $(TOOLS)/plantuml.jar -tpng -charset UTF-8 $(LAYOUT) \
		$$(ls $(PUML)/structurizr-*.puml | grep -v -- '-key.puml') $(PUML)/code-*.puml

api-diagrams:  ## Check the API diagrams against the code, write internal-functions.md and interface-catalogue.md in docs/3_architecture/System_architecture/render/api/, draw the C3 ones from the code, render them with its diagrams/ and place the SVGs in docs/3_architecture/System_architecture/
	$(PY) $(ARCH)/render/steps.py .
	$(PY) $(API)/catalogue.py .
	$(PY) $(API)/interfaces.py .
	mkdir -p $(PUML)/api
	# The C3 diagrams API-<container> are drawn from the code, the others are written by hand in diagrams/
	$(PY) $(API)/components.py . $(PUML)/api-src
	$(JAVA) -Djava.awt.headless=true -jar $(TOOLS)/plantuml.jar -tsvg -charset UTF-8 $(LAYOUT) \
		-o $(CURDIR)/$(PUML)/api $(API)/diagrams/*.puml $(PUML)/api-src/*.puml
	$(PY) $(API)/place-svgs.py . $(PUML)/api $(PUML)/api-src

data-diagrams:  ## Render the PlantUML data diagrams in docs/3_architecture/Data_architecture/D*/ (D1-D4) to SVG
	$(PY) $(ARCH)/render/steps.py .
	$(JAVA) -Djava.awt.headless=true -jar $(TOOLS)/plantuml.jar -tsvg -charset UTF-8 $(LAYOUT) \
		$(wildcard $(DATA)/D*/*.puml)
	$(MAKE) data-map

test-diagrams:  ## Count the tests, render the test diagrams T0-T3 in docs/3_architecture/Test_architecture/T*/ to SVG and write the table of what is not tested
	uv run --no-sync python $(TEST)/render/test-diagrams.py .
	$(JAVA) -Djava.awt.headless=true -jar $(TOOLS)/plantuml.jar -tsvg -charset UTF-8 $(LAYOUT) \
		$(TEST)/T0_overview/*.puml $(TEST)/T1_end_to_end/*.puml $(TEST)/T2_integration/*.puml $(TEST)/T3_unit/*.puml

strategy-diagrams:  ## Draw 1-daily-schedule.svg, 2-run-duration.svg in docs/4_Deployed_Schedule/{Strategy,Agent}/ for every deployed strategy and News schedule from AWS (ENV=prod, DAYS=10; needs an AWS login)
	$(PY) docs/4_Deployed_Schedule/render/deployed-strategy.py . --env $(or $(ENV),prod) --days $(or $(DAYS),10)

presentation:  ## Only when asked for: write the four decks docs/7_presentation/{oxs-architecture,core-entity,functional-requirements,roadmap}_<date>.pdf; a deck whose content changed moves its old version to archive/ (PREVIEW=1 also writes PNGs to the .preview/ folders)
	MPLCONFIGDIR=$(CURDIR)/docs/render/presentation/.mplconfig $(PY) docs/render/presentation/build.py . $(if $(PREVIEW),--preview docs/render/presentation/.preview)
	MPLCONFIGDIR=$(CURDIR)/docs/render/presentation/.mplconfig $(PY) docs/render/presentation/core_entity.py . $(if $(PREVIEW),--preview docs/render/presentation/.preview/core-entity)
	MPLCONFIGDIR=$(CURDIR)/docs/1_Functional_requirements/render/.mplconfig $(PY) docs/1_Functional_requirements/render/build.py . --decks $(if $(PREVIEW),--preview docs/1_Functional_requirements/render/.preview)

audience-decks:  ## Only when asked for: write docs/7_presentation/getting-started_<date>.pdf (how zsj and gzh use the repository) and, on the machine that has its script, the git-ignored founder-decisions_<date>.pdf; a changed deck moves its old version to archive/ (PREVIEW=1 also writes PNGs)
	for deck in getting_started founder_decisions; do \
		if [ -f docs/render/presentation/$$deck.py ]; then \
			MPLCONFIGDIR=$(CURDIR)/docs/render/presentation/.mplconfig $(PY) docs/render/presentation/$$deck.py . $(if $(PREVIEW),--preview docs/render/presentation/.preview) || exit 1; \
		fi; \
	done

functional-requirements:  ## Validate docs/1_Functional_requirements/requirements.yaml, then write its F1 and F2 SVGs and the role diagrams, not the decks (PREVIEW=1 also writes PNGs to its render/.preview/)
	MPLCONFIGDIR=$(CURDIR)/docs/1_Functional_requirements/render/.mplconfig $(PY) docs/1_Functional_requirements/render/build.py . $(if $(PREVIEW),--preview docs/1_Functional_requirements/render/.preview)
	$(MAKE) role-diagram

role-diagram:  ## Write docs/5_CICD/<role>/{code,data}.svg (which code files the role may change and whom to contact, which data it looks at) and ci-cd-overview.svg; check docs/8_Project_Management/, write its to-do tables and contribution-overview.svg (who did each stage of each requirement)
	MPLCONFIGDIR=$(CURDIR)/docs/1_Functional_requirements/render/.mplconfig $(PY) docs/5_CICD/render/role-map.py .
	MPLCONFIGDIR=$(CURDIR)/docs/1_Functional_requirements/render/.mplconfig $(PY) docs/5_CICD/render/role-data.py .
	MPLCONFIGDIR=$(CURDIR)/docs/1_Functional_requirements/render/.mplconfig $(PY) docs/5_CICD/render/ci-cd.py .
	MPLCONFIGDIR=$(CURDIR)/docs/1_Functional_requirements/render/.mplconfig $(PY) docs/8_Project_Management/render/contribution.py .

data-map:  ## Write docs/2_Core_Entity/Data_Entity/{R1-R2-domains-entities,R3-datasets,R6-traceability}.svg from data_registry.md and data-location.csv from the D1 and D3.1 diagrams (data-diagrams runs it too)
	MPLCONFIGDIR=$(CURDIR)/docs/1_Functional_requirements/render/.mplconfig $(PY) docs/2_Core_Entity/Data_Entity/render/data-map.py .

dashboard-examples:  ## Write docs/6_fund_record/infra/OXS-Infra.{json,pdf} and fund/fund_example/S01_futures_momentum/aws_dashboard/OXS-Strategy.{json,pdf} from the dashboards in prod (needs an AWS login; FROM_JSON=1 redraws the PDFs only, PREVIEW=1 also writes PNGs to its .preview/)
	MPLCONFIGDIR=$(CURDIR)/docs/render/dashboard_example/.mplconfig $(PY) docs/render/dashboard_example/build.py . $(if $(FROM_JSON),--from-json) $(if $(PREVIEW),--preview docs/render/dashboard_example/.preview)

task-report-examples:  ## Replay strategy_example on data/gold and write the backtest, daily-sim and live samples in docs/6_fund_record/fund/fund_example/S01_futures_momentum/{backtest,daily_sim,live}_report/ (offline, about 30 s)
	uv run --no-sync python docs/render/task_report_example/build.py .

fund-scorecard-example:  ## Write the scorecard and the two statements of the example fund in docs/6_fund_record/fund/fund_example/{raise,Investor}_report/ (offline, needs MES in data/gold)
	uv run --no-sync python docs/render/fund_scorecard_example/build.py .

docs-copy:  ## Copy every hand-written file in docs/ (no SVG, script, README or other generated file) flat into docs/copy/ (git-ignored)
	$(PY) docs/render/copy-sources.py .

docs-copy-watch:  ## Keep docs/copy/ in sync with docs/, checking every second until Ctrl-C
	$(PY) docs/render/copy-sources.py . --watch

agent-graph:  ## Draw the LangGraph graph of oxs.agent_hypothesis as src/oxs/agent_hypothesis/agent-graph.svg (needs the agent extra)
	mkdir -p $(PUML)
	PYTHONPATH=src uv run --no-sync python $(ARCH)/render/agent-graph.py $(PUML)/agent-graph.puml
	$(JAVA) -Djava.awt.headless=true -jar $(TOOLS)/plantuml.jar -tsvg -charset UTF-8 $(LAYOUT) $(PUML)/agent-graph.puml
	cp $(PUML)/agent-graph.svg src/oxs/agent_hypothesis/agent-graph.svg

gitnexus:  ## Rebuild the GitNexus code graph in .gitnexus/ (git-ignored) and its block in CLAUDE.md / AGENTS.md
	gitnexus analyze

image:  ## Build the images oxs and oxs-agent (linux/arm64), tagged with the current commit; needs a clean working tree
	@git diff --quiet HEAD -- || (echo "commit first: the image tag and OXS_GIT_SHA are the git sha (AD-31)"; exit 1)
	# No provenance / SBOM attestations: one manifest per push, so the ECR lifecycle rule counts versions (AD-31)
	docker buildx build --platform linux/arm64 --provenance=false --sbom=false --build-arg OXS_GIT_SHA=$(GIT_SHA) \
		-t $(OXS_IMAGE):$(GIT_SHA) --load .
	docker buildx build --platform linux/arm64 --provenance=false --sbom=false --build-arg OXS_GIT_SHA=$(GIT_SHA) \
		--build-arg OXS_EXTRAS="--extra aws --extra agent" -t $(AGENT_IMAGE):$(GIT_SHA) --load .

push-image: image  ## Push the images oxs and oxs-agent to ECR (prod account, eu-west-2)
	$(ECR_LOGIN)
	docker tag $(OXS_IMAGE):$(GIT_SHA) $(ECR)/$(OXS_IMAGE):$(GIT_SHA)
	docker push $(ECR)/$(OXS_IMAGE):$(GIT_SHA)
	docker tag $(AGENT_IMAGE):$(GIT_SHA) $(ECR)/$(AGENT_IMAGE):$(GIT_SHA)
	docker push $(ECR)/$(AGENT_IMAGE):$(GIT_SHA)

ib-gateway-image:  ## Copy gnzsnz/ib-gateway:$(IB_GATEWAY_VERSION) (linux/amd64) to ECR and print its digest for cdk.json
	$(ECR_LOGIN)
	docker pull --platform linux/amd64 $(IB_GATEWAY_SOURCE):$(IB_GATEWAY_VERSION)
	docker tag $(IB_GATEWAY_SOURCE):$(IB_GATEWAY_VERSION) $(ECR)/ib-gateway:$(IB_GATEWAY_VERSION)
	docker push $(ECR)/ib-gateway:$(IB_GATEWAY_VERSION)
	@echo "put this in infra/cdk.json ib_gateway_digest:"
	@aws ecr describe-images --region $(AWS_REGION) --repository-name ib-gateway \
		--image-ids imageTag=$(IB_GATEWAY_VERSION) --query 'imageDetails[0].imageDigest' --output text

alert-preview:  ## Print every alert e-mail with a sample ECS event; EVENT=file.json for a saved one
	$(PY) infra/alert_messages.py $(EVENT)

infra-resources:  ## Run cdk synth and write the resource table of each domain README in docs/3_architecture/Infra_architecture/ (account settings as for cdk deploy, AD-42)
	cd infra && npx aws-cdk synth -c env=prod --quiet > /dev/null
	$(PY) $(INFRA)/render/resources.py .

dashboard-filters: infra-resources  ## Write docs/6_fund_record/infra/OXS-Infra-filters.svg and fund/OXS-Strategy-filters.svg: what each filter of the two dashboards shows (infra-diagrams runs it too)
	$(PY) docs/render/dashboard_filters/build.py

infra-diagrams: infra-resources dashboard-filters  ## Render the infra diagrams (I0 AWS overview, I1-I7 and their detail diagrams) to SVG, after the resource tables
	$(PY) $(ARCH)/render/steps.py .
	$(JAVA) -Djava.awt.headless=true -jar $(TOOLS)/plantuml.jar -tsvg -charset UTF-8 $(LAYOUT) $(INFRA_PUML)
	# Key table to the right of the diagram or above it, whichever is closer to a 16:9 page; arrow numbers at their natural width
	$(PY) $(ARCH)/render/side-by-side.py --auto $(INFRA_PUML:.puml=.svg)
	$(PY) $(ARCH)/render/svg-numbers.py $(INFRA_PUML:.puml=.svg)

clean-bronze:  ## Delete all downloaded data in data/bronze
	@read -p "Delete everything in data/bronze? [y/N] " ans && [ "$$ans" = y ]
	find data/bronze -mindepth 1 -maxdepth 1 -exec rm -rf {} +
