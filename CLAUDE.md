# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

A scratch project for learning the Anthropic Claude API (`anthropic` Python SDK). Two independent top-level scripts, plus `usage.py`, a helper that prints token counts and estimated cost for a response:

- `main.py` — a manual tool-use loop. Defines two client tools (`calculator`, `web_search`), sends them with `messages.create`, executes any `tool_use` blocks via `run_tool`, and returns all `tool_result` blocks in a single user message. Loops until `stop_reason != "tool_use"` or `iteration_cap` (5) is reached.
- `multi_agent_orchestration.py` — a coordinator/subagent pattern with no tools. `Coordinator.research` asks Claude to split a topic into subtopics (one per line), runs each subtopic through the web-search `Subagent` and then the analysis `Subagent` (same model, different system prompts; the analysis agent gets the search notes as input), then makes a final call to aggregate the findings and list gaps. Every call goes through `ask()`, which prints `report_usage` from `usage.py`.

There is no test suite, no linter config, and no `requirements.txt`. The only dependency is `anthropic`, installed in a local `.venv/` that is git-ignored, so a fresh clone has to create it (see Commands).

## Commands

Set up the venv after a fresh clone:

```bash
python3 -m venv .venv
.venv/bin/pip install anthropic
```

Run a script (the venv interpreter has `anthropic` installed; the system `python3` does not):

```bash
.venv/bin/python main.py
.venv/bin/python multi_agent_orchestration.py
```

Install/upgrade a dependency:

```bash
.venv/bin/pip install <package>
```

## Environment

Both scripts construct a bare `Anthropic()` client — no key in code. The SDK resolves credentials in order: `ANTHROPIC_API_KEY` → `ANTHROPIC_AUTH_TOKEN` → the `ant auth login` profile in `~/.config/anthropic/`. Normally none of the env vars are set and the `ant` profile is used; `ant auth status` shows which credential is active. A set `ANTHROPIC_API_KEY` (shell or PyCharm run configuration) silently overrides the profile.

API usage bills the org's prepaid API credits, which are separate from a Claude subscription and from the Claude Code login. A 400 `credit balance is too low` means auth worked but the org needs credits.

Python 3.14, `anthropic` 1.4.0.

## Notes for editing

- In `main.py`, `run_tool` stubs `web_search` (always returns `"100"`) and runs `calculator` input through `eval` — fine for a scratch project, unsafe for anything else. The `"expression"` / `"query"` keys read in `run_tool` must match the `input_schema` property names.
- Both scripts pin the model to `claude-sonnet-4-5`. Newer models (`claude-opus-5-5`, `claude-sonnet-5-5`, `claude-fable-5-1`) have breaking API differences (thinking config, forced `tool_choice`, etc.); consult the `claude-api` skill before changing model IDs or API parameters rather than recalling them from memory.
