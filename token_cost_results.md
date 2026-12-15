# Token cost

Standard-tier list prices, USD per 1M tokens, short context. Checked 14 December 2026 against the 12 December vendor baseline (OpenAI, Anthropic, Google, Mistral, xAI) and the 5 December DeepSeek peak card. A later price page wins if these drift.

## One prompt and one response

Prompt tokens: **70**. Completion tokens: **20**. Token source: usage on one call to gemini `gemini-3.5-flash-lite` at temperature 0. Other providers tokenize differently; this count is the estimate applied to every price.

No cached input on a single cold call. Cost = prompt × input price + completion × output price, divided by 1,000,000.

| Provider | Tier | Model | Input / 1M | Cached input / 1M | Output / 1M | This call |
|---|---|---|---:|---:|---:|---:|
| OpenAI | flagship | `gpt-6.3-astra` | $8.000 | $0.400 | $40.000 | $0.001360 |
| OpenAI | cheap | `gpt-6-luna` | $0.100 | $0.010 | $0.500 | $0.000017 |
| Anthropic | flagship | `claude-opus-5.5` | $4.000 | $0.200 | $20.000 | $0.000680 |
| Anthropic | cheap | `claude-haiku-5.5` | $0.100 | $0.010 | $0.500 | $0.000017 |
| Google | flagship | `gemini-4-carbon` | $4.000 | $0.200 | $20.000 | $0.000680 |
| Google | cheap | `gemini-3.5-flash-lite` | $0.300 | $0.030 | $2.500 | $0.000071 |
| Mistral | flagship | `mistral-large-4` | $0.700 | $0.070 | $2.100 | $0.000091 |
| Mistral | cheap | `mistral-small-4` | $0.150 | $0.150 | $0.600 | $0.000022 |
| xAI | flagship | `grok-4.7` | $2.000 | $0.500 | $6.000 | $0.000260 |
| xAI | cheap | `grok-4.3` | $1.250 | $0.200 | $2.500 | $0.000138 |
| DeepSeek | flagship | `deepseek-v4-pro` | $1.320 | $0.044 | $3.960 | $0.000172 |
| DeepSeek | cheap | `deepseek-v4.1-flash` | $0.300 | $0.006 | $1.200 | $0.000045 |

Cache notes, for when this same prompt is sent again inside the cache window:

- `gpt-6.3-astra`: cached-input rerun $0.000828 against a cold call $0.001360. cache read is 5% of input.
- `gpt-6-luna`: cached-input rerun $0.000011 against a cold call $0.000017. cache read is 10% of input.
- `claude-opus-5.5`: cached-input rerun $0.000414 against a cold call $0.000680. cache read; 5-minute write is $5.
- `claude-haiku-5.5`: cached-input rerun $0.000011 against a cold call $0.000017. prompts up to 100K; above that, 5x.
- `gemini-4-carbon`: cached-input rerun $0.000414 against a cold call $0.000680. implicit cache read; no write fee until 2027-01-12.
- `gemini-3.5-flash-lite`: cached-input rerun $0.000052 against a cold call $0.000071. cache read is 10% of input.
- `mistral-large-4`: cached-input rerun $0.000047 against a cold call $0.000091. cache read is 10% of input.
- `mistral-small-4`: cached-input rerun $0.000022 against a cold call $0.000022. no cached-input price published; cache billed as input.
- `grok-4.7`: cached-input rerun $0.000155 against a cold call $0.000260. under 200K prompt tokens; at 200K the whole request doubles.
- `grok-4.3`: cached-input rerun $0.000064 against a cold call $0.000138. under 200K prompt tokens.
- `deepseek-v4-pro`: cached-input rerun $0.000082 against a cold call $0.000172. peak cache-miss input; off-peak is half.
- `deepseek-v4.1-flash`: cached-input rerun $0.000024 against a cold call $0.000045. peak cache-miss input; off-peak is half.

## Five-step agent loop

The prefix is the system prompt, the tool list, and the reorder policy. It is 2400 tokens and does not change. Step 1 sends that prefix plus the first observation, all uncached. Each later step resends the whole prior context as cached input and adds a larger new observation. That is the growing context. Output is the action the model writes on that step.

| Step | New input | Cached input | Context so far | Output |
|---:|---:|---:|---:|---:|
| 1 | 2750 | 0 | 2750 | 180 |
| 2 | 500 | 2930 | 3430 | 220 |
| 3 | 650 | 3650 | 4300 | 260 |
| 4 | 800 | 4560 | 5360 | 300 |
| 5 | 950 | 5660 | 6610 | 340 |

Across five steps: 5650 uncached input tokens, 16800 cached input tokens, 1300 output tokens. The no-cache column is the bill if the provider charges every resent token as fresh input.

| Provider | Tier | Model | Five steps with cache reads | Five steps, no cache |
|---|---|---|---:|---:|
| OpenAI | flagship | `gpt-6.3-astra` | $0.1039 | $0.2316 |
| OpenAI | cheap | `gpt-6-luna` | $0.001383 | $0.002895 |
| Anthropic | flagship | `claude-opus-5.5` | $0.0520 | $0.1158 |
| Anthropic | cheap | `claude-haiku-5.5` | $0.001383 | $0.002895 |
| Google | flagship | `gemini-4-carbon` | $0.0520 | $0.1158 |
| Google | cheap | `gemini-3.5-flash-lite` | $0.005449 | $0.009985 |
| Mistral | flagship | `mistral-large-4` | $0.007861 | $0.0184 |
| Mistral | cheap | `mistral-small-4` | $0.004148 | $0.004148 |
| xAI | flagship | `grok-4.7` | $0.0275 | $0.0527 |
| xAI | cheap | `grok-4.3` | $0.0137 | $0.0313 |
| DeepSeek | flagship | `deepseek-v4-pro` | $0.0133 | $0.0348 |
| DeepSeek | cheap | `deepseek-v4.1-flash` | $0.003356 | $0.008295 |

Cache writes are not in the five-step totals. Where a provider charges to store the prefix, add it once: OpenAI 30-minute write is 1.25× the input price, Anthropic 5-minute write is $5 / 1M on Opus 5.5 and $0.125 / 1M on Haiku 5.5 (short prompts), and Gemini 4 has no write fee until 12 January 2027. Mistral Small 4 has no published cache discount, so its two columns match. DeepSeek peak prices are used; off-peak halves every figure in those two rows.

The prompt this page prices:

```
Which SKUs in inventory.db are below their reorder point? For each one, give sku, name, warehouse, on_hand, reorder_point, and shortfall (reorder_point minus on_hand). Sort by shortfall, largest first. If the rows are not in this message, say you cannot know the quantities.
```

The response this page prices:

```
Because I do not have access to the file `inventory.db`, I cannot know the quantities.
```
