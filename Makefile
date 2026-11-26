# Building Software Factories lab: single entry point. Run `make` to list targets.
# Protected: agents may not change this file.

.DEFAULT_GOAL := help
SHELL := /bin/bash

PY_BOOT ?= $(shell for p in python3.13 python3.12 python3.11 python3; do \
	command -v $$p >/dev/null 2>&1 && $$p -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null \
	&& { echo $$p; break; }; done)
VENV   := .venv
PY     := $(VENV)/bin/python
FORGE  := $(PY) -m forge

RUN    ?=
TASK   ?=
TASKS  ?=
SPEC   ?=
# AGENT only from the command line: some tools export AGENT=1 into the shell environment.
# Use FORGE_AGENT for a shell-wide default.
ifneq ($(origin AGENT),command line)
AGENT :=
endif
run_arg   = $(if $(RUN),--run $(RUN))
agent_arg = $(if $(AGENT),--agent "$(AGENT)")

.PHONY: help setup up down clean status urls test smoke generate venv \
	demo report ledger spec-lint acceptance plan context-check \
	run run-parallel worktrees transcript prune gate gate-all gates \
	ci pr-report merge metrics failures holdout rerun

help: ## List targets
	@awk 'BEGIN {FS = ":.*## "} \
		/^##@/ {printf "\n\033[1m%s\033[0m\n", substr($$0, 5)} \
		/^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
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

up: venv generate ## No services to start: generate data, check the environment, print paths
	@$(FORGE) check-env
	@$(FORGE) urls

down: ## No services to stop (kept for the common command contract)
	@echo "Nothing to stop: this lab runs no services."

clean: ## Remove .forge/ (worktrees, ledger, transcripts), reports/ and data/usage/
	@if [ -d .forge/worktrees ]; then for w in .forge/worktrees/*/; do \
		[ -d "$$w" ] && git worktree remove --force "$$w"; done; fi; true
	git worktree prune
	rm -rf .forge reports data/usage

status: venv ## Show branch, agent, data, runs, and spec status
	@$(FORGE) status

urls: venv ## Print report, ledger, metrics, and transcript paths
	@$(FORGE) urls

test: venv ## Unit tests (no network, no agent)
	$(PY) -m pytest tests/unit tests/factory -q

smoke: ## Host smoke checks from smoke-checks.txt
	scripts/smoke-host.sh .

generate: venv ## Generate 3 days of usage for 500 subscribers (seed 42) into data/usage/
	$(PY) -m generator --seed 42 --days 3

##@ Lab 01: Factory floor

demo: venv ## Run FEAT-101-T1 with every replay candidate and gate each one
	@$(FORGE) demo

report: venv ## Print a gate report (RUN=<run_id>, default last run)
	@$(FORGE) report $(run_arg)

ledger: venv ## List runs in .forge/runs.jsonl
	@$(FORGE) ledger

##@ Lab 02: Spec and context

spec-lint: venv ## Lint a spec (SPEC=FEAT-102; all specs when empty)
	@$(FORGE) spec-lint $(if $(SPEC),--spec $(SPEC))

acceptance: venv ## Run a spec's protected acceptance tests on main (SPEC=FEAT-102)
	@$(FORGE) acceptance --spec $(SPEC)

plan: venv ## Write tasks/<spec>-T*.md from the spec's Tasks section (SPEC=FEAT-102)
	@$(FORGE) plan --spec $(SPEC)

context-check: venv ## Check AGENTS.md has the required sections
	@$(FORGE) context-check

##@ Lab 03: Agent workers

run: venv ## Run one task in a new worktree and gate it (TASK=FEAT-102-T1 [AGENT=replay:good])
	@$(FORGE) run --task $(TASK) $(agent_arg)

run-parallel: venv ## Run tasks in parallel worktrees (TASKS="FEAT-102-T1 FEAT-102-T2" [AGENT=...])
	@$(FORGE) run-parallel --tasks "$(TASKS)" $(agent_arg)

worktrees: venv ## List run worktrees
	@$(FORGE) worktrees

transcript: venv ## Print a run's agent transcript (RUN=<run_id>, default last run)
	@$(FORGE) transcript $(run_arg)

prune: venv ## Remove run worktrees and branches of rejected runs
	@$(FORGE) prune

##@ Lab 04: Verification gates

gate: venv ## (Re)gate a run (RUN=<run_id>, default last run)
	@$(FORGE) gate $(run_arg)

gate-all: venv ## Run and gate every replay candidate (TASK=FEAT-101 or FEAT-102-T1)
	@$(FORGE) gate-all --task $(TASK)

gates: venv ## List configured gates in order
	@$(FORGE) gates

##@ Lab 05: Factory pipeline

ci: venv ## CI checks on this checkout, or on a run's branch as its PR ([RUN=<run_id>])
	@$(FORGE) ci $(run_arg)

pr-report: venv ## Gate report as PR comment markdown (RUN=<run_id>; RUN=ci after make ci)
	@$(FORGE) pr-report $(run_arg)

merge: venv ## Merge an accepted run branch into main, mark ledger merged=true (RUN=<run_id>)
	@$(FORGE) merge $(run_arg)

##@ Lab 06: Measure and improve

metrics: venv ## Write reports/metrics.md from the ledger
	@$(FORGE) metrics

failures: venv ## Failure taxonomy table by gate, task, and agent (reports/failures.md)
	@$(FORGE) failures

holdout: venv ## Run held-out cases agents never see (SPEC=FEAT-102 [RUN=<run_id>])
	@$(FORGE) holdout --spec $(SPEC) $(run_arg)

rerun: venv ## Run a task again and compare with its last run (TASK=FEAT-102-T1 [AGENT=...])
	@$(FORGE) rerun --task $(TASK) $(agent_arg)
