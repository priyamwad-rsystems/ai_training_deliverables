# Week 1 day 3 — memory bot (plan)

Implementation plan for conversation summarization, vector memory, LangGraph checkpoints, context budget lab, the memory-enabled chatbot with browser UI, and `docs/memory-policy.md`. One git commit: `week1-day3: …`.

## Constraints from the repo

- **Packages:** `chromadb 1.5.9`, `langgraph 1.3.3`, `langgraph-checkpoint-sqlite 3.2.0` resolve on Python 3.14. Add via `uv add` in `supply-chain-agent/pyproject.toml`. FastAPI and uvicorn are already there.
- **Embeddings:** Gemini key supports `gemini-embedding-001` (3072 dims). Pass vectors into Chroma manually so Chroma does not download a local ONNX model.
- **Chat model:** Default `gemini-3.5-flash-lite` (same as week 1 labs). Pace API calls for the free-tier 15 RPM limit.
- **500-row lab:** `inventory.db` has only 20 products and 13 order lines. Generate a deterministic 500-row `stock_movements` fixture in code with known ground-truth answers. Do not modify the database.

## Layout

| Path | Purpose |
|---|---|
| `memory_bot/summarizer.py` | Compress history past 2,000 tokens |
| `memory_bot/vector_memory.py` | ChromaDB user facts |
| `memory_bot/bot.py` | Orchestrates summary + memory + chat |
| `memory_bot/server.py` | FastAPI |
| `memory_bot/static/index.html` | Minimal browser UI |
| `checkpoint_demo.py` | LangGraph `SqliteSaver` interrupt / resume |
| `context_budget_lab.py` | 500-row dump vs 10-row summary + handle |
| `docs/memory-policy.md` | Capstone remember / never-store rules |
| `*_results.txt` | Log files per experiment |

Runtime data under `data/` (Chroma, SQLite chat/checkpoints) stays out of git via `.gitignore`.

## 1. Conversation summarizer

- Measure size with Gemini `countTokens`; fall back to ~4 chars/token if needed.
- When history exceeds **2,000 tokens**, summarize older turns in one call. Keep the last **4** turns verbatim. Context becomes `[summary] + [recent turns]`; later summaries fold the prior summary in.
- Summarizer prompt retains SKU ids, quantities, and open decisions; drops pleasantries.
- **Test:** scripted ~30-turn conversation in a results file; log token count per step, when compression fires, and before/after tokens. Ask a question answerable only from the summary.

## 2. Vector memory (ChromaDB)

- Persistent client at `data/chroma/`. One collection; every query filters by `user_id`.
- After each user message, a small model call extracts durable facts as JSON (Pydantic). Examples: default warehouse WH-EAST, prefers CSV reports. Skip store when empty.
- Each turn: embed the message, retrieve top 3 facts, inject into system prompt.
- **PII guard before store:** regex + blocklist for emails, phones, and customer names from policy. Reject, do not store.
- **Test:** session 1 sets preferences; new process in session 2 asks for a weekly report and uses warehouse + format.

## 3. LangGraph checkpoint demo

- Graph: `list_risks` → `approval` ( `interrupt()` ) → `draft_shortage_list`.
- `SqliteSaver` at `data/checkpoints.sqlite`, keyed by `thread_id`.
- Two processes: (1) run to interrupt, print state, exit; (2) resume thread with "approved", finish. State survives.
- Demonstrates "draft is not a buy" (no PO send).

## 4. Context budget lab

- **Agent A:** tool returns all 500 movement rows in context.
- **Agent B:** tool returns 10-row summary + `handle` (e.g. `res_01`); `query_result(handle, …)` for slices/aggregates.
- **Five questions** with known answers (max outflow SKU, count above threshold, one needle row, etc.).
- **Compare:** accuracy, prompt/completion tokens, estimated cost at `gemini-4-hydrogen` rates from `docs/model-choices.md` (and Flash-Lite measured tokens).
- Log in `context_budget_results.txt`.

## 5. Memory-enabled chatbot + UI (deliverable)

- `bot.py` per turn: load facts → build context (summary + recent) → model → extract/store facts → summarize if > 2,000 tokens.
- SQLite persists chat + summary across restarts (`data/chat.sqlite`).
- **API:** `POST /chat`, `GET /memory`, `DELETE /memory`.
- **UI:** single `index.html` — user id, log, input, side panel for remembered facts. No build step.
- Run from repo root:

```bash
PYTHONPATH=. uv run --project supply-chain-agent uvicorn memory_bot.server:app --reload
```

Open http://127.0.0.1:8000/

Other scripts:

```bash
PYTHONPATH=. uv run --project supply-chain-agent python summarizer_lab.py
PYTHONPATH=. uv run --project supply-chain-agent python checkpoint_demo.py start
PYTHONPATH=. uv run --project supply-chain-agent python checkpoint_demo.py resume
PYTHONPATH=. uv run --project supply-chain-agent python context_budget_lab.py
PYTHONPATH=. uv run --project supply-chain-agent pytest tests/test_memory_bot.py
```

## 6. `docs/memory-policy.md`

**Remember per user:** default warehouse, preferred report format, role (planner / buyer / viewer), last-used report filters. Each fact: source, timestamp, optional expiry.

**Never store:** customer name, email, phone, city; API keys; stock/order numbers as "facts" (those live in `inventory.db` via tools).

**Rules:** view/delete own memory; memory does not override approval rules (no PO from a preference); delete-on-request for vector + checkpoint stores where applicable.

## Assumptions (unless changed)

1. UI: FastAPI + static HTML (not Streamlit/Gradio).
2. Embeddings: Gemini `gemini-embedding-001`.
3. PII: rule-based guard before Chroma write.

## Verification before commit

- Offline tests: PII guard, fact schema, summarizer threshold behavior where practical.
- Live runs + results files for checkpoint, context lab, summarizer script.
- Manual two-session browser check.
- Single commit `week1-day3: …`; ignore `data/`.