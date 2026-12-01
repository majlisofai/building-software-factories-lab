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
	ci-image project-setup intake intent-lint ticket ready tickets actions-lint trigger runs \
	stage specs-lint metrics failures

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

setup-evidence: venv ## Install Playwright and Chromium for local evidence runs
	$(PY) -m pip install -q -r requirements-evidence.txt
	$(PY) -m playwright install chromium

test: venv ## Product, generator, and factory tests against the GitHub fake
	$(PY) -m pytest tests/unit tests/factory -q

smoke: ## Host smoke checks from smoke-checks.txt
	scripts/smoke-host.sh .

clean: ## Remove generated reports, usage data, intake files, and offline GitHub state
	rm -rf reports data/usage intake .adlc/offline

status: venv ## Agent mode, GitHub target, recording, prompts, and workflows
	@$(FACTORY) status

bmad-install: ## Reinstall pinned BMad skills and _bmad/ (needs network)
	scripts/bmad-install.sh

generate: venv ## Generate three days of sample usage (seed 42)
	$(PY) -m generator --seed 42 --days 3

serve: venv generate ## Run the product web view on http://127.0.0.1:8000/
	$(PY) -m product.web --port 8000 --data data/usage

ci-image: ## Build the Actions image locally (ADLC_IMAGE overrides the tag)
	ci/build-image.sh

##@ Lab 01: Intake

intake: venv ## Interview with Mary: writes intake/intent.md and interview.md
	@$(FACTORY) intake

intent-lint: venv ## Check intake/intent.md
	@$(FACTORY) intent-lint

ticket: venv ## Create a GitHub issue from intent.md with label adlc::draft
	@$(FACTORY) ticket

ready: venv ## Sign an issue (ISSUE=<number>): adlc::draft -> adlc::ready
	@$(FACTORY) ready --issue $(ISSUE)

tickets: venv ## List issues by adlc:: label
	@$(FACTORY) tickets

##@ Lab 02: GitHub Actions

actions-lint: venv ## Parse every workflow under .github/workflows/
	@$(FACTORY) actions-lint

trigger: venv ## Dispatch pickup for one ready issue (ISSUE=<number>)
	@$(FACTORY) trigger --issue $(ISSUE)

runs: venv ## Show the latest Actions run ([ISSUE=<number>])
	@$(FACTORY) runs $(issue_arg)

project-setup: venv ## Create labels, default-branch protection, and Actions variables
	@$(FACTORY) project-setup $(if $(FORCE),--force)

##@ Labs 03-06: local stage debugging

stage: venv ## Run STAGE=pickup|specs|plan|review|build|test|evidence|pr for ISSUE=<number>
	@$(FACTORY) stage $(STAGE) $(issue_arg)

specs-lint: venv ## Check adlc/<number>/specs.md (ISSUE=<number>)
	@$(FACTORY) specs-lint $(issue_arg)

##@ Lab 06: Measure

metrics: venv ## Write reports/metrics.md
	@$(FACTORY) metrics

failures: venv ## Write reports/failures.md
	@$(FACTORY) failures
