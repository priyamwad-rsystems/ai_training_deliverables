# Prompt library

Reusable templates for the supply-chain agent. Each file is the prompt text. Replace every `{{name}}` before the call. Do not put a quantity into a prompt unless it came from `inventory.db` or a tool result.

| Template | File | Use when |
|---|---|---|
| ReAct planner | `prompts/react_planner.md` | The answer needs more than one lookup. The caller runs the tools and pastes each result back as `Observation:`. |
| Planner card | `prompts/planner_card.md` | A request has to become JSON before a router or a validator sees it. |
| Grounded SKU | `prompts/grounded_sku.md` | Someone asks for one on-hand quantity. Leave `{{row}}` empty on purpose only when you are testing an ungrounded call. |
| Router | `prompts/router.md` | Every user message, on the cheap model. It picks a specialist and does not answer. |
| Shortage draft | `prompts/shortage_draft.md` | The week-start list. A person reads it before anything is bought. |

The three specialist system prompts are not task templates. They live in `src/agents/prompts/`.
