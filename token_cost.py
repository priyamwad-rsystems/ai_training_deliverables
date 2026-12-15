#!/usr/bin/env python3
"""Price one prompt and a five-step agent loop for a flagship and a cheap model.

Prices are standard-tier USD per 1M tokens, short context, checked against
vendor-tracking pages on 14 December 2026 (vendor pages through 12 December).
Cached-input rates are the published cache-read rates. This script does not
call an API. It writes token_cost_results.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS_PATH = ROOT / "token_cost_results.md"

# One inventory question. measure_tokens() fills the real prompt and
# completion counts from a provider usage object when a key is present.
# Offline, both sides use the character estimate (about 4 characters per token).
PROMPT = (
    "Which SKUs in inventory.db are below their reorder point? "
    "For each one, give sku, name, warehouse, on_hand, reorder_point, and shortfall "
    "(reorder_point minus on_hand). Sort by shortfall, largest first. "
    "If the rows are not in this message, say you cannot know the quantities."
)
RESPONSE = (
    "I cannot know the quantities. The rows from inventory.db are not in this message."
)


@dataclass(frozen=True)
class ModelPrice:
    provider: str
    role: str
    model: str
    input_per_m: float
    cached_per_m: float
    output_per_m: float
    cache_note: str


# Flagship and cheap text models. Short-context standard tier.
# DeepSeek uses the peak-hour rate. Off-peak is half of that.
# Mistral Small 4 does not publish a cached-input rate; cached tokens are
# priced here at the normal input rate.
PRICES: tuple[ModelPrice, ...] = (
    ModelPrice("OpenAI", "flagship", "gpt-6.3-astra", 8.00, 0.40, 40.00, "cache read is 5% of input"),
    ModelPrice("OpenAI", "cheap", "gpt-6-luna", 0.10, 0.01, 0.50, "cache read is 10% of input"),
    ModelPrice("Anthropic", "flagship", "claude-opus-5.5", 4.00, 0.20, 20.00, "cache read; 5-minute write is $5"),
    ModelPrice("Anthropic", "cheap", "claude-haiku-5.5", 0.10, 0.01, 0.50, "prompts up to 100K; above that, 5x"),
    ModelPrice("Google", "flagship", "gemini-4-carbon", 4.00, 0.20, 20.00, "implicit cache read; no write fee until 2027-01-12"),
    ModelPrice("Google", "cheap", "gemini-3.5-flash-lite", 0.30, 0.03, 2.50, "cache read is 10% of input"),
    ModelPrice("Mistral", "flagship", "mistral-large-4", 0.70, 0.07, 2.10, "cache read is 10% of input"),
    ModelPrice("Mistral", "cheap", "mistral-small-4", 0.15, 0.15, 0.60, "no cached-input price published; cache billed as input"),
    ModelPrice("xAI", "flagship", "grok-4.7", 2.00, 0.50, 6.00, "under 200K prompt tokens; at 200K the whole request doubles"),
    ModelPrice("xAI", "cheap", "grok-4.3", 1.25, 0.20, 2.50, "under 200K prompt tokens"),
    ModelPrice("DeepSeek", "flagship", "deepseek-v4-pro", 1.32, 0.044, 3.96, "peak cache-miss input; off-peak is half"),
    ModelPrice("DeepSeek", "cheap", "deepseek-v4.1-flash", 0.30, 0.006, 1.20, "peak cache-miss input; off-peak is half"),
)


def estimate_tokens(text: str) -> int:
    """Offline stand-in for a tokenizer. About four characters per token."""
    return max(1, (len(text) + 3) // 4)


def money(tokens: int, per_million: float) -> float:
    return tokens * per_million / 1_000_000


def one_call_cost(price: ModelPrice, prompt_tokens: int, completion_tokens: int, cached_tokens: int = 0) -> float:
    fresh = prompt_tokens - cached_tokens
    if fresh < 0:
        raise ValueError("cached tokens cannot exceed prompt tokens")
    return money(fresh, price.input_per_m) + money(cached_tokens, price.cached_per_m) + money(completion_tokens, price.output_per_m)


# Five-step supply-chain agent. The system prefix stays put, so from step 2
# it is cached input. Each step adds a larger tool observation than the last,
# which is the growing context. Output is the model's action plus a short note.
PREFIX_TOKENS = 2_400
STEP_DELTAS = (350, 500, 650, 800, 950)
STEP_OUTPUTS = (180, 220, 260, 300, 340)


def loop_steps() -> list[dict[str, int]]:
    """Each step adds a larger observation. The next step caches prior input and output."""
    steps = []
    carried = 0
    for delta, output in zip(STEP_DELTAS, STEP_OUTPUTS, strict=True):
        cached = carried
        fresh = delta if steps else PREFIX_TOKENS + delta
        context = cached + fresh
        steps.append(
            {
                "fresh": fresh,
                "cached": cached,
                "output": output,
                "context": context,
            }
        )
        carried = context + output
    return steps


def loop_cost(price: ModelPrice, steps: list[dict[str, int]]) -> tuple[float, float]:
    """Return (with cache reads, if every input token were uncached)."""
    cached_bill = 0.0
    uncached_bill = 0.0
    for step in steps:
        cached_bill += (
            money(step["fresh"], price.input_per_m)
            + money(step["cached"], price.cached_per_m)
            + money(step["output"], price.output_per_m)
        )
        uncached_bill += money(step["fresh"] + step["cached"], price.input_per_m) + money(
            step["output"], price.output_per_m
        )
    return cached_bill, uncached_bill


def usd(amount: float) -> str:
    if amount >= 0.01:
        return f"${amount:.4f}"
    return f"${amount:.6f}"


def build(prompt_tokens: int, completion_tokens: int, token_source: str, response: str) -> str:
    steps = loop_steps()
    lines = [
        "# Token cost",
        "",
        "Standard-tier list prices, USD per 1M tokens, short context. "
        "Checked 14 December 2026 against the 12 December vendor baseline "
        "(OpenAI, Anthropic, Google, Mistral, xAI) and the 5 December DeepSeek peak card. "
        "A later price page wins if these drift.",
        "",
        "## One prompt and one response",
        "",
        f"Prompt tokens: **{prompt_tokens}**. Completion tokens: **{completion_tokens}**. "
        f"Token source: {token_source}.",
        "",
        "No cached input on a single cold call. Cost = prompt × input price + completion × output price, divided by 1,000,000.",
        "",
        "| Provider | Tier | Model | Input / 1M | Cached input / 1M | Output / 1M | This call |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for price in PRICES:
        cost = one_call_cost(price, prompt_tokens, completion_tokens, cached_tokens=0)
        lines.append(
            f"| {price.provider} | {price.role} | `{price.model}` | "
            f"${price.input_per_m:.3f} | ${price.cached_per_m:.3f} | ${price.output_per_m:.3f} | "
            f"{usd(cost)} |"
        )
    lines.extend(
        [
            "",
            "Cache notes, for when this same prompt is sent again inside the cache window:",
            "",
        ]
    )
    for price in PRICES:
        cached_cost = one_call_cost(price, prompt_tokens, completion_tokens, cached_tokens=prompt_tokens)
        cold = one_call_cost(price, prompt_tokens, completion_tokens, cached_tokens=0)
        lines.append(
            f"- `{price.model}`: cached-input rerun {usd(cached_cost)} "
            f"against a cold call {usd(cold)}. {price.cache_note}."
        )

    lines.extend(
        [
            "",
            "## Five-step agent loop",
            "",
            "The prefix is the system prompt, the tool list, and the reorder policy. "
            f"It is {PREFIX_TOKENS} tokens and does not change. "
            "Step 1 sends that prefix plus the first observation, all uncached. "
            "Each later step resends the whole prior context as cached input and adds a larger new observation. "
            "That is the growing context. Output is the action the model writes on that step.",
            "",
            "| Step | New input | Cached input | Context so far | Output |",
            "|---:|---:|---:|---:|---:|",
        ]
    )
    for index, step in enumerate(steps, start=1):
        lines.append(
            f"| {index} | {step['fresh']} | {step['cached']} | {step['context']} | {step['output']} |"
        )
    fresh_total = sum(step["fresh"] for step in steps)
    cached_total = sum(step["cached"] for step in steps)
    output_total = sum(step["output"] for step in steps)
    lines.extend(
        [
            "",
            f"Across five steps: {fresh_total} uncached input tokens, "
            f"{cached_total} cached input tokens, {output_total} output tokens. "
            "The no-cache column is the bill if the provider charges every resent token as fresh input.",
            "",
            "| Provider | Tier | Model | Five steps with cache reads | Five steps, no cache |",
            "|---|---|---|---:|---:|",
        ]
    )
    for price in PRICES:
        with_cache, without_cache = loop_cost(price, steps)
        lines.append(
            f"| {price.provider} | {price.role} | `{price.model}` | {usd(with_cache)} | {usd(without_cache)} |"
        )
    lines.extend(
        [
            "",
            "Cache writes are not in the five-step totals. "
            "Where a provider charges to store the prefix, add it once: "
            "OpenAI 30-minute write is 1.25× the input price, "
            "Anthropic 5-minute write is $5 / 1M on Opus 5.5 and $0.125 / 1M on Haiku 5.5 (short prompts), "
            "and Gemini 4 has no write fee until 12 January 2027. "
            "Mistral Small 4 has no published cache discount, so its two columns match. "
            "DeepSeek peak prices are used; off-peak halves every figure in those two rows.",
            "",
            "The prompt this page prices:",
            "",
            "```",
            PROMPT,
            "```",
            "",
            "The response this page prices:",
            "",
            "```",
            response,
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def measure_tokens() -> tuple[int, int, str, str]:
    """Use one live usage object when a key is configured. Otherwise estimate."""
    fallback = (
        estimate_tokens(PROMPT),
        estimate_tokens(RESPONSE),
        "character estimate, about 4 characters per token",
        RESPONSE,
    )
    try:
        from llm_foundations import complete, load_dotenv, select_provider
    except ImportError:
        return fallback
    import os

    for env_path in (ROOT / ".env", ROOT / "__pycache__" / ".env", ROOT / "supply-chain-agent" / ".env"):
        load_dotenv(env_path)
    os.environ.setdefault("LLM_PROVIDER", "gemini")
    os.environ.setdefault("LLM_MODEL", "gemini-3.5-flash-lite")
    try:
        provider = select_provider()
    except SystemExit:
        return fallback
    completion = complete(provider, PROMPT, temperature=0, max_tokens=80)
    prompt_tokens = completion.usage["prompt_tokens"] or estimate_tokens(PROMPT)
    text = " ".join(completion.text.split()) or RESPONSE
    completion_tokens = completion.usage["completion_tokens"] or estimate_tokens(text)
    source = (
        f"usage on one call to {provider.name} `{provider.model}` at temperature 0. "
        "Other providers tokenize differently; this count is the estimate applied to every price"
    )
    return prompt_tokens, completion_tokens, source, text


def main() -> None:
    prompt_tokens, completion_tokens, source, response = measure_tokens()
    RESULTS_PATH.write_text(
        build(prompt_tokens, completion_tokens, source, response),
        encoding="utf-8",
    )
    print(f"Wrote {RESULTS_PATH}")


if __name__ == "__main__":
    main()
