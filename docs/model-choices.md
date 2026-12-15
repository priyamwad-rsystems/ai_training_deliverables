# Model choices

Capstone roles for the supply-chain agent. Prices are USD per 1M tokens on the standard short-context tier, checked 14 December 2026. Cached input is the published cache-read rate.

The router runs on every message, so it is the cheapest model this OpenAI key accepted. The worker runs the tool loop, where the same prefix is resent and the cache rate matters. The planner runs once per decision.

`gpt-6-luna` accepts `reasoning_effort` and only the default temperature of 1. The temperature comparison therefore ran on `gemini-3.5-flash-lite`, which accepts 0.1, 0.5, and 1.0. A call to `gpt-6.2-sol` returned `credit_balance_exhausted`. A call to `gemini-4-carbon` returned HTTP 429 quota. The Anthropic key returned 401. Those three stay in `token_cost_results.md` and off this roster until the keys can call them.

| Role | Model | Input / 1M | Cached input / 1M | Output / 1M | Why this one |
|---|---|---:|---:|---:|---|
| Cheap router | `gpt-6-luna` | $0.10 | $0.01 | $0.50 | Classifies the request and picks the next model. Short prompts, high volume. This key completed a call. |
| Balanced worker | `gemini-4-hydrogen` | $1.50 | $0.075 | $7.50 | Reads tool results and drafts the stock answer. Cached input is 5% of the input price. This key completed a call. |
| Flagship planner | `gemini-4-carbon` | $4.00 | $0.20 | $20.00 | Writes the reorder plan. Few calls, long output. Implicit cache reads are $0.20, with no cache-write fee until 12 January 2027. Output is half of GPT-6.3 Astra ($40). |

GPT-6.3 Astra, if the OpenAI key gains credits, is $8 input, $0.40 cached input, and $40 output. That output rate is why Carbon stays the default planner.
