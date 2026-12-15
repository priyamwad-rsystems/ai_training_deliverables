# Memory policy (capstone)

What the supply-chain agent may remember per user, and what it must never store. Vector memory (ChromaDB) and chat summaries follow this policy. Remembered text does not override approval rules in `user_stories.md`.

## Remember per user

| Kind | Example | Notes |
|---|---|---|
| Default warehouse | WH-EAST | Used when the user omits a site |
| Report format | CSV, markdown table | Weekly shortage or service pack |
| Role | planner, buyer, viewer | Routes tone and which actions need a human |
| Report filters | “only below-reorder SKUs”, “November only” | Last explicit filter set; may expire after 90 days |

Each stored fact should carry `user_id`, `created_at`, and optional `expires_at`. Users can list and delete their own facts through the memory bot UI or `DELETE /memory`.

## Never store

| Kind | Why |
|---|---|
| Customer name, email, phone, city | PII from `customers` in `inventory.db` |
| API keys, tokens, passwords | Secrets |
| On-hand, shortfall, order ids as “preferences” | Operational data belongs in `inventory.db` via tools, not in long-term memory |
| Purchase approvals | A remembered “always buy from X” must not send a PO |

The PII guard in `memory_bot/pii.py` blocks emails, phone patterns, and the four customer names in the database before a fact is written to Chroma.

## Conversation summary

Summaries compress **chat history** only. They may repeat warehouse and format preferences already in vector memory. They must not introduce new customer contact details.

## Checkpoints (LangGraph)

`SqliteSaver` holds agent **run state** (risks list, approval flag, draft text), not end-user profile. Treat checkpoint files as sensitive if drafts include SKU lists; allow delete when the run completes.

## Overrides

If a remembered preference conflicts with policy (for example “email Harbor Machine Co every report”), the guard rejects storage. If the user asks to violate approval rules, the agent refuses even when memory suggests otherwise.