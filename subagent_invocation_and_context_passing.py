"""
Exercise 1.3: Implement Context Passing with Structured Metadata (Claude Agent SDK)

------------------------------------------------------------------------------
BIG PICTURE: what is the Claude Agent SDK?
------------------------------------------------------------------------------
The Agent SDK is "Claude Code as a Python library". When you call query(),
the SDK starts the `claude` command-line program in the background and talks
to it. That program runs the agent loop for you:

    Claude thinks -> asks to use a tool -> the tool runs -> Claude sees the
    result -> thinks again -> ... -> gives a final answer

You do NOT write that loop yourself (unlike main.py, where you wrote it by
hand with the plain `anthropic` SDK). You only:
    1. describe the agent (system prompt, allowed tools, subagents), and
    2. read the stream of messages that comes back.

Built-in tools such as WebSearch, Read, Grep and Glob already exist; you just
name them.

------------------------------------------------------------------------------
WHAT IS A SUBAGENT?
------------------------------------------------------------------------------
A subagent is a second Claude with its own system prompt and its own limited
set of tools. The main agent (the "coordinator") starts one by calling a
special tool named "Agent" (older Claude Code versions call it "Task").

The key rule of this exercise:
    A subagent starts with an EMPTY memory. It cannot see the coordinator's
    conversation. The only thing it knows is the prompt the coordinator
    writes for it. So the coordinator must put ALL needed context in that
    prompt, including the full findings of other subagents.

------------------------------------------------------------------------------
THE FLOW IN THIS SCRIPT
------------------------------------------------------------------------------

                      coordinator (main agent)
                     /                         \\
       (both started at the same time = parallel)
                   /                             \\
     web-search-agent                      doc-analysis-agent
     tools: WebSearch                      tools: Read, Grep, Glob
     returns JSON findings                 returns JSON findings
                   \\                             /
                    \\___ coordinator pastes ___/
                         BOTH full JSON outputs
                                  |
                           synthesis-agent
                           tools: none
                           writes a report where every claim is cited

Run:   .venv/bin/python subagent_invocation_and_context_passing.py
Needs: .venv/bin/pip install claude-agent-sdk
       and the `claude` CLI installed and logged in (the SDK uses it).
"""

# ---------------------------------------------------------------------------
# IMPORTS
# `import x` loads a module. `from x import a, b` pulls specific names out of
# a module so you can write `a` instead of `x.a`.
# ---------------------------------------------------------------------------
import asyncio  # Python's standard library for "async" code (explained in main()).
from pathlib import Path  # A convenient object for file/folder paths.

from claude_agent_sdk import (
    AgentDefinition,     # describes one subagent (its description, prompt, tools)
    AssistantMessage,    # a message written by Claude (coordinator or subagent)
    ClaudeAgentOptions,  # all settings for the main agent
    ResultMessage,       # the very last message: final status, turns, cost
    TextBlock,           # a piece of plain text inside an AssistantMessage
    ToolUseBlock,        # Claude asking to run a tool, inside an AssistantMessage
    query,               # the function that actually runs the agent
)

# ---------------------------------------------------------------------------
# INPUTS: change these for your own run.
# Names in ALL_CAPS are a Python convention for "constant, don't change at
# runtime". Python doesn't enforce it; it's just a signal to readers.
# ---------------------------------------------------------------------------
TOPIC = "How prompt caching reduces the cost of LLM API calls"

# Path(__file__) is the path of THIS .py file. `.parent` is its folder.
# The `/` operator on a Path joins path pieces, so this means
# ".../ClaudeCertification/docs". Put the PDFs / .md files to analyse there.
DOCS_DIR = Path(__file__).parent / "docs"


# ===========================================================================
# STEP 3 OF THE EXERCISE: the structured finding format
# ===========================================================================
# Every finding has two kinds of fields:
#
#   CONTENT  (what was found)       -> claim
#   METADATA (where it came from)   -> source_url, source_title, document_name,
#                                      page_number, confidence, retrieved_by
#
# Why separate them? When findings are handed from agent to agent, it is very
# easy to keep only the "claim" text and lose where it came from. Then the
# final report cannot cite anything. Keeping metadata in its own fields makes
# it hard to lose and easy to check.
#
# Both research agents use the SAME format, so the synthesis agent can treat
# web and document findings the same way.
#
# Triple quotes """...""" make a string that can span many lines.
FINDING_SCHEMA = """Return ONLY JSON in exactly this shape, no other text:
{
  "findings": [
    {
      "claim": "<one factual statement>",
      "source_url": "<URL, or null for local documents>",
      "source_title": "<page or document title>",
      "document_name": "<file name, or null for web sources>",
      "page_number": <integer, or null if not applicable>,
      "confidence": "high" | "medium" | "low",
      "retrieved_by": "<your agent name>"
    }
  ]
}
If you find nothing relevant, return {"findings": []}."""


# ===========================================================================
# STEP 2 OF THE EXERCISE: define the subagents
# ===========================================================================
# AgentDefinition(...) creates one subagent definition. Its fields:
#
#   description -> read by the COORDINATOR to decide WHEN to use this
#                  subagent. Write it like "use me for X".
#   prompt      -> the subagent's own system prompt: who it is, what to do,
#                  what to return.
#   tools       -> the ONLY tools this subagent may use. Give each agent just
#                  what its job needs ("least privilege").
#
# Python note: writing several strings next to each other inside ( ) joins
# them into one string. `+ FINDING_SCHEMA` adds the shared format at the end,
# so both agents get exactly the same instructions about the output shape.
# "\n" inside a string is a line break.

web_search_agent = AgentDefinition(
    description=(
        "Searches the public internet for a given topic and returns "
        "findings with source URLs and titles. Use for any question that needs web sources."
    ),
    prompt=(
        "You are web_search_agent. Research the topic you are given using WebSearch.\n"
        "Every claim must come from a search result you actually saw. Never invent a URL.\n\n"
        + FINDING_SCHEMA
    ),
    tools=["WebSearch"],  # search only: it cannot read your files
)

doc_analysis_agent = AgentDefinition(
    description=(
        "Reads local documents and returns findings with document name and "
        "page number. Use for questions about the provided documents."
    ),
    prompt=(
        "You are doc_analysis_agent. Analyse the local documents in the working "
        "directory using Glob, Grep and Read.\n"
        "Only report what the documents actually say, with the page it is on.\n\n"
        + FINDING_SCHEMA
    ),
    # File reading only: it cannot search the web or change files.
    #   Glob = find files by name pattern (e.g. "*.pdf")
    #   Grep = search inside files for text
    #   Read = open and read a file (including PDF pages)
    # Tool names are case-sensitive: "Grep" works, "grep" does not.
    tools=["Read", "Grep", "Glob"],
)

synthesis_agent = AgentDefinition(
    description=(
        "Combines findings from other agents into one report, keeping every "
        "citation. Use only after search and document findings are collected."
    ),
    # STEP 5 OF THE EXERCISE (verify attribution) is enforced here: every
    # statement must carry a citation, and unsourced findings are set aside.
    prompt=(
        "You write a short research report from the findings you are given.\n"
        "- Cite every statement with its source: [source_url] for web findings, "
        "[document_name, p.<page_number>] for document findings.\n"
        "- Mention the confidence when it is 'low'.\n"
        "- Do not add facts that are not in the findings.\n"
        "- Point out where web and document findings agree or conflict.\n"
        "- If a finding has no source_url and no document_name, do NOT use it; "
        "list it under 'Unattributed findings' instead.\n"
        "- End with a 'Gaps' section listing what the findings do not cover."
    ),
    # No tools at all. It doesn't need any: everything it needs arrives in
    # the prompt the coordinator writes. That is exactly the "context
    # passing" this exercise is about.
    tools=[],
)


# ===========================================================================
# STEPS 4 AND 6 OF THE EXERCISE: the coordinator's system prompt
# ===========================================================================
# Good practice: tell the coordinator the GOAL and the QUALITY BAR, and only
# the rules that really matter, instead of a rigid step-by-step script.
#
# The two rules this exercise is about are written out explicitly:
#   - Step 6: start both research agents in the SAME response (parallel).
#     Claude can put several tool calls in one response; Claude Code then
#     runs them at the same time. One per turn would make them run one after
#     the other and take longer for no benefit.
#   - Step 4: give the synthesis agent the COMPLETE JSON, not a summary,
#     because a summary usually drops the URLs and page numbers.
COORDINATOR_PROMPT = """You coordinate a small research team of subagents.

Goal: a well-sourced report on the user's topic, using both the public web
and the local documents in the working directory.

Quality bar:
- Every statement in the final report is traceable to a source URL or to a
  document name and page.
- Web and document evidence are both used, and conflicts are called out.

How to work with your subagents:
- Subagents cannot see this conversation. Put everything a subagent needs
  (the topic, the scope, what to return) in the prompt you send it.
- Start web-search-agent and doc-analysis-agent IN PARALLEL: issue both
  Agent tool calls in the same response.
- When both return, call synthesis-agent and paste their COMPLETE JSON
  outputs into its prompt, unchanged, under the headings
  "WEB FINDINGS" and "DOCUMENT FINDINGS". Do not summarise them first,
  or the citations are lost.
- Return the synthesis agent's report as your final answer."""


# ===========================================================================
# STEP 1 OF THE EXERCISE: configure and run the coordinator
# ===========================================================================
# `async def` makes this an "async function" (a coroutine). The SDK is async
# because the agent streams messages over time while tools and subagents run.
# Inside an async function you can use `async for` and `await`.
# You can't just call main() like a normal function; asyncio.run(main()) at
# the bottom of the file starts it.
#
# `-> None` is a type hint saying "this function returns nothing". Optional.
async def main() -> None:
    # ClaudeAgentOptions holds every setting for the MAIN agent (coordinator).
    # The `name=value` style is "keyword arguments": order doesn't matter.
    options = ClaudeAgentOptions(
        # The coordinator's instructions (defined above).
        system_prompt=COORDINATOR_PROMPT,

        # Register the subagents. This is a Python dict: {key: value, ...}.
        # The KEY is the subagent's name. The coordinator uses that exact
        # name (as "subagent_type") when it calls the Agent tool.
        agents={
            "web-search-agent": web_search_agent,
            "doc-analysis-agent": doc_analysis_agent,
            "synthesis-agent": synthesis_agent,
        },

        # Tools that may run without asking you for permission.
        # - "Agent" is the tool that starts a subagent. WITHOUT IT THE
        #   COORDINATOR CANNOT START ANY SUBAGENT. That is the main point of
        #   step 1.
        # - "Task" is the old name of the same tool. Listing both keeps the
        #   script working on older and newer Claude Code versions.
        # - The subagents' tools are listed too; otherwise they would stop
        #   and wait for a permission that a script can't give.
        allowed_tools=["Agent", "Task", "WebSearch", "Read", "Grep", "Glob"],

        # cwd = "current working directory": the folder the agent works in,
        # so the doc agent's Read/Grep/Glob look at your documents.
        # `A if condition else B` is Python's one-line if/else: use docs/ if
        # it exists, otherwise this script's folder.
        cwd=DOCS_DIR if DOCS_DIR.is_dir() else Path(__file__).parent,

        # Safety limit on how many back-and-forth turns the coordinator gets.
        max_turns=20,
    )

    # The user's request. An f-string (f"...") puts the value of {TOPIC}
    # into the text.
    prompt = f"Research this topic: {TOPIC}"

    # query() starts the agent and gives back messages ONE AT A TIME while it
    # works. `async for` loops over them as they arrive, so you see progress
    # live instead of waiting for the end.
    async for message in query(prompt=prompt, options=options):

        # isinstance(x, SomeType) checks what kind of message we got, so we
        # can handle each kind differently.
        if isinstance(message, AssistantMessage):
            # Messages from the coordinator AND from inside subagents all
            # arrive in this same stream. parent_tool_use_id tells them apart:
            #   None   -> written by the coordinator
            #   an id  -> written inside a subagent (the id of the Agent call
            #             that started it)
            who = "coordinator" if message.parent_tool_use_id is None else "  subagent"

            # One message can contain several "blocks": text, tool calls, ...
            for block in message.content:

                if isinstance(block, ToolUseBlock) and block.name in ("Agent", "Task"):
                    # The coordinator is starting a subagent.
                    # block.input is a dict holding the Agent tool's arguments:
                    #   "subagent_type" -> which subagent (a key from `agents`)
                    #   "prompt"        -> the FULL text that subagent will see.
                    #                      This is the context being passed.
                    # dict.get(key, default) returns default if the key is
                    # missing, instead of crashing.
                    # We print the whole prompt so you can check that the
                    # synthesis agent really received the complete JSON with
                    # all URLs and page numbers.
                    #
                    # PARALLEL CHECK: if both research agents start in one
                    # response, their two SPAWN lines print back to back,
                    # before any subagent tool lines.
                    print(f"\n[{who}] SPAWN -> {block.input.get('subagent_type')}")
                    print("----- prompt sent to subagent -----")
                    print(block.input.get("prompt", ""))
                    print("-----------------------------------")

                elif isinstance(block, ToolUseBlock):
                    # Any other tool call (WebSearch, Read, Grep, ...).
                    print(f"[{who}] tool: {block.name}")

                elif isinstance(block, TextBlock) and message.parent_tool_use_id is None:
                    # Text written by the coordinator. Its last text is the
                    # final report.
                    print(f"\n[{who}] {block.text}")

        elif isinstance(message, ResultMessage):
            # Always the last message: how the run ended, plus cost.
            # `or 0` means: use 0 if total_cost_usd is None.
            # `:.4f` formats the number with 4 decimal places.
            print("\n" + "=" * 60)  # "=" * 60 makes a line of 60 "=" signs
            print(f"Finished: {message.subtype}, turns={message.num_turns}, "
                  f"cost=${message.total_cost_usd or 0:.4f}")


# This block runs only when you execute the file directly
# (`python subagent_invocation_and_context_passing.py`), not when another
# file imports it. asyncio.run() starts the async main() function and waits
# for it to finish.
if __name__ == "__main__":
    asyncio.run(main())
