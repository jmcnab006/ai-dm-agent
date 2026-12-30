# Agentic Dungeon Master — Orchestrated Architecture

## Goal

**Trust the players. Understand the rules. Resolve the mechanics. Tell the story.**

One model conversation orchestrates three deterministic engine domains and four JSON catalogs. The engine prompts are *instructions* selected for a request, not separate hidden agents with competing states. No web search or online spell lookup is required for catalog-backed gameplay.

```mermaid
flowchart TD
  UI["main.py — Textual UI"] --> O["AgentOrchestrator"]
  O --> R["IntentRouter"]
  R --> P["PromptComposer"]
  P --> N["Narrative prompts"]
  P --> U["Rules prompts"]
  P --> C["Combat prompts"]
  O --> T["ToolRegistry"]
  T --> X["tools.py — compatibility dispatcher"]
  X --> NE["Narrative tool handlers"]
  X --> RE["Rules tool handlers"]
  X --> CE["Combat tool handlers"]
  RE --> K["JSON catalog loaders"]
  CE --> K
  NE --> S[("Shared GameState")]
  RE --> S
  CE --> S
  O --> S
  O --> UI
```

## Directory ownership

| Layer | Responsibility |
| --- | --- |
| `main.py`, `ui/` | Terminal widgets, CSS, player input, HUD, Markdown output. No LLM calls. |
| `agent/orchestrator.py` | OpenAI call loop, history, tool turns and error recovery; single owner of model interactions. |
| `agent/intent_router.py` | State-first selection of needed engine contexts. Conservative natural-language hints do not enforce permissions. |
| `agent/prompt_composer.py`, `*/prompts/*.md` | Core instructions, domain-specific prompt fragments and compact state context. |
| `agent/tool_registry.py`, `agent/tool_definitions.py` | Discover and filter tool definitions by phase; deny unavailable tool names. |
| `engines/narrative/tool_handlers.py` | Environment, travel, scene/encounter transition. |
| `engines/rules/tool_handlers.py` | Inventory, currency, catalog effects, player HP. |
| `engines/combat/tool_handlers.py` | Initiative, turn lifecycle, attacks, monster abilities and combat events. |
| `catalogs/registry.py` | Typed read-only facade over versioned JSON definitions. |
| `state_manager.py` | Existing authoritative Pydantic state and persistence API. |

## Runtime walkthrough

1. Textual receives an ordinary player action and calls `AgentOrchestrator.prepare_player_action`, expanding inline `hit=...`, `damage=...`, `initiative=...` and `save=...`, and applying deterministic draw/stow changes.
2. The frontend displays the *original* player text; the enriched declaration is recorded in the conversation.
3. The orchestrator reads the current shared state and determines relevant domains. Exploration normally loads only core and narrative instructions; combat loads narrative, rules, and combat instructions.
4. The prompt composer retrieves short Markdown instructions owned by the selected engines and adds only the active scene, party, environment and relevant combat state. **It never embeds whole spell or monster catalogs.**
5. The tool registry limits the model's visible tool definitions to those domains. `tools.py` remains an import-compatible facade while engine handlers own their execution logic.
6. Tool requests are executed in order. Each handler commits state through the existing `GameState`; after every call the next model request gets newly composed instructions and updated game context.
7. A final prose reply is returned to Textual, rendered in Markdown, and persisted with the tool-call transcript. A budget prevents infinite call loops.

## Invariants and limitations

- Player dice are never rolled by the engine. Reported `hit` is an *attack total* rather than a guarantee of success.
- Only authoritative tools mutate location, HP, resources and combat. Do not announce successful movement before the tool confirms it.
- `move_to_node` still enforces the pending encounter rule. The orchestrator does **not** bypass it.
- The new router is deterministic, not a general semantic classifier. Complex, unusual player phrasing may require refinement of intent detection; narrative-first fallback remains available.
- Engine handler grouping preserves existing gameplay implementations and tests; it is not a complete rewrite of all low-level effect algorithms. The state manager remains the existing single-file Pydantic persistence layer rather than an event-sourced transactional database.
- JSON catalogs remain authoritative for *known* mechanical effects. Manual/homebrew entries remain narrative; no Python code is executed from catalog fields.
- Tool-call budget defaults to 12 model/tool cycles per player action. Errors are returned as structured tool responses; no infinite retry is attempted.
- In-game documentation and conversation history are stored separately from private DM context. Stored history contains no synthesized system message; the current instructions are constructed afresh on every model request.

## Migration and extensibility

- Existing imports of `from tools import TOOL_DEFINITIONS, execute_tool` continue to work. New code should use `ToolRegistry` and engine-owned handler modules.
- Add domain prompt instructions as Markdown in `engines/<domain>/prompts/`; register them with `PromptComposer` if they represent a distinct phase.
- To add mechanics, define effects in versioned JSON and reuse generic rule/effect handlers. Avoid branches on spell or monster names.
- To add a new tool, add its schema in `agent/tool_definitions.py`, handler in the owning engine, and name in the owning `tools.py` domain set. The registry test detects omissions.
- To test an engine without OpenAI, call its handler directly with a controlled state fixture. To test orchestration, inject a fake client, router or tool registry.

## Verify

```bash
python validate_rules.py
python -m unittest discover -s tests -v
python -m compileall -q .
git diff --check
```

## Phases 1–3: reusable D20 resolution

`engines/rules/resolution.py` now owns typed `D20Request`, `D20Outcome`, and `ResolutionEvent` models, ability/skill rules, modifier calculations, a one-at-a-time persisted pending roll, and direct `check=TOTAL` resumption. The tool facade delegates `request_check` and `submit_check` to this module. Ordinary combat attacks, damage, initiative, and condition processing are **not** rewritten to use it in this phase; they remain under their current handlers until subsequent integration/testing. The result event is a small returned data record, not a durable event-sourcing system. See [D20 resolution](d20-resolution.md) for constraints and next phases.
