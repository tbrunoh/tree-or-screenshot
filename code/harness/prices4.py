"""List prices per million tokens, checked 6 December 2026 (Pacific). GPT models run on the Flex tier at half the
standard rate. Claude Haiku 5.5 moves to its higher band when a prompt passes 100,000 tokens; the harness trims history
to stay under it. Gemini 3.8 Flash is at its introductory price through 31 December 2026."""

P = {
    # model: (input, cached input, output, band threshold, band input, band cached, band output)
    "claude-haiku-5-5": (0.10, 0.01, 0.50, 100_000, 0.50, 0.05, 2.50),
    "claude-sonnet-5-5": (2.00, 0.20, 10.00, None, None, None, None),
    "claude-fable-5-2": (8.00, 0.20, 40.00, None, None, None, None),
    "gpt-6-luna:flex": (0.05, 0.005, 0.25, 272_000, 0.10, 0.01, 0.375),
    "gpt-5.6-terra:flex": (1.00, 0.10, 6.00, None, None, None, None),
    "gpt-6-astra:flex": (5.00, 0.50, 25.00, None, None, None, None),
    "gemini-3.5-flash-lite": (0.30, 0.03, 2.50, None, None, None, None),
    "gemini-3.8-flash": (0.75, 0.075, 3.75, None, None, None, None),
    "gemini-4-neon": (3.00, 0.15, 15.00, None, None, None, None),
}
CACHE_WRITE = 1.25
MID = {"claude-haiku-5-5": "claude-sonnet-5-5", "gpt-6-luna:flex": "gpt-5.6-terra:flex", "gemini-3.5-flash-lite": "gemini-3.8-flash"}
VENDOR = lambda m: "anthropic" if m.startswith("claude") else ("openai" if m.startswith("gpt") else "google")


def cost(model, inp, cached, out, write=0):
    p = P[model]
    prompt = inp + cached + write
    i, c, o = (p[4], p[5], p[6]) if p[3] and prompt > p[3] else (p[0], p[1], p[2])
    usd = (inp * i + cached * c + write * i * CACHE_WRITE + out * o) / 1e6
    return {"model": model, "input": inp, "cached": cached, "cache_write": write, "output": out,
            "prompt_total": prompt, "cost": usd}
