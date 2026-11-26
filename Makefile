# Building Software Factories lab: single entry point. Run `make` to list targets.
# Protected: builds may not change this file.

.DEFAULT_GOAL := help
SHELL := /bin/bash

PY_BOOT ?= $(shell for p in python3.13 python3.12 python3.11 python3; do \
	command -v $$p >/dev/null 2>&1 && $$p -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null \
	&& { echo $$p; break; }; done)
VENV    := .venv
PY      := $(VENV)/bin/python
FACTORY := $(PY) -m factory

ISSUE ?=
STAGE ?=
issue_arg = $(if $(ISSUE),--issue $(ISSUE))

.PHONY: help setup setup-evidence test smoke clean status bmad-install generate serve venv \
	gitlab-up gitlab-down gitlab-token runner-register gitlab-project ci-image project-setup \
	intake intent-lint ticket ready tickets ci-lint trigger pipeline schedule stage specs-lint metrics failures

help: ## List targets
	@awk 'BEGIN {FS = ":.*## "} \
		/^##@/ {printf "\n\033[1m%s\033[0m\n", substr($$0, 5)} \
		/^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo

venv:
	@test -x $(PY) || { echo "No virtual environment: run 'make setup' first."; exit 1; }

##@ Environment

setup: ## Create .venv and install pinned requirements
	@test -n "$(PY_BOOT)" || { echo "Python 3.11+ not found (tried python3.13 .. python3)."; exit 1; }
	$(PY_BOOT) -m venv $(VENV)
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -r requirements.txt
	@$(PY) --version

setup-evidence: venv ## Install Playwright + Chromium to run the evidence stage locally
	$(PY) -m pip install -q -r requirements-evidence.txt
	$(PY) -m playwright install chromium

test: venv ## Unit tests: product, generator, factory with a fake GitLab API (no network, no agent)
	$(PY) -m pytest tests/unit tests/factory -q

smoke: ## Host smoke checks from smoke-checks.txt
	scripts/smoke-host.sh .

clean: ## Remove reports/, data/usage/, intake/, offline GitLab state
	rm -rf reports data/usage intake .adlc/offline

status: venv ## Agent mode, recording, GitLab target, prompts, CI jobs
	@$(FACTORY) status

bmad-install: ## Reinstall the pinned BMad skills (.claude/skills, .agents/skills) and _bmad/ (needs network)
	scripts/bmad-install.sh

generate: venv ## Generate 3 days of usage for 500 subscribers (seed 42) into data/usage/
	$(PY) -m generator --seed 42 --days 3

serve: venv generate ## Run the product's web view on http://127.0.0.1:8000/
	$(PY) -m product.web --port 8000 --data data/usage

##@ Local GitLab (optional; Docker Desktop with >= 8 GB RAM)

gitlab-up: ## Start GitLab CE + runner (local-gitlab/), wait until ready (first boot 3-10 min)
	local-gitlab/up.sh

gitlab-down: ## Stop local GitLab (keeps data; local-gitlab/down.sh --purge deletes it)
	local-gitlab/down.sh

gitlab-token: ## Create a root API token, write .adlc/local-gitlab.env
	local-gitlab/token.sh

runner-register: ## Register the docker-executor runner (image adlc-ci:local)
	local-gitlab/register-runner.sh

ci-image: ## Build the CI image adlc-ci:local from ci/Dockerfile
	ci/build-image.sh

gitlab-project: venv ## Create root/nimbus-factory (ADLC_PROJECT_NAME=...), push this checkout (REF=HEAD), then project-setup
	FORCE=$(FORCE) local-gitlab/project.sh . $(or $(REF),HEAD)
	@$(FACTORY) project-setup --ci-gitlab-url http://gitlab:8929 $(if $(FORCE),--force)

##@ Lab 01: Intake

intake: venv ## Interview with Mary (bmad-agent-analyst): intake/intent.md + interview.md
	@$(FACTORY) intake

intent-lint: venv ## Check intake/intent.md: sections, concrete values, no TODO
	@$(FACTORY) intent-lint

ticket: venv ## Create the GitLab issue from intake/intent.md with label adlc::draft
	@$(FACTORY) ticket

ready: venv ## The requester signs the issue (ISSUE=<iid>): adlc::draft -> adlc::ready
	@$(FACTORY) ready --issue $(ISSUE)

tickets: venv ## List issues by adlc:: label
	@$(FACTORY) tickets

##@ Lab 02: Pipeline

ci-lint: venv ## Validate .gitlab-ci.yml with the GitLab CI lint API
	@$(FACTORY) ci-lint

trigger: venv ## Run the pickup pipeline now for one issue (ISSUE=<iid>)
	@$(FACTORY) trigger --issue $(ISSUE)

pipeline: venv ## Status of the latest pipeline ([ISSUE=<iid>])
	@$(FACTORY) pipeline $(issue_arg)

schedule: venv ## Create the pickup pipeline schedule (every 10 minutes)
	@$(FACTORY) schedule

project-setup: venv ## Labels, protected branches (main, adlc/*), Developer factory token, variables (FORCE=1 overwrites), schedule
	@$(FACTORY) project-setup $(if $(CI_GITLAB_URL),--ci-gitlab-url $(CI_GITLAB_URL)) $(if $(FORCE),--force)

##@ Labs 03-06: one stage locally (the code CI runs; for debugging)

stage: venv ## Run one stage (STAGE=pickup|specs|plan|review|build|test|evidence|mr ISSUE=<iid>)
	@$(FACTORY) stage $(STAGE) $(issue_arg)

specs-lint: venv ## Lab 03: check adlc/<iid>/specs.md in this checkout (ISSUE=<iid>), as the specs job does
	@$(FACTORY) specs-lint $(issue_arg)

##@ Lab 06: Measure

metrics: venv ## reports/metrics.md: lead times, stage pass/fail, revise loops, blocked reasons, cost
	@$(FACTORY) metrics

failures: venv ## reports/failures.md: failed stage runs and rejections to classify
	@$(FACTORY) failures
