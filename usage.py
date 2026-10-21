# USD per million tokens, from https://platform.claude.com/docs/en/about-claude/pricing
# Add a row before switching a script to another model.
PRICES = {
    "claude-sonnet-4-5": {
        "input": 3.00,
        "cache_write_5m": 3.75,
        "cache_write_1h": 6.00,
        "cache_read": 0.30,
        "output": 15.00,
    },
}


def report_usage(message):
    """Print token counts and estimated cost for one response. Returns the cost in USD."""
    usage = message.usage
    # The response reports the dated snapshot (claude-sonnet-4-5-20250929),
    # so match on the alias prefix.
    price = next(p for alias, p in PRICES.items() if message.model.startswith(alias))

    uncached = usage.input_tokens
    cache_read = usage.cache_read_input_tokens or 0
    cache_write = usage.cache_creation_input_tokens or 0
    output = usage.output_tokens

    # cache_creation splits writes by TTL; they are billed at different rates.
    write_5m = write_1h = 0
    if usage.cache_creation:
        write_5m = usage.cache_creation.ephemeral_5m_input_tokens or 0
        write_1h = usage.cache_creation.ephemeral_1h_input_tokens or 0
    else:
        write_5m = cache_write

    cost = (
        uncached * price["input"]
        + cache_read * price["cache_read"]
        + write_5m * price["cache_write_5m"]
        + write_1h * price["cache_write_1h"]
        + output * price["output"]
    ) / 1_000_000

    print(f"[usage] model={message.model}")
    print(f"  input total : {uncached + cache_read + cache_write}")
    print(f"    uncached  : {uncached}")
    print(f"    cache read: {cache_read}")
    print(f"    cache write: {cache_write}")
    print(f"  output      : {output}")
    print(f"  est. cost   : ${cost:.6f}")
    return cost
