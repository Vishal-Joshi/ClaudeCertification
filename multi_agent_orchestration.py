from anthropic import Anthropic

from usage import report_usage

client = Anthropic()

MODEL = "claude-sonnet-4-5"


def ask(system_prompt, user_message):
    """One Claude call with its own system prompt. Returns the reply text."""
    message = client.messages.create(
        max_tokens=4096,
        model=MODEL,
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}],
    )
    report_usage(message)
    return "".join(block.text for block in message.content if block.type == "text")


class Subagent:
    """A specialist: the same model with a narrower system prompt."""

    def __init__(self, name, system_prompt):
        self.name = name
        self.system_prompt = system_prompt

    def run(self, task):
        return ask(self.system_prompt, task)


# No real tools yet - the search agent answers from the model's own knowledge.
web_search_agent = Subagent(
    "web_search",
    "You are a web research specialist. Report the key facts, recent developments, "
    "and notable sources for the subtopic you are given. Be concise.",
)
doc_analysis_agent = Subagent(
    "doc_analysis",
    "You are a document analysis specialist. You are given research notes on a subtopic. "
    "Analyze them: explain the core concepts, trade-offs, and open questions. Be concise.",
)


class Coordinator:
    system_prompt = (
        "You are a research coordinator. Decompose topics into comprehensive subtopics, "
        "delegate to specialist subagents, aggregate results, and identify coverage gaps."
    )

    def __init__(self, search_agent, analysis_agent):
        self.search_agent = search_agent
        self.analysis_agent = analysis_agent

    def decompose(self, topic):
        reply = ask(
            self.system_prompt,
            f"Create a report on 'renewable energy technologies', list out 3-5 subtopics: {topic}\n"
            "Reply with only the subtopics, one per line, no numbering.",
        )
        return [line.strip("-* ").strip() for line in reply.splitlines() if line.strip()]

    def validate(self, topics):
        reply = ask(
            self.system_prompt,
            f"Validate the topics: {topics} are not missed but dont go above 5 topics. if somethings is missing add to topics list. Only return topics list and nothing else. It should just a bulleted list of topics, not even a header",
        )
        return [line.strip("-* ").strip() for line in reply.splitlines() if line.strip()]

    def research(self, topic):
        subtopics = self.decompose(topic)
        subtopics = self.validate(subtopics)
        print(subtopics)
        print(f"[coordinator] subtopics: {subtopics}")

        # Pipeline per subtopic: search first, then analyze what the search found.
        findings = []
        for subtopic in subtopics:
            print(f"[coordinator] {subtopic!r} -> {self.search_agent.name}")
            notes = self.search_agent.run(f"Research this subtopic: {subtopic}")

            print(f"[coordinator] {subtopic!r} -> {self.analysis_agent.name}")
            analysis = self.analysis_agent.run(
                f"Subtopic: {subtopic}\n\nResearch notes:\n{notes}"
            )
            findings.append(f"## {subtopic}\n### Research\n{notes}\n### Analysis\n{analysis}")

        return ask(
            self.system_prompt,
            f"Topic: {topic}\n\nSubagent findings:\n\n" + "\n\n".join(findings) +
            "\n\nAggregate these into one report, then list any coverage gaps.",
        )


coordinator = Coordinator(web_search_agent, doc_analysis_agent)
print(coordinator.research("Prompt caching in large language model APIs"))
