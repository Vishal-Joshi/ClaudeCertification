from anthropic import Anthropic

client = Anthropic()

tools = [
    {
        "name": "calculator",
        "description": "Calculator tool to compute the outcome of integer expression",
        "input_schema": {
            "type": "object",
            "properties": {"expression": {
                "type": "string",
            }},
            "required": ["expression"]
        }
    },
    {
            "name": "web_search",
            "description": "Web Search",
            "input_schema": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Search query"}},
                "required": ["query"]
            }
        }
]

def run_tool(name, tool_input):
    """Dispatch on the tool name Claude chose. Returns (content, is_error)."""
    if name == "calculator":
        try:
            return str(eval(tool_input["expression"])), False
        except Exception as exc:
            return f"Error evaluating expression: {exc}", True
    if name == "web_search":
        return "100", False
    return f"Error: unknown tool {name!r}.", True


messages=[
            {
                "role": "user",
                #"content": "Hello, Claude can you tell me  434+689 is equal to what?"
                "content": "Search for the current price of Bitcoin and calculate what 3.5 coins would cost"
            }
        ]

iteration_cap = 5
current_iteration = 0
while True :
    if current_iteration >= iteration_cap:
        break
    current_iteration+=1
    message = client.messages.create(
        max_tokens=1024,
        tools=tools,
        messages=messages,
        model="claude-sonnet-4-5"
    )
    for block in message.content:
        if block.type == "text":
            print(block.text)

    # Anything other than tool_use ends the turn: end_turn, max_tokens,
    # pause_turn, refusal. Break on all of them or the loop never exits.
    if message.stop_reason != "tool_use":
        if message.stop_reason != "end_turn":
            print(f"[stopped: {message.stop_reason}]")
        break

    # Append the assistant turn verbatim — message.content carries the
    # tool_use blocks whose ids the tool_results below have to match.
    messages.append({"role": "assistant", "content": message.content})

    # One response may hold several tool_use blocks; every one needs a
    # result, and they all go back in a single user message.
    tool_results = []
    for block in message.content:
        if block.type == "tool_use":
            print(f"[tool] {block.name}({block.input})")
            content, is_error = run_tool(block.name, block.input)
            print(f"[result] {content}")
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": content,
                "is_error": is_error,
            })

    messages.append({"role": "user", "content": tool_results})
