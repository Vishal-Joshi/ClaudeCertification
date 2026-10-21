# ClaudeCertification

Practice exercises for the Claude API using the `anthropic` Python SDK.

## Scripts

| File | What it shows |
| --- | --- |
| `main.py` | A manual tool-use loop. Claude gets two client tools, `calculator` and `web_search`. The script runs each `tool_use` block Claude returns and sends all the results back in one user message. It repeats until Claude stops asking for tools or 5 iterations have run. |
| `multi_agent_orchestration.py` | A coordinator with subagents. The coordinator splits a topic into 3–5 subtopics and checks the list. Each subtopic goes to a search subagent, then to an analysis subagent. A final call combines the findings into one report and lists coverage gaps. |
| `usage.py` | `report_usage(message)` prints input, cache and output token counts and an estimated cost in USD for one response. |

Both scripts use `claude-sonnet-4-5`.

## Setup

Requires Python 3.14.

```bash
python3 -m venv .venv
.venv/bin/pip install anthropic
```

### Credentials

The scripts create `Anthropic()` with no API key in the code. The SDK looks for credentials in this order:

1. `ANTHROPIC_API_KEY`
2. `ANTHROPIC_AUTH_TOKEN`
3. The profile saved by `ant auth login` (run `ant auth status` to see which one is in use)

API calls use your organization's prepaid API credits. These are separate from a Claude subscription. If you get a 400 `credit balance is too low` error, your credentials worked but the organization needs more credits.

## Running

```bash
.venv/bin/python main.py
.venv/bin/python multi_agent_orchestration.py
```

## Caveats

These are learning scripts, not production code:

- `web_search` in `main.py` is a stub that always returns `"100"`.
- `calculator` passes Claude's input to `eval`. Never do this with untrusted input.
- The subagents in `multi_agent_orchestration.py` have no tools. The "search" agent answers from what the model already knows.
- `usage.py` has prices only for `claude-sonnet-4-5`. Add a row to `PRICES` before using another model.
