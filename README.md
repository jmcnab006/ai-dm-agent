# AI Dungeon Master — D&D 5e Terminal Agent

A stateful, tool-calling AI Dungeon Master for running **structured Dungeons & Dragons 5th Edition adventures** in a terminal. The application combines an OpenAI-powered narrator with explicit Python tools for combat, character changes, inventory, and movement, plus utilities for converting written adventure modules into playable JSON and checking their navigation graph.

> **Implementation status:** This document describes the code currently on the repository's `main` branch (reviewed December 18, 2026). It distinguishes existing functionality from proposed extensions. The project is an experimental DM assistant, **not** a complete D&D rules engine, an official D&D product, or a replacement for a human referee.

## Contents

- [Capabilities](#capabilities)
- [Architecture and data flow](#architecture-and-data-flow)
- [Repository layout](#repository-layout)
- [Requirements and installation](#requirements-and-installation)
- [Quick start](#quick-start)
- [Command-line and in-app reference](#command-line-and-in-app-reference)
- [Running a game](#running-a-game)
- [Adventure conversion and validation](#adventure-conversion-and-validation)
- [Data formats and persistence](#data-formats-and-persistence)
- [OpenAI tools and combat mechanics](#openai-tools-and-combat-mechanics)
- [Python module and function reference](#python-module-and-function-reference)
- [Extending the application](#extending-the-application)
- [Troubleshooting](#troubleshooting)
- [Current limitations and development priorities](#current-limitations-and-development-priorities)
- [Safety, costs, and content](#safety-costs-and-content)

## Capabilities

| Area | Implemented behavior |
| --- | --- |
| Terminal interface | Full-screen [Textual](https://textual.textualize.io/) UI with scrollable story log, fixed action input, and Rich character/combat HUD. |
| AI narration | OpenAI Chat Completions using `gpt-4o`, a context-specific DM system prompt, and tool calling. |
| Story-aware prompting | Injects adventure overview, antagonist motives, goals, current party/combat state, and current scene into the system prompt. |
| Character state | Tracks name, class, HP, max HP, armor class, Dexterity modifier, skill modifiers, and inventory. |
| Combat | Builds initiative order, tracks active turn and round, applies monster damage, updates player HP, and ends combat. |
| Dice | Rolls monster initiative, attack rolls, and basic damage expressions in Python; asks players to roll their own checks/attacks/initiative. |
| Exploration | Loads a graph of room/scene nodes and supports location changes via a tool. |
| Persistence | Saves party state to JSON and a bounded message history to a separate JSON file; restores prior transcript on launch. |
| Adventure ingestion | AI-assisted conversion of `.pdf`, `.md`, and `.txt` into room/scene JSON, including checks, monsters, exits, and campaign overview. |
| Incremental import | Page-range parsing, node prefixes, append mode, and an alternate output path. |
| Adventure QA | Detects broken exits, unreachable nodes, dead ends, one-way paths, and missing overview fields. |
| Adventure repair | Optionally removes broken edges, adds reverse edges, and uses AI to connect disconnected scene clusters. |
| Debugging | Displays tool calls/results with `/debug` or `Ctrl+D`. |

**Not currently implemented:** configurable runtime adventure/party/session paths, a runtime `--model` flag, `/log` and `/nolog` modes, automatic history summarization/compression, robust save slots, multiplayer networking, or a comprehensive rules/spell system.

## Architecture and data flow

```mermaid
flowchart TD
    Source[Adventure PDF / Markdown / text] --> Parser[parse_adventure.py]
    Parser --> Adventure[(data/adventure.json)]
    Adventure --> Validator[validate_adventure.py]
    Validator -->|optional --fix| Adventure
    Adventure --> State[GameState / state_manager.py]
    Party[(data/party.json)] <--> State
    History[(data/session_history.json)] <--> State
    Player[Player input in Textual] --> UI[main.py / DungeonMasterApp]
    State --> UI
    UI --> Prompt[build_system_prompt]
    Prompt --> API[OpenAI Chat Completions]
    UI <--> API
    API -->|tool calls| Dispatcher[tools.py / execute_tool]
    Dispatcher <--> State
    Dispatcher -->|JSON result| API
    API -->|narration| UI
    UI -->|save messages| History
```

**Separation of responsibilities:** The model generates narration and selects which actions to request. Python functions perform state mutations. The `GameState` object binds the adventure graph, party file, and history file; the UI renders their current values. Tool results are passed back to the model so it can narrate the outcome.

### A typical model/tool turn

1. The player submits nonempty text in the UI.
2. `main.py` adds the user message to memory and saves history.
3. `process_dm_turn()` refreshes the system prompt from the current state, then calls the OpenAI API.
4. If the model requests tools, `execute_tool()` handles each request; mutation tools save updated party JSON and the UI refreshes its HUD.
5. Tool results become `tool` messages, and the model is called again until it returns normal narration.
6. The response is sanitized to remove literal node IDs / exit keys, rendered in the story log, and input is re-enabled.

The model can make multiple tool calls in one turn. Network calls execute in a Textual background worker so the interface stays interactive. This is a **synchronous foreground session**, not an autonomous background campaign service.

## Repository layout

```text
ai-dm-agent/
├── main.py                 # Textual UI, DM prompt, API/tool loop
├── state_manager.py        # Pydantic data models and JSON persistence
├── tools.py                # Tool schemas, dispatcher, combat/state actions
├── parse_adventure.py      # PDF/Markdown/text -> adventure JSON
├── validate_adventure.py   # Adventure graph analysis and optional repair
├── requirements.txt        # Python dependencies
├── sample_dungeon.md       # Small example adventure input
├── README.md
├── .gitignore
└── data/
    ├── adventure.json      # Adventure overview and scene graph
    └── party.json          # Active party, position, and combat state

# Created locally at runtime:
data/session_history.json   # Saved conversation; Git-ignored

# Optional, not currently committed:
data/party_template.json    # Used by /newgame if present
```

The runtime paths are currently constants in `state_manager.py`, resolved relative to that Python file, so running the command from another working directory does not change the default data location.

## Requirements and installation

- Python **3.10 or newer** is a sensible minimum for the current code: it uses `str | None` type syntax. A recent Python 3 release is recommended.
- A terminal supporting a full-screen Textual interface.
- An OpenAI API key with access to the configured model and an available API balance.
- Internet connectivity for narration and AI-based parsing/repair. Graph analysis without `--fix` and the in-process tools do not themselves require model calls.

The declared dependencies are:

| Package | Purpose |
| --- | --- |
| `openai>=1.50.0` | Chat Completions, tool calls, and structured-output parsing. |
| `pydantic>=2.0.0` | Validated game/adventure data models and serialization. |
| `rich>=13.7.0` | Formatted tables, status messages, and validation output. |
| `textual>=1.0.0` | Terminal application, widgets, input, and background workers. |
| `python-dotenv>=1.0.0` | Reads an optional `.env` file. |
| `pypdf>=4.0.0` | Extracts text from PDF adventure modules. |

### Install (Linux/macOS)

```bash
git clone https://github.com/jmcnab006/ai-dm-agent.git
cd ai-dm-agent
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Install (Windows PowerShell)

```powershell
git clone https://github.com/jmcnab006/ai-dm-agent.git
cd ai-dm-agent
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### Configure the API key

Create `.env` at the repository root:

```dotenv
OPENAI_API_KEY=your_api_key_here
```

Alternatively export it in your shell:

```bash
export OPENAI_API_KEY='your_api_key_here'
```

The `.env` filename is already in `.gitignore`. Never commit a live API key, campaign secrets, or private player information.

## Quick start

1. Review `data/party.json` and `data/adventure.json`. Ensure `current_node` exactly matches an ID in the adventure's `nodes` map.
2. Check the adventure graph:

   ```bash
   python validate_adventure.py
   ```

3. Start the game:

   ```bash
   python main.py
   ```

4. Type an action, player dialog, or dice result in the bottom input field; press Enter. Press `Ctrl+D` to inspect tool calls. Type `quit` to exit.
5. Run `python main.py` again to restore the stored conversation and current party state.

To enable tool debugging immediately:

```bash
python main.py --debug
```

### Example player interactions

```text
I examine the ruined altar for secret mechanisms.
I rolled 17 on my Investigation check.
Valen rolled 14 initiative; Lyra rolled 19.
Lyra attacks the skeleton with her shortbow. The attack total is 16.
The arrow deals 6 piercing damage.
We take the eastern staircase.
```

These are **natural-language player messages**, not special commands. The DM prompt instructs the AI to ask for a roll and stop instead of rolling player checks itself. Whether a given natural-language action results in the correct tool call still depends on model behavior and encounter context.

## Command-line and in-app reference

### `main.py`

```text
python main.py [--debug]
```

| Argument | Description |
| --- | --- |
| `--debug` | Start with tool-call JSON/debug output enabled. |

`main.py` currently does **not** accept `--session`, `--module`, `--party`, or `--model`. It uses the fixed JSON paths in `state_manager.py` and hard-codes `model="gpt-4o"` in `process_dm_turn()`.

### In-app commands

| Input / key | Behavior |
| --- | --- |
| `quit` / `exit` | Closes the Textual application. |
| `/debug` | Toggles tool-call and tool-result output. |
| `Ctrl+D` | Keyboard shortcut for the same debug toggle. |
| `/newgame` | Deletes saved **session history**, optionally restores the party file from `data/party_template.json`, then exits. |
| Empty Enter | No action and no API request. |
| Other text | Sent to the AI as a player message. |

**Important `/newgame` caveat:** `data/party_template.json` is not included in the checked-in repository. Without it, `/newgame` removes the conversation log but **does not reset party HP, inventory, location, or combat**. Create and maintain your own known-good template if you want full resets:

```bash
cp data/party.json data/party_template.json
```

Make that copy **before** changing the party during play. The current command does not ask for confirmation.

### `parse_adventure.py`

```text
python parse_adventure.py INPUT_FILE [--start-page N] [--end-page N]
                               [--prefix TEXT] [--append] [--output PATH]
```

| Argument | Description |
| --- | --- |
| `INPUT_FILE` | Required PDF, Markdown, or text source. |
| `--start-page N` | First PDF page, 1-based. |
| `--end-page N` | Last PDF page, inclusive. |
| `--prefix TEXT` | Instructs the model to prefix generated scene IDs; useful for chapters. |
| `--append` | Merges generated overview/nodes into existing output instead of replacing it. |
| `--output PATH` | Destination JSON; defaults to `data/adventure.json`. |

For `.md` and `.txt`, PDF page-range arguments are ignored with a warning.

### `validate_adventure.py`

```text
python validate_adventure.py [--adventure PATH] [--party PATH]
                             [--start NODE_ID] [--fix] [--no-bidirectional]
```

| Argument | Description |
| --- | --- |
| `--adventure PATH` | Adventure JSON; defaults to `data/adventure.json`. |
| `--party PATH` | Party JSON used to infer the starting room; defaults to `data/party.json`. |
| `--start NODE_ID` | Explicit starting scene, overriding the party file. |
| `--fix` | Writes automatic graph repairs; may invoke the OpenAI API. |
| `--no-bidirectional` | With `--fix`, skips the general addition of reverse exits. |

A validation run that finds broken exits or unreachable rooms exits with status **1**. Missing overview metadata, dead ends, and one-way exits are reported but do not by themselves make `has_errors` true. Running without `--fix` analyzes without writing changes.

## Running a game

### Initial load

At startup, `GameState()` reads `data/party.json` and `data/adventure.json`, constructs Pydantic models, and resolves the scene whose ID matches the party's `current_node`. If a prior `data/session_history.json` exists and contains messages, the application recreates the visible transcript and appends the saved messages after a newly generated system prompt. Otherwise it displays the adventure's `player_hook` followed by the active node's `read_aloud` text and saves that opening as the first assistant message.

### Exploration

Each node contains a player-facing description, DM-only secrets, checks, monsters, and named outgoing exits. The system prompt tells the narrator not to reveal DM-only material or raw graph keys. When movement is appropriate, the model can request `move_to_node(next_node_id=...)`. On success, the active node and HUD change, and the tool result gives the model the new scene data.

**Current behavior to be aware of:** `move_to_node` checks that the destination ID exists and combat is inactive, but does **not** verify that the destination is one of the current node's connected exits. The graph therefore guides the model rather than enforcing adjacency at runtime.

### Skill checks and player dice

The DM prompt says to identify a skill/DC and stop until the player provides a roll, rather than rolling for players. Stored `Character.modifiers` are available in party state, but the code does not implement a general player skill-check resolution tool. Interpret player results against the adventure's configured checks and the DM's narration with care.

### Combat flow

1. The model prompts players for initiative and stops.
2. After initiative totals are supplied, it may call `start_combat` with a character-name-to-total map.
3. Python rolls monster initiative and sorts all combatants descending.
4. The model follows `turn_index`, calling `roll_monster_attack` on monster turns and `next_turn` to advance.
5. When a monster's attack hits, the model must separately call `update_hp` on the target character; attack rolls alone do **not** change HP.
6. When a player deals damage, the model calls `damage_monster`; when appropriate it advances initiative with `next_turn`.
7. When combat is over, `end_combat` resets the active combat state.

The active combat HUD shows round number, initiative, combatant, HP, AC, and a pointer to the current turn. Dead combatants (HP 0) are styled differently and skipped by `next_turn`.

> This is a lightweight combat implementation. It does not enforce movement, actions/bonus actions/reactions, concentration, spells, conditions, death saves, encounters, or all 5e edge cases.

## Adventure conversion and validation

### Convert an example Markdown adventure

```bash
python parse_adventure.py sample_dungeon.md --prefix shrine --output data/shrine.json
python validate_adventure.py --adventure data/shrine.json --start shrine_01_flooded_vestibule
```

The parser's scene IDs are **AI-generated**. The example `--start` value is illustrative; inspect the generated JSON and use the exact ID the parser actually produced.

### Convert a PDF

```bash
python parse_adventure.py /path/to/adventure.pdf \
  --start-page 1 --end-page 12 --prefix ch1 \
  --output data/adventure.json
```

The PDF reader uses `pypdf` text extraction. Image-only/scanned PDFs, complex page layouts, and tables may yield incomplete or badly ordered text; OCR is **not** implemented. Large books should be divided into manageable batches to respect API context limits and control cost.

### Append more chapters

```bash
python parse_adventure.py /path/to/adventure.pdf \
  --start-page 13 --end-page 25 --prefix ch2 \
  --append --output data/adventure.json

python validate_adventure.py --adventure data/adventure.json
```

In append mode, existing node IDs are supplied as context so new exits can reference earlier scenes. Nonempty existing overview strings are generally preserved, while NPC/faction and campaign-goal lists are combined without duplicates. If a generated node ID collides with an existing ID, the newer node **overwrites** it during dictionary merge. Back up the JSON before repeated imports.

The converter also drops outgoing exits whose target node ID was not defined in either the current result or the preexisting module. This can remove intended links to chapters you have not imported yet.

### Validate, then optionally repair

```bash
# Safe, read-only graph check
python validate_adventure.py --adventure data/adventure.json

# Make a backup before AI-assisted graph modifications
cp data/adventure.json data/adventure.backup.json
python validate_adventure.py --adventure data/adventure.json --fix

# Keep intentional one-way routes while connecting disconnected sections
python validate_adventure.py --adventure data/adventure.json --fix --no-bidirectional
```

The validator uses breadth-first search to find scenes reachable from the start. It also reports broken links, scenes with no exits, paths with no corresponding reverse path, and missing overview fields. Fix mode first removes invalid destinations, optionally creates reverse routes, then requests structured AI suggestions for connecting unreachable clusters, with a fallback connection to the start when necessary.

**Review repairs manually:** An inferred connection can alter the intended story, unlock areas too early, or invent a route. `--no-bidirectional` is not a strict guarantee against *all* added reverse links: the fallback repair path can still add one.

### Important difference between validator and runtime

The validator accepts an arbitrary adventure path via `--adventure` and an arbitrary party path via `--party`. The game itself **does not** currently accept those options. To actually play another adventure, replace the default `data/adventure.json` (and align `data/party.json`), or extend the runtime to accept file paths.

## Data formats and persistence

Pydantic v2 models in `state_manager.py` are the authoritative data schema. JSON files are plain UTF-8, indented on save.

### Adventure file: `data/adventure.json`

```json
{
  "overview": {
    "title": "The Sunken Shrine",
    "backstory": "An ancient shrine was lost beneath the marsh.",
    "player_hook": "The party is hired to investigate disappearances.",
    "main_antagonist_and_motives": "A cult leader seeks a relic.",
    "key_npcs_and_factions": ["The shrine's guardians"],
    "campaign_goals": ["Find the missing travelers", "Recover the relic"]
  },
  "nodes": {
    "shrine_01_entrance": {
      "name": "Flooded Vestibule",
      "read_aloud": "Cold water covers the stone floor.",
      "dm_secrets": "A pressure plate conceals a trap.",
      "checks": [
        {
          "skill": "Investigation",
          "dc": 14,
          "success": "The character notices the pressure plate.",
          "failure": "The trap remains hidden."
        }
      ],
      "monsters": [
        {
          "name": "Skeleton",
          "ac": 13,
          "hp": 13,
          "dex_mod": 2,
          "attack_bonus": 4,
          "damage_dice": "1d6+2"
        }
      ],
      "exits": {"north_door": "shrine_02_altar"}
    },
    "shrine_02_altar": {
      "name": "Altar of Tides",
      "read_aloud": "An obsidian altar stands in a dry chamber.",
      "dm_secrets": "A scroll is concealed behind the altar.",
      "checks": [],
      "monsters": [],
      "exits": {"south_door": "shrine_01_entrance"}
    }
  }
}
```

The example is a **schema illustration**, not a transcription of the repository's existing adventure. `overview` may be omitted when loading legacy flat-node JSON; it receives model defaults. The parser writes the wrapped `{ "overview": ..., "nodes": ... }` format.

| Model | Fields |
| --- | --- |
| `AdventureOverview` | `title`, `backstory`, `player_hook`, `main_antagonist_and_motives`, `key_npcs_and_factions`, `campaign_goals` |
| `AdventureModule` | `overview`, `nodes` (ID → `AdventureNode`) |
| `AdventureNode` | `name`, `read_aloud`, `dm_secrets`, `checks`, `monsters`, `exits` (exit label → node ID) |
| `Check` | `skill`, `dc`, `success`, `failure` |
| `Monster` | `name`, `ac`, `hp`, `dex_mod`, `attack_bonus`, `damage_dice` |

### Party file: `data/party.json`

```json
{
  "current_node": "shrine_01_entrance",
  "combat": {
    "active": false,
    "round_num": 1,
    "turn_index": 0,
    "order": []
  },
  "characters": [
    {
      "name": "Valen",
      "char_class": "Fighter",
      "hp": 12,
      "max_hp": 12,
      "ac": 16,
      "dex_mod": 1,
      "modifiers": {"Athletics": 5, "Perception": 1},
      "inventory": ["Longsword", "Shield"]
    }
  ]
}
```

| Model | Fields |
| --- | --- |
| `PartyState` | `current_node`, `combat`, `characters` |
| `Character` | `name`, `char_class`, `hp`, `max_hp`, `ac`, `dex_mod`, `modifiers`, `inventory` |
| `CombatState` | `active`, `round_num`, `turn_index`, `order` |
| `Combatant` | `name`, `initiative`, `is_player`, `hp`, `max_hp`, `ac`, optional `attack_bonus`, optional `damage_dice` |

Character entries in the `combat.order` array snapshot attributes for initiative and turn management. The `update_hp` tool explicitly synchronizes player HP between the character roster and active combatants. Monster HP in combat lives in `combat.order`, not in the adventure template's `monsters` list.

### Session history: `data/session_history.json`

The session file contains an array of chat messages (`user`, `assistant`, and `tool` roles), excluding the system message. `save_history(messages, max_messages=40)` writes only the last 40 serializable entries, dropping leading `tool` messages from the trimmed slice. System context is recreated from the current party/adventure state at launch and on each player turn.

**Limitations of this history strategy:** It trims by message count, **not by tokens**, and does not summarize past decisions. A cut near tool-call boundaries can leave an incomplete assistant/tool-call sequence even though leading tool-role entries are removed. There is no migration utility for older session formats or multi-session selection.

**Backups:** `data/session_history.json` is ignored by Git, but `data/party.json` and `data/adventure.json` are tracked. Running the game can modify the tracked party file. Store individual campaign copies outside the tracked defaults if you want to avoid accidental commits or cross-campaign overwrites.

## OpenAI tools and combat mechanics

Tool definitions live in the `TOOL_DEFINITIONS` list in `tools.py`. The same module's `execute_tool(name, args, state)` dispatcher handles tool calls and returns JSON-encoded result strings.

| Tool name | Required arguments | Effect / behavior |
| --- | --- | --- |
| `start_combat` | `player_initiatives`: object of name → integer | Creates a combat roster for all party characters and monsters in the active node; rolls monster initiative; sorts descending; saves party. If a character's value is absent, the implementation rolls an initiative value for that player too, despite the prompt's instruction not to roll for players. |
| `next_turn` | None | Advances to the next combatant with HP > 0, wraps initiative order, increments rounds, and saves. |
| `end_combat` | None | Replaces combat state with a new inactive `CombatState`, discarding active combatants. |
| `damage_monster` | `monster_name`, `damage` (integer) | Case-insensitive match against active combatants; subtracts amount from monster HP with a floor of zero; saves. |
| `update_hp` | `character_name`, `delta` (integer) | Adds damage/healing delta to a character's HP, clamps to `[0, max_hp]`, syncs matching player combatant HP, saves. **Negative** delta means damage. |
| `modify_inventory` | `character_name`, `item`, `action`: `add` or `remove` | Adds an item or removes one exact matching entry; saves. Removing a missing item silently leaves the list unchanged. |
| `move_to_node` | `next_node_id` | Changes party location if target exists and combat is inactive; saves; returns destination scene. Does not check current-room adjacency. |
| `roll_monster_attack` | `attacker_name`, `attack_bonus`, `target_ac`, `damage_dice` | Rolls a d20; natural 20 auto-hits and adds a second damage roll; natural 1 misses; returns hit, attack, and damage JSON. Does not alter HP. Provided monster statistics are not cross-checked against the active roster. |

### Dice notation

`_roll_dice(notation)` accepts basic expressions such as `1d6`, `2d8+3`, and `3d4-1`, returning a numeric total. It uses `random.randint()`. The parser is a permissive `re.match()` rather than full-expression validation: unsupported strings return `0`, and trailing text may be ignored. It does not implement advantage/disadvantage, keep/drop dice, rerolls, damage types, or elaborate dice formulas.

A natural 20 currently adds another full damage-expression roll rather than doubling **only damage dice** as standard 5e critical hits typically do. Because the modifier appears in both expression rolls, this can overcount fixed damage bonuses. Treat that as a known rules discrepancy to fix before relying on strict 5e combat adjudication.

### Naming multiple monsters

If multiple creatures in the current room share the same `name`, `start_combat` labels them with numbered display names (for example, `Skeleton 1`, `Skeleton 2`). Use these display names in `damage_monster` calls. The original `AdventureNode.monsters` entries stay unchanged.

## Python module and function reference

### `main.py` — terminal application and AI orchestration

| Symbol | Role |
| --- | --- |
| `build_system_prompt(state)` | Formats adventure overview, goals, party/combat data, and current node into the DM's system instructions. |
| `build_hud_renderable(state)` | Constructs the Rich party table and, when combat is active, a second initiative/combat table. |
| `sanitize_narration(text, state)` | Replaces current exit keys with readable labels and removes raw node IDs from narrative text. A display cleanup, not a security boundary. |
| `DungeonMasterApp` | Textual application class; owns UI state, message list, input handling, and API orchestration. |
| `DungeonMasterApp.__init__(debug=False)` | Initializes debug mode, loads `GameState`, and seeds the conversation with a system prompt. |
| `compose()` | Instantiates header, HUD, scrollable story log, input bar, and footer. |
| `append_story_widget(widget)` | Mounts a message/debug widget in the story log and scrolls to its end. |
| `on_mount()` | Replays history, or displays and records the opening narrative for a fresh session. |
| `refresh_hud()` | Rebuilds the top party/combat display after state changes. |
| `action_toggle_debug()` | Switches debug output on/off; bound to `Ctrl+D`. |
| `on_input_submitted(event)` | Ignores empty input; handles quit/debug/newgame; otherwise queues a DM turn. |
| `process_dm_turn()` | Textual worker loop: API request → tools/results → next request → final narration; catches errors and re-enables input. |

The OpenAI client is created at module import from `OPENAI_API_KEY`. `process_dm_turn()` uses `client.chat.completions.create(model="gpt-4o", temperature=0.7, tools=TOOL_DEFINITIONS, ...)`.

### `state_manager.py` — state and persistence

| Symbol | Role |
| --- | --- |
| `DATA_DIR`, `PARTY_FILE`, `ADVENTURE_FILE`, `SESSION_FILE` | Default filesystem paths. |
| Pydantic classes | Validate adventure, party, monster, skill-check, and combat records. |
| `GameState.__init__()` | Loads party and adventure files. |
| `GameState._load_party()` | Parses the fixed party JSON into `PartyState`. |
| `GameState._load_adventure()` | Parses wrapped adventure JSON; supports legacy flat node-keyed JSON. |
| `GameState.save_party()` | Writes current mutable party state. |
| `GameState.active_node` | Property resolving `party.current_node` against `module.nodes`. |
| `GameState.save_history(messages, max_messages=40)` | Serializes and trims conversation history. |
| `GameState.load_history()` | Returns saved chat messages, or an empty list when there is no session file. |

### `tools.py` — tool schema and state mutations

| Symbol | Role |
| --- | --- |
| `TOOL_DEFINITIONS` | OpenAI function/tool signatures and descriptions. |
| `_roll_dice(notation)` | Dice-expression evaluator for monster attack damage. |
| `execute_tool(name, args, state)` | Name-based dispatcher for eight tools; returns serialized JSON result or error. |

### `parse_adventure.py` — module ingestion

| Symbol | Role |
| --- | --- |
| `ExitEntry` | Structured output schema for one named exit and destination node ID. |
| `ParsedAdventureNode` | Parsed node schema with exit entries represented as a list. |
| `ParsedNodeEntry` | Parsed node ID and node payload. |
| `ParsedAdventure` | Complete structured model response: overview and node list. |
| `extract_text(file_path, start_page=None, end_page=None)` | Reads PDF pages or plain Markdown/text source. |
| `convert_to_adventure_module(raw_text, existing_node_ids=None, prefix="")` | Calls GPT-4o Structured Outputs, converts exits to a dictionary, and prunes unresolved targets. |
| `merge_overviews(existing, incoming)` | Retains existing rich string fields and combines unique list entries. |
| `main()` | CLI parsing, optional old output load, conversion, merging, and JSON output. |

### `validate_adventure.py` — graph QA and repair

| Symbol | Role |
| --- | --- |
| `SuggestedConnection`, `GraphRepairPlan` | Pydantic structured-output models for AI-proposed links. |
| `load_module_and_start(adventure_path, party_path, override_start)` | Loads module and chooses a valid start node, using a fallback when needed. |
| `get_reachable_set(nodes, start_node)` | Breadth-first traversal over valid exit targets. |
| `find_disconnected_roots(nodes, unreachable)` | Finds candidate entry nodes in disconnected areas. |
| `auto_fix_module(module, start_node, make_bidirectional=True)` | Removes broken links, optionally adds returns, AI-links disconnected groups, and returns descriptions of changes. |
| `analyze_graph(module, start_node)` | Produces counts and lists for reachability, missing links, one-way transitions, dead ends, and overview completeness. |
| `main()` | CLI arguments, repair invocation, Rich status tables, and exit codes. |

## Extending the application

The following are developer instructions; they describe **how to implement new capabilities**, not features already exposed through the UI.

### Add an AI tool

Every new game-state action needs **both** an OpenAI tool declaration and an `execute_tool()` implementation. For example, a `grant_gold` action could be added as follows.

In `tools.py`, append a declaration to `TOOL_DEFINITIONS`:

```python
{
    "type": "function",
    "function": {
        "name": "grant_gold",
        "description": "Record a gold reward for a named character.",
        "parameters": {
            "type": "object",
            "properties": {
                "character_name": {"type": "string"},
                "amount": {"type": "integer", "minimum": 0},
            },
            "required": ["character_name", "amount"],
        },
    },
}
```

Then add a corresponding branch inside `execute_tool()`:

```python
if name == "grant_gold":
    amount = args["amount"]
    if not isinstance(amount, int) or amount < 0:
        return json.dumps({"error": "amount must be a nonnegative integer"})
    for char in state.party.characters:
        if char.name.lower() == args["character_name"].lower():
            # Prefer a dedicated `gold` integer field on Character in production.
            char.inventory.append(f"{amount} gold pieces")
            state.save_party()
            return json.dumps({"status": "ok", "character": char.name})
    return json.dumps({"error": "Character not found"})
```

Update `build_system_prompt()` so the model knows when to invoke the tool. For reliable behavior, validate the action against game rules in Python rather than trusting the model's arguments alone, and test its normal, erroneous, and boundary cases. The example above reuses inventory solely to fit the **existing** schema; a proper currency subsystem should use a typed field.

### Add a slash command

Local commands are dispatched in `DungeonMasterApp.on_input_submitted()`, before text is appended to chat history. Add another condition alongside `/debug` and `/newgame`:

```python
if cmd == "/help":
    self.append_story_widget(
        Static("Commands: /help, /debug, /newgame, quit")
    )
    return
```

For scalable command support, consider moving the dispatch table into a dedicated `commands.py` module and registering handler functions, instead of growing a long `if` chain. Local commands should distinguish actions that modify game state from those intended only for interface/help output.

### Implement `/log` and `/nolog` modes

These commands are **not in the checked-in code**. One possible design is to retain a boolean `logging_enabled` state on the app and specify whether a submitted message should become part of persistent chat history. Define the distinction carefully:

- `/log` would enter a mode in which new player submissions and their corresponding DM interactions are persisted.
- `/nolog` would enter a private/out-of-game reference mode in which questions and AI answers are **not** persisted to the campaign log.

Avoid using the live persistent `self.messages` list for `/nolog` prompts without isolating their results: otherwise nonlogged messages may still influence subsequent turns or be saved during the next normal interaction. Implement a separate transient conversation context or a deliberate ephemeral API request, and never persist its tool calls. Decide whether state-mutating tools should be disabled in that mode.

### Support custom session, adventure, and party files

Currently all three paths are module-level constants. A more extensible `GameState` constructor could accept paths:

```python
class GameState:
    def __init__(self, party_path=PARTY_FILE,
                 adventure_path=ADVENTURE_FILE,
                 session_path=SESSION_FILE):
        self.party_path = Path(party_path)
        self.adventure_path = Path(adventure_path)
        self.session_path = Path(session_path)
        # Adapt loader and writer methods to use these instance paths.
```

Then expand `argparse` in `main.py`:

```python
parser.add_argument("--party", type=Path, default=PARTY_FILE)
parser.add_argument("--module", type=Path, default=ADVENTURE_FILE)
parser.add_argument("--session", type=Path, default=SESSION_FILE)
parser.add_argument("--model", default="gpt-4o")
```

This snippet is **illustrative and incomplete**: the app initializer must pass values into `GameState`, all load/save methods must use the instance paths, `/newgame` must reset the selected files rather than global defaults, and the API request must use the selected model. Add startup validation that the selected `current_node` exists in the selected adventure.

### Manage context size and campaign memory

The existing `max_messages=40` parameter limits the **saved** history but not the growing in-memory `self.messages` list of the current process. A more robust design would add:

1. **Recent context:** retain a limited number of recent complete user/assistant/tool-call exchanges.
2. **Campaign summary:** preserve a concise, structured summary of quests, discoveries, NPC relationships, promises, and unresolved clues.
3. **Canonical state:** keep HP, inventory, position, and combat in Pydantic/JSON, not in natural-language memory.
4. **Periodic compaction:** summarize older messages before removing them; preserve valid tool-call/result grouping.
5. **Recovery:** save summaries and message windows atomically, and maintain schema-versioned backups.

Track tokens using API usage metrics or a tokenizer appropriate for the configured model; a message count is not a reliable token budget.

### Extend the adventure schema

Potential fields include treasure/currency, NPC disposition, quests, encounter state, discovered secrets, time tracking, conditions, spell slots, and completed rooms. A safe schema migration requires updating:

- Pydantic models in `state_manager.py` (prefer defaults for optional new fields).
- Parser output schemas and extraction prompts in `parse_adventure.py`.
- Validator checks and any repair rules in `validate_adventure.py`.
- The system prompt, HUD, and applicable tool implementations.
- Existing campaign JSON files and any migration scripts or schema-version numbers.

The parser currently uses GPT-4o to infer monsters or descriptions where source text is incomplete; validate generated content against your chosen 5e rules and the original adventure.

### Suggested testing approach

No automated test suite or CI configuration is present in the reviewed repository. A useful first step is `pytest` tests that instantiate temporary JSON campaigns and cover dice boundaries, initiative order, HP clamping, monster naming, path restrictions, history trimming, graph traversal, and schema compatibility. Mock OpenAI calls so tests do not incur API costs, and add integration tests for tool-call serialization and `Textual` worker behavior. For game-state operations, add negative tests to prove invalid tool inputs cannot corrupt saves.

## Troubleshooting

| Symptom | Likely cause / action |
| --- | --- |
| `OPENAI_API_KEY` / authentication error | Verify environment variable or `.env`, key validity, and model permissions. |
| `ModuleNotFoundError` | Activate the virtual environment and rerun `python -m pip install -r requirements.txt`. |
| `FileNotFoundError` loading party/adventure | Confirm `data/party.json` and `data/adventure.json` exist beside the Python code. |
| `KeyError` resolving `active_node` | `party.current_node` does not match an adventure node ID; correct it before starting. |
| Adventure validator reports unreachable nodes | Inspect exits manually; add intended links or run `--fix` after backing up the JSON. |
| Generated PDF adventure lacks details | Check PDF text extraction and parse smaller page ranges; scanned documents need separate OCR. |
| Duplicate / overwritten chapter node | Check generated `node_id` values and use unique prefixes; append mode overwrites colliding IDs. |
| `/newgame` did not reset HP/location | Provide a clean `data/party_template.json`; without it, only history is deleted. |
| State and story appear inconsistent after restart | Review saved JSON and message history; no built-in transactional recovery or session migration exists. |
| Model gives unexpected action/narration | Enable `--debug` or `/debug` and inspect tool calls; verify JSON schemas, prompt, and current node. |
| API context errors or rising costs | Process shorter modules; add context compaction and a configurable model/token budget. |

## Current limitations and development priorities

These are review findings, **not** features currently delivered:

| Priority | Finding / suggested improvement |
| --- | --- |
| High | **Tool-call history integrity:** truncating a raw 40-message slice can separate an assistant's tool call from its result. Trim complete exchanges and rehydrate message history into a valid API shape. |
| High | **Combat correctness:** fix critical-hit damage so flat modifiers are not repeated, reject negative monster damage, and validate attack actors and target state. |
| High | **Player dice integrity:** `start_combat` silently rolls for characters missing from `player_initiatives`. Require all player totals or explicitly document fallback behavior. |
| High | **Navigation enforcement:** restrict `move_to_node` to outgoing edges from `active_node` unless a separately authorized teleport/override is used. |
| High | **Save isolation:** allow campaign-specific party/adventure/session paths; prevent different games from sharing the same tracked party file. |
| Medium | **Model configuration:** allow model selection from CLI/environment instead of hard-coding GPT-4o in runtime/parser/validator. |
| Medium | **Actual session compaction:** summarize old information and cap in-memory context as well as disk history. |
| Medium | **Out-of-game mode:** implement `/nolog` with isolated ephemeral context and a clear prohibition on state-mutating tool calls. |
| Medium | **Atomic persistence:** write temporary files and rename into place, keep recoverable backups, and version state schemas. |
| Medium | **Graph repair guardrails:** protect intentional one-way routes, review AI-suggested edges before commit, and eliminate unintended reverse edges in fallback repair. |
| Medium | **Validation and testing:** test AI tool arguments, error handling, corrupted JSON, wrong node references, and text extraction edge cases. |
| Low | **UX:** add `/help`, visible model/session identification, named save slots, exportable transcripts, and an in-app room/map view. |

## Safety, costs, and content

- **API billing:** Gameplay, conversion, and AI-based graph repairs can each make paid OpenAI API calls; long adventures and repeated tool loops can substantially increase token use. The exact price depends on your model and account pricing.
- **Data privacy:** Adventure excerpts, party data, and player messages sent in API requests leave the local machine; avoid putting secrets or sensitive personal information in campaigns.
- **Model output:** Generated stats, narrative, connections, and rule outcomes may be mistaken. Treat human review and Python validation as important safeguards.
- **Copyright:** Only import adventure PDFs and other source material you are authorized to process; avoid distributing proprietary adventure conversions without permission.
- **Data integrity:** Back up campaign JSON before parsing, graph repair, manual edits, or `/newgame`.
- **Licensing:** No license file appears in the reviewed repository. Do not assume that the code is open-source licensed merely because the repository is publicly readable; add a `LICENSE` file if redistribution/contribution rights are intended.

---

**Repository:** https://github.com/jmcnab006/ai-dm-agent  
**Reviewed branch:** `main`  
**Documentation review date:** December 18, 2026
