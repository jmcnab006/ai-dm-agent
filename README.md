# AI Dungeon Master — narrative-first D&D 5e terminal agent

A stateful, AI-assisted Dungeon Master for playing Dungeons & Dragons in a terminal. It combines a **story-first, player-trust approach** with structured 2024/5.5e SRD 5.2.1 reference data, a Textual interface, local JSON campaign state, and Python tools for monster mechanics, combat events, inventory, and adventure navigation.

> **Design principle:** Trust the players. Understand the rules. Resolve the mechanics. Tell the story. The app is not a rules referee: characters can declare abilities, spells, and possessions absent from their sheets. Catalog entries inform resolution; they are **not permission lists**. A human GM or other players can correct the fiction.
>
> **Implementation scope:** This is an experimental DM assistant, not a comprehensive implementation of every 2024 D&D rule or spell. Unsupported effects fall back to narrative adjudication; the agent must not claim a mechanical roll occurred if it did not.

## Orchestrated engine architecture (current)

The agent now has a **single orchestrator** and **focused engine prompts** rather than one monolithic system message. `main.py` is a Textual UI entry point; `agent/orchestrator.py` owns model requests, contextual prompt selection, model tool-call loops, state refresh and history persistence. `engines/narrative`, `engines/rules`, and `engines/combat` own tool execution and prompting. `catalogs/registry.py` exposes the versioned JSON catalog. Existing `tools.execute_tool` remains a backward-compatible facade.

- The model receives only the active domain prompts and relevant party/scene/combat state (never the entire spell/monster catalog).
- Player rolls use inline `hit=`, `damage=`, `initiative=`, `save=`, and pending `check=` declarations; administrative `/debug` and `/newgame` remain available.
- Pending encounters block premature movement. The DM asks for player initiative when combat begins; the combat engine rolls monster initiative.
- Unknown player capabilities remain narratively possible and never become invented official rules.

### SRD D20 checks (Playing the Game, phases 1–3)

The new shared resolver in `engines/rules/resolution.py` evaluates ability checks, saving throws and attack rolls with a single typed result contract. `request_check` persists one pending player roll inside `data/party.json`; `submit_check` compares the player's stated **total** to the known DC and records the result without automatically revealing secrets or applying combat damage. Ability modifiers, level-based proficiency, skills, saves, optional Expertise, and advantage/disadvantage cancellation are centralized. A natural 1/20 override applies **only** to attack rolls and only when the natural result is explicitly supplied.

Example: when the DM requests a Perception check, enter `check=17` or `check=17 natural=14`. The program resolves that existing request **locally without an AI call**, persists the outcome, and tells you whether the total met the DC. The resulting discovery or narrative consequence still needs a follow-up adjudication; this phase intentionally does not implement exploration discovery-state transitions. The resolver never rolls for players. Do not use `check=` unless a pending check exists.

### Player-declared spell slots, components and healing

Caster modifiers can now be derived from the existing six ability scores (or explicitly chosen `spellcasting_ability`). Spell slots and components remain player-reported: no automatic deduction or spell availability gate. `catalog_action` returns advisory component requirements and supports `slot_level` plus an optional player-declared `healing` total. Cure Wounds, Healing Word, Mass Cure Wounds and Mass Healing Word have shared-roll, slot-scaled healing effects; other complex resource spells remain manual. See [casting resources and remaining work](docs/casting-resources.md).

### Targeted multi-projectile spells (SRD 5.2.1)

`catalog_action` can resolve **Eldritch Blast**, **Scorching Ray**, and **Magic Missile** in active combat using one explicit declaration per ray/dart. The model or human DM must first confirm range, visibility and any defensive reaction (`targets_confirmed=true`). Each projectile supplies its own `target`, optional `damage`, and (for attack rolls) `hit_total` plus optional natural d20 result. Repeated targets are allowed; a spell is resolved once, not once per target. Eldritch Blast scales with caster level; Scorching Ray and Magic Missile gain projectiles for declared higher-level slots without deducting slots. See [projectile targeting rules and spell coverage](docs/targeting-multiattack.md).

### Executable spell attack example: Fire Bolt

`Firebolt`, `Fire Bolt`, `fire-bolt`, and `fire_bolt` resolve to the same spell.
`rules/srd_5_2_1/spells/fire_bolt.json` now supplies damage effects and
level-scaled cantrip dice. In active combat, `catalog_action` accepts
`hit_total=10` and `damage=8`, checks the target's AC, and applies fire damage
exactly once on a hit. A missing reported attack total requests that roll;
manual spells remain manual. Flammable-object ignition remains a GM decision.
See [spell schema and aliases](docs/spell-json-schema.md) and
[spell attack tool examples](docs/rules-catalog.md).

See **[D20 and pending-action design](docs/d20-resolution.md)** for data contracts, engine boundaries, and the planned follow-on work.

See **[Architecture and migration guide](docs/architecture.md)** for the detailed flow, module boundaries, known limitations and extension rules.

## Contents

- [Install and launch](#install-and-launch)
- [First game and saved data](#first-game-and-saved-data)
- [Playing and combat shorthand](#playing-and-combat-shorthand)
- [Character sheets and unified inventory](#character-sheets-and-unified-inventory)
- [SRD catalogs and custom content](#srd-catalogs-and-custom-content)
- [Building and validating adventures](#building-and-validating-adventures)
- [Combat mechanics and boundaries](#combat-mechanics-and-boundaries)
- [Validation and testing](#validation-and-testing)
- [Troubleshooting and limitations](#troubleshooting-and-limitations)
- [License and reference material](#license-and-reference-material)

## Install and launch

### Requirements

- Python 3.10+ is recommended (the source uses union type annotations such as `int | None`).
- A terminal compatible with [Textual](https://textual.textualize.io/).
- An OpenAI API key, available API credit, and network access for AI narration and adventure conversion.
- Dependencies listed in `requirements.txt` (`openai`, `pydantic` 2, `rich`, `textual`, `python-dotenv`, and `pypdf`).

```bash
# Clone this repository or enter your existing checkout.
git clone https://github.com/jmcnab006/ai-dm-agent.git
cd ai-dm-agent
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, create the environment with `py -m venv .venv` and activate with `.venv\Scripts\Activate.ps1` in PowerShell.

Create `.env` in the project root (or set the variable in your shell):

```dotenv
OPENAI_API_KEY=your_api_key_here
```

Keep `.env` private. Start the app:

```bash
python main.py
# Or show AI tool calls/results immediately:
python main.py --debug
```

The model is currently configured as `gpt-4o` in `main.py`. There are no `--model`, `--party`, `--adventure`, or `--session` CLI options; the program uses the fixed file paths defined in `state_manager.py`.

## First game and saved data

The game reads these files at startup:

| File | What it holds |
| --- | --- |
| `data/party.json` | Character sheets, currency, unified inventory, current room, environment, and active combat state. |
| `data/adventure.json` | Adventure overview, scene graph (`nodes`), scene monsters, item placements, and custom adventure-local item definitions. |
| `data/session_history.json` | Conversation history created/updated during play. |
| `rules/srd_5_2_1/` | Reusable versioned SRD spells, monsters, abilities, and equipment definitions. |

Before launching, ensure `party.current_node` is a key in `adventure.nodes`:

```bash
python validate_rules.py
python validate_adventure.py --adventure data/adventure.json --party data/party.json
python main.py
```

Character and combat state are saved in `party.json`; conversation history is saved separately. Restarting the app reloads them. Make backups of your own campaign files before replacing examples or rebuilding an adventure.

**Reset behavior:** `/newgame` deletes the conversation history and exits. It restores `data/party.json` **only if** `data/party_template.json` exists. To establish a reset snapshot before beginning play:

```bash
cp data/party.json data/party_template.json
```

The reset command has no confirmation prompt. `quit` or `exit` closes the application without resetting the game.

## Playing and combat shorthand

Ordinary input is freeform, for example:

```text
I try to pry the hatch open with my crowbar.
My fighter uses Blademaster to knock the ghoul backward.
I pull a silver dagger from my pack and throw it.
I rolled 17 on my Dexterity saving throw.
The arrow hits for 9 piercing damage.
```

The agent should accept player descriptions and declared outcomes. It need not check whether a named class feature, spell, or item exists on the character sheet. Unknown possessions can be recorded in inventory; unknown powers or spells can be adjudicated in the narrative without being mislabeled as official SRD mechanics. Monsters, by contrast, use their configured abilities and available executable rules.

### In-app commands

| Input | Purpose |
| --- | --- |
| `/debug` or `Ctrl+D` | Toggle model tool-call diagnostics. |
| `/newgame` | Clear conversation; optionally restore `party_template.json`; exit. |
| `quit`, `exit` | Exit the application. |
| Empty Enter | No operation. |

### Inline combat roll declarations

#### Attack results

Type attack totals and damage directly into the story text:

```text
Lyra attacks a zombie with her dagger hit=12 damage=7
Lyra strikes Zombie 1 hit=18 damage=10
Valen swings at Zombie 1 hit=9 damage=6 type=slashing
Lyra attacks Zombie 1 with her dagger hit=20 damage=11 crit
```

- `hit=12` is the player's **final attack roll total**, compared against the monster's AC; it does **not** mean 12 damage or an automatically successful hit.
- `damage=7` is the player-reported damage; it is applied only if the attack hits. The engine does not roll or double player damage again.
- The damage type comes from the named weapon's SRD item entry, or from the **one** equipped item when no weapon is named. An explicit `type=fire` or `damage_type=fire` takes precedence. With multiple equipped weapons and no named weapon, specify the weapon or damage type rather than guessing.
- A stated `crit` or `critical hit` sets `critical=true`; otherwise it is **false**. The reported `damage=` should already include critical dice.
- If a custom weapon is declared but missing from inventory, the engine records it. For homebrew damage not in the SRD catalog, specify `type=...` when needed.
- The parser uses named characters and active-combat monster names (or the sole monster in combat). If multiple monsters are present, name the target explicitly (for example `Zombie 1`).
- This is still a narrative-first interface: the AI chooses the `player_attack` tool, and the engine handles AC, resistance, and triggered monster abilities. No slash combat commands are needed.

You can also report saving throws and initiative inline, or just write them
in plain English:

```text
Lyra initiative=14
Valen con save=16
I end my turn
Lyra casts Magic Missile at Zombie 1 damage=11
```

The spell catalog determines whether an attack roll, saving throw, or automatic
effect is appropriate. No slash combat shortcuts are required or supported.

The parser is implemented in `combat_shorthand.py`. Non-shorthand natural language continues to work as usual. Player dice remain player-reported unless the player explicitly delegates them; monster saves and other implemented NPC rolls are resolved by Python.

## Character sheets and unified inventory

### Minimal character example

The character sheet uses the Pydantic `Character` model in `state_manager.py`. For a campaign, the following is an example character **inside** `party.characters`:

```json
{
  "name": "Valen",
  "full_name": "Valen Brightshield",
  "class": "Fighter",
  "race": "Human",
  "sex": "Female",
  "alignment": "Lawful Neutral",
  "level": 4,
  "hp": 36,
  "max_hp": 36,
  "ac": 20,
  "speed": 30,
  "initiative": 2,
  "perception": 13,
  "inventory": [
    {"name": "Greatsword", "equipped": true},
    {"name": "Dagger", "quantity": 3},
    {"name": "Arrows", "quantity": 20},
    {"name": "Potion of Healing", "quantity": 2},
    {"name": "Healer's Kit", "uses_remaining": 7},
    {"name": "Jade Frog", "value_gp": null, "description": "Found in the crypt"}
  ],
  "currency": {"pp": 0, "gp": 100, "ep": 0, "sp": 0, "cp": 0}
}
```

`name` is the short, stable identifier for inline declarations, tool calls and combat state (for example `"Lyra"`). `full_name` is the complete displayed name (for example `"Lyra Brightblade"`); when omitted in older saves it defaults to `name`. Both forms are accepted when identifying a character. The party HUD displays full names and a Race column. Its Inventory column displays one item per line to avoid long comma-joined strings wrapping awkwardly.

`race`, `sex`, and `alignment` are optional, free-text character descriptors. Character JSON must use `"class"`; Python code accesses the value via `character.class_name`. No `char_class` alias is accepted.

`spell_save_dc` is optional for spellcasters, e.g., `"spell_save_dc": 14`. The engine can use that DC to roll **monster** saving throws for supported spells. The player can report a different DC when appropriate. The sheet is a record, not an ability or spell allowlist.

### Inventory conventions

Inventory is **one list of objects**, not string stacks and not a separate `valuables` list:

- `{"name":"Dagger"}` is valid; missing `quantity` means **1** and missing `equipped` means **false**.
- `quantity` represents stack count; `uses_remaining` represents remaining charges/uses on an item such as a healer's kit.
- Optional `id` distinguishes two unique items or partially used instances of the same item; `description` and `value_gp` describe unique/custom treasure.
- Catalog data supplies standard weapon damage, properties, mastery, range, weight, cost, armor formula, ammunition type, and any supported item effects. Those properties do **not** need to be copied onto the character.
- Unknown and invented item names are allowed. Player-declared possessions can be automatically added through `item_action`; the engine does not invent official mechanics for an item that lacks a definition.
- Coins remain in the separate `currency` object; gems and valuables belong in `inventory`.

The AI has two inventory tool interfaces: `modify_inventory` for quantity/charge bookkeeping, and `item_action` for inspect/equip/unequip/attack/use. Known executable effects, such as a healing potion, can update HP and consume the item. Unknown or narrative-only effects remain for DM adjudication. A declared ranged attack is not rejected just because arrows were not recorded; tracked ammunition can be deducted for confirmed shots.

Inventory is persisted through tools, not by text appearing in the chat transcript. The orchestrator always exposes `modify_inventory` and `item_action` in narrative turns, even when the player simply opens a chest or receives an item as a reward. The narrative prompt instructs the DM to commit an actual pickup, drop, gift, transfer, or purchase with the inventory tool **before** claiming it happened. Seeing or investigating an item is not automatically acquiring it. Draw/stow declarations that match a character explicitly are applied immediately, and the HUD refreshes without waiting for a model reply.

If the HUD has not changed after the DM says something was picked up, launch with `python main.py --debug` (or toggle `/debug`), and look for `TOOL CALL: modify_inventory(...)` plus a `status: ok` result. The saved authority is `data/party.json`. If no tool call was made, the model narrated a change without committing it; if the tool returned an error, the item was not saved. Tools are made available and prompted, but the LLM is not guaranteed to choose a particular tool on every turn.

See [Unified inventory](docs/unified-inventory.md) and [Narrative-first gameplay](docs/narrative-first.md).

## SRD catalogs and custom content

The reusable base catalog is versioned to **2024/5.5e SRD 5.2.1**:

```text
rules/srd_5_2_1/
├── abilities/         # Reusable triggered features/effect graphs
├── items/             # Equipment and item mechanics
├── monsters/          # Monster templates / stat blocks
└── spells/            # Executable and manual-reference spell definitions
```

Validate all entries with `python validate_rules.py`. Catalogs are local JSON files: supported definitions can be added without Python changes, but entirely new mechanics may require additional generic handlers. Some spells are marked `manual`; the agent must use narrative adjudication rather than claim those effects were executed automatically.

The `effect_handlers.py` operation vocabulary includes `apply_damage`, `modify_damage`, `set_damage`, `get_damage`, `apply_condition`, `modify_condition`, `remove_condition`, `apply_advantage`, `apply_movement`, `set_effect`, saves, healing, defenses, and resources. Some handlers only **track** a status: movement tracking is not a spatial map, and advantage bookkeeping does not automatically change every legacy attack path.

### Referencing a reusable monster

An adventure scene may include a monster template with explicit overrides:

```json
{"template": "zombie", "name": "Drowned Zombie Sailor", "hp": 28}
```

A full monster definition can contain size, creature type, alignment, ability scores, derived modifiers, senses, speeds, saves, structured attacks, special abilities, and narrative data. A missing ability score defaults to **10** (modifier +0); a missing **save override** is derived from the corresponding ability score, **not automatically +0**. Explicit save bonuses take precedence. The older XML zombie and 2024 SRD zombie must not be treated as the same edition of the stat block.

`monster_compendium.py` provides the richer schema. Not every rich monster field is yet carried through or enforced in the runtime combat state; the current combat projection remains intentionally compatible with earlier game logic.

For **local review** of your own properly sourced Fight Club XML file:

```bash
python import_fightclub_monsters.py /path/to/Compendium.xml \
  --output data/imported_monsters
```

Imports are labeled legacy and do **not** silently become 2024 SRD creatures. Do not redistribute non-SRD commercial source-book text merely because an XML repository is publicly available. See [Monster compendium](docs/monster-compendium.md).

### Where homebrew belongs

- The distributable `rules/srd_5_2_1/` catalog is intended for content permitted by SRD 5.2.1 and its license.
- Custom scene loot and descriptions belong in `data/adventure.json` under the top-level `items` registry.
- Player-invented possessions belong in `party.characters[].inventory`. They need not be promoted to the official SRD catalog.

## Building and validating adventures

`parse_adventure.py` converts `.md`, `.txt`, or text-extractable `.pdf` material into the adventure graph. The AI parser attempts to identify explicitly described items and assign each to a scene; known SRD items resolve by name, and unknown items are registered **locally in the adventure**, not in the SRD catalog.

### Build from Markdown

```bash
python parse_adventure.py sample_dungeon.md \
  --prefix shrine --output data/adventure.json
python validate_adventure.py --adventure data/adventure.json
```

### Build from PDF or chapters

```bash
python parse_adventure.py /path/to/adventure.pdf \
  --start-page 1 --end-page 25 --prefix ch1 \
  --output data/adventure.json

python parse_adventure.py /path/to/adventure.pdf \
  --start-page 26 --end-page 50 --prefix ch2 --append \
  --output data/adventure.json
```

`--append` merges scenes, overview information, and custom item records with the existing output. Page numbers are 1-based and inclusive. The parser uses an OpenAI API call and can miss or misinterpret loot and locations—**review generated item placements** and hidden-item flags before play.

### Adventure item model

A standard SRD item can be placed by name; a unique custom item also has a definition at the top level:

```json
{
  "items": {
    "moonstone_compass": {
      "name": "Moonstone Compass",
      "category": "treasure",
      "description": "Its needle points to the lighthouse.",
      "source": "adventure"
    }
  },
  "nodes": {
    "old_lighthouse": {
      "name": "Old Lighthouse",
      "read_aloud": "An abandoned tower overlooks the sea.",
      "dm_secrets": "The compass is hidden beneath a stair.",
      "checks": [],
      "monsters": [],
      "exits": {},
      "items": [
        {"name": "Dagger"},
        {"name": "Moonstone Compass", "location": "Under the stairs", "hidden": true}
      ]
    }
  }
}
```

This is an **illustrative excerpt**, not a complete campaign; add `overview` and the remaining connected scenes in a real module. The party's `current_node` must match an actual node key.

### Validate or repair

```bash
# Read-only checks of scene connections, reachability, and explicit items.
python validate_adventure.py --adventure data/adventure.json

# Register explicit items absent from the SRD and local adventure registry.
python validate_adventure.py --adventure data/adventure.json --register-items

# Optional AI-assisted graph repairs; review the changes afterward.
python validate_adventure.py --adventure data/adventure.json --fix

# Choose an explicit starting node when the party file belongs to another game.
python validate_adventure.py --adventure data/adventure.json \
  --start old_lighthouse
```

`--register-items` and `--fix` **write to the adventure file**; make a backup if you want to preserve the source. `--fix --no-bidirectional` avoids indiscriminately adding return exits. Without these flags, validation is read-only. An unregistered explicit scene item causes validation to fail. The validator does **not** scan arbitrary story prose for every item; the parser must first extract items into `nodes.<id>.items` for the validator to check them.

See [Narrative-first adventure items](docs/narrative-first.md).

## Combat mechanics and boundaries

The DM selects monster actions from the adventure and SRD catalog. Python resolves implemented mechanics such as damage defenses, Undead Fortitude, rolls for monsters, concentration, conditions, duration tracking, recharge, and some catalog-based spells and consumables. The AI then narrates the result. Player-supplied totals are trusted.

Important boundaries:

- `damage_monster` assumes a **noncritical** hit unless `critical=true` is explicitly supplied; provide a damage type for reliable resistance and Undead Fortitude handling.
- `catalog_action` can execute supported spell/ability effect graphs. Unknown **player** abilities and manual-only spells get a narrative fallback; an unknown **monster** ability is not automatically granted.
- `combat_event` supports structured conditions, saves, action/reaction records, Multiattack, strikes, death saves, and spell events, but it does not fully model line of sight, grid position, all spell-specific rules, or every condition interaction.
- Legacy combat tool paths remain for compatibility and do not all enforce the same mechanic pipeline; an attack declaration is not always a complete damage-and-HP transaction.
- The DM can honor player-described exceptions and homebrew. The rules engine still protects basic data consistency (such as valid targets for state mutation and nonnegative inventory quantities).

Details: [Combat engine](docs/combat-engine.md), [Combat events](docs/combat-events.md), [Combat shorthand](docs/combat-shorthand.md), and [Rules catalog](docs/rules-catalog.md).

## Validation and testing

After changing a catalog, game schema, parser, or engine:

```bash
python validate_rules.py
python validate_adventure.py --adventure data/adventure.json
python -m unittest discover -s tests -v
python -m compileall -q main.py state_manager.py tools.py \
  combat_engine.py combat_events.py combat_shorthand.py \
  catalog_actions.py effect_handlers.py rules_catalog.py \
  monster_compendium.py inventory.py adventure_items.py \
  parse_adventure.py validate_adventure.py
```

If you are applying a patch before committing:

```bash
git apply --check /path/to/change.patch
git apply /path/to/change.patch
git diff --check
```

Tests and compilation do not replace an interactive campaign smoke test. Suggested manual checks: use an unknown item, consume a healing potion, attack with an equipped weapon, report a normal versus critical zombie hit, cast a catalog spell, advance a combat turn, close the app, and reopen to verify persistence.

## Troubleshooting and limitations

| Symptom | What to check |
| --- | --- |
| `OPENAI_API_KEY` missing | Configure `.env` or export the variable before running. |
| Startup cannot find a room | Ensure `party.current_node` exists in `adventure.nodes`. |
| Adventure validation reports item errors | Run `--register-items` for *explicit* placements; review custom item definitions. |
| Unknown spell or item has no automatic mechanics | Narrative adjudication is expected; only definitions with supported effect graphs execute. |
| Imported XML monster behaves unexpectedly | XML may use older-edition stats; verify `ruleset`, save bonuses, and catalog template. |
| `/newgame` did not reset HP/inventory | Create `data/party_template.json` before play; reset otherwise clears only conversation history. |
| `git apply` fails | Patches require the exact prior file versions. Inspect `git status` and the target file rather than forcing a mismatched patch. |
| Tool outcomes diverge from narration | Use `/debug` to inspect the actual tool arguments/results; the agent is still experimental. |

**Not yet implemented end-to-end:** full spatial combat, all 2024 weapon mastery effects, strict equipment proficiency, spell preparation and slots, arbitrary spell effects, every monster special action, and universal automatic synchronization between every legacy combat tool. These are deliberate scope boundaries, not reasons to reject creative player declarations.

## License and reference material

This work includes material taken from the System Reference Document 5.2.1 ("SRD 5.2.1") by Wizards of the Coast LLC and available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.

- Official SRD PDF: https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf
- Content and licensing for any non-SRD adventure, imported bestiary, homebrew, or other book material must be evaluated separately.
- The application makes OpenAI API requests that may incur usage costs. Never put API keys in a public repository.

### Armor Class adjustments

The saved character `ac` remains authoritative. Equipping or stowing an item with an additive `armor.ac_bonus` in the JSON item catalog applies only the difference in active bonuses; repeating the same equip/stow is idempotent. Bonuses in a named equip slot count only once (highest bonus), so two shields don't stack. Active player combatants are updated simultaneously. Base AC from worn armor, spells, class features and custom items are deliberately not inferred.

The rules tool `modify_ac` provides an explicit override for effects and rulings: `{"character_name":"Mara","delta":-2}` or `{"character_name":"Mara","ac":15}`. Specify exactly one of `delta` or `ac`. Do not manually apply a bonus that equipment already adjusted. Temporary bonuses need a reversal when their effect ends; this change does not yet automate their expiration.

### Updating all SRD 5.2.1 spells and monsters

The repository includes **339 spells and 330 monster stat blocks** extracted from
the official 364-page CC BY 4.0 SRD 5.2.1 PDF. The source-specific, offline
importer `import_srd_521.py` can reproduce these canonical JSON records and
validates coverage before installation. Read
[docs/srd-5.2.1-catalog-import.md](docs/srd-5.2.1-catalog-import.md) for
commands, attribution, and manual-review requirements. The importer never
substitutes guessed mechanics for missing source data.

### Complete SRD 5.2.1 item definitions

The SRD item catalog has a versioned JSON Schema at
`rules/schema/item.schema.json`. The import includes standard equipment and
named Magic Items A–Z, with source descriptions, costs/weights when specified,
rarity and attunement metadata when specified, and preserved existing curated
mechanics. See [`docs/item-schema-srd-5.2.1.md`](docs/item-schema-srd-5.2.1.md)
for compatibility, coverage, CC BY 4.0 attribution, and manual-adjudication
boundaries. Reproduce from the official local PDF with
`python import_srd_521_items.py ~/Downloads/SRD_CC_v5.2.1.pdf`.

### Spell name aliases and hidden containers

Spell lookups ignore word separators and punctuation: `Firebolt`, `Fire Bolt`, and `fire-bolt` resolve to the same `fire_bolt` JSON ID. This also applies to `catalog_action` tool IDs. The spell still follows its catalog's executable/manual resolution status; spelling normalization by itself does **not** automate manual effects.

Adventure items can include `container` (e.g., `"container": "Waterproof chest"`). The narrative context marks those items as DM-only until characters open or otherwise see inside that container. Inspecting a chest for traps does not reveal its contents or automatically pass an active check. The game still relies on the model to honor disclosure rules; comprehensive persistent discovery states are a future improvement.

### SRD 5.2.1 spell-effect coverage expansion

Eight additional SRD spells now have executable effect graphs: Acid Splash, Sacred Flame, Poison Spray, Inflict Wounds, Hellish Rebuke, Circle of Death, False Life, and Heal. Damage cantrip scaling is shared across both spell attacks and saving-throw spells. Spells flagged `executable_base_level_only` return manual adjudication when passed a higher `slot_level`, rather than silently under-damaging an upcast spell. Self-only spell effects reject arbitrary targets. The rest of the catalog remains available for reference and narrative rulings.

See [the spell-effect implementation and migration roadmap](docs/spell-effect-expansion.md) and [the full spell automation audit](reports/spell_effect_coverage.md). Rebuild the audit with `python scripts/audit_srd_spell_effects.py`.

### AI-assisted narrative spell effects (`dm_adjudication`)

The effect graph now supports a **bounded, non-mechanical** `dm_adjudication`
operation for spells that require the DM to reason about scene facts. The
first curated examples are **Detect Magic**, **Locate Object**, **Charm Person**,
and **Minor Illusion**. They still do **not** automatically grant discoveries,
change NPC attitudes, apply spell conditions, resolve saves, or alter game world
state. The model must make a grounded judgment or report `uncertain`; later
mechanical changes must use their existing authorized tools.

A supported entry uses `"resolution": "effects"` with exactly one operation:

```json
{
  "op": "dm_adjudication",
  "category": "discovery",
  "instruction": "Determine which established magic effects are detectable within the spell's limits."
}
```

When `catalog_action` is invoked during exploration or combat, the engine
creates a `pending_dm_adjudication` request containing a unique ID, spell text,
scene ID, actor, target, and concise adjudication instructions. The existing
model tool loop can then call `submit_dm_adjudication` with the exact ID,
`outcome` (`no_effect`, `partial`, `success`, or `uncertain`), and `summary`.
The request and last result are persisted in `data/party.json`. A duplicate
pending request or an attempt to resolve after changing rooms is rejected.

The operation is intentionally **single-step and non-mutating**. Chaining it
with HP/condition effects or using it in nested effect branches is not yet
supported by the spell executor: doing so would require atomic suspension and
resume of a partly executed effect graph. The next phases should add a trusted
discovery-fact store, world-state transitions, concentration/duration lifecycle,
and a full save-and-resume effect interpreter. The `summary` is bounded and
validated structurally, but not semantically verified against the adventure:
the AI must be instructed not to invent facts, and `uncertain` is the safe
outcome if the adventure lacks enough information.

See `docs/dm-spell-adjudication.md` for the API, test cases, and limitations.

### Character schemas and sustained effects

All four core data types have schemas in `rules/schema/`. The character schema now follows the saved `state_manager.Character` format and permits custom classes/species instead of restricting to SRD example enums. Combat now supports a generic `start_persistent_effect` operation and persistent combatant effect instances, with owner-turn expiry, concentration linkage, and explicit save/delayed-damage due events. The HUD displays conditions, active effects, and concentration in one compact **Effects** column. **Due events do not automatically apply delayed damage or invent player rolls.** Validate saved character records with `python validate_rules.py --party data/party.json`. See `docs/persistent-effects-design.md` for limitations and the phased 77-spell rollout.

### Canonical character sheet fields

Character validation uses the enums in `rules/schema/character.schema.json`
for alignment, hit dice, proficiency bonus, armor training, spellcasting ability,
and feature recharge. Class, subclass, and species remain open-ended. Legacy
character aliases (`perception`, `dex_mod`, `modifiers`, `char_class`) are rejected;
update saved party JSON rather than relying on migration fallbacks. See
`docs/character-schema.md` and validate with `python validate_rules.py --party data/party.json`.

### Summoned creatures and spell-created world effects

Use `conjuration_action` with `op=summon` for **Animate Dead** (`skeleton` or
`zombie`, one at level 3) and **Create Undead** (`ghoul`, at most three at level
6). These use exact SRD monster templates, persist their HP and identity in
`party.conjurations`, and join combat as **DM-run nonplayer monsters**. Players
can direct them using `op=direct`, but the DM chooses their legal actions from
their source stat blocks. Uncommanded controlled undead Dodge and avoid harm.
The player/DM must confirm materials, eligible corpses/bones, time of day,
placement and commands; the engine does not deduct spell slots or inventory.
Twenty-four-hour control and new casting to reassert it currently require DM
tracking; `op=release` marks an undead creature independent.

SRD 2024's *Conjure Animals*, *Conjure Celestial*, *Conjure Elemental*,
*Conjure Fey*, *Conjure Minor Elementals*, and *Conjure Woodland Beings* do
**not** summon independent bestiary monsters. They can be recorded as `zone`
creations with `op=create`, but their repeated saves, damage, geometry, and
concentration duration need DM adjudication. *Create Food and Water* and
*Create or Destroy Water* produce `resource` records with declared placement.
*Animate Objects* and *Summon Dragon* require their spell-specific stat blocks
(the latter is printed with the spell), so no substitute monster is fabricated.
*Plane Shift* and *Teleport* remain DM-adjudicated travel, never automatic
scene transitions. Full coverage and limitations are in
`docs/conjurations.md`.

### Area spells, chaining and delayed damage

`catalog_action` now supports DM-confirmed area allocations (`areas`), split
area damage (`area_damage`), Chromatic Orb attack chains with individual d8
faces (`chain`), and Acid Arrow's one-shot delayed damage. Geometry and
reactions remain DM-confirmed; target lists are never guessed. Deferred damage
is persisted and applied **exactly once** using `resolve_pending_damage` after
its target-turn trigger. See [Area/chain/delayed spell guide](docs/area-chain-delayed-spells.md)
for precise tool payloads, accepted mechanics and limitations.

### Persisted effect-event queue (recurring and delayed effects)

Combat now saves a single `combat.effect_events` queue with unique event IDs,
`pending`/`resolved`/`dismissed` status, target, source effect, turn token, and
explicit saving-throw/damage requirements. Turn progression emits due events but
**never** invents player dice, automatically applies outstanding damage, or
assumes a creature occupies a spell's area.

The DM can resolve a due event using `resolve_effect_event` with its `event_id`,
optional `target` verification, `player_total` (player-reported saving throw),
`damage` (reported per-trigger damage when not preset), or `dismiss=true` when
confirmed inapplicable. A completed event cannot be applied again. The earlier
`resolve_pending_damage(target,event_id)` tool still works for simple Acid Arrow
due damage and now uses this same queue. For examples and boundaries, see
`docs/effect-event-queue.md`.

### Phased combat turns and effect event resolution

Combat now saves an explicit `start_turn → active_turn → end_turn` lifecycle.
`combat_event` supports `operation="phase"` with `phase="active_turn"` or
`phase="end_turn"`, and `operation="move"` with a positive `distance` in feet.
Actions, Bonus Actions, and movement segments can occur in any legal order
within the active window; off-turn reactions retain their own budget. Start-
and end-of-turn effects generate acknowledged queue events once. `next_turn`
waits for pending save/damage events before proceeding. See
[`docs/effect-event-queue.md`](docs/effect-event-queue.md) for tool examples,
turn-phase rules, and the remaining reaction/geometry limitations.

### Predeclared combat reactions

Reaction preferences are saved on each character (`reaction_policies`) and validated by `rules/schema/character.schema.json`. They never grant spell access or automatically spend spell slots. Use `/reactions Eryn`, `/reaction Eryn Shield auto hit prevent_hit`, `/reaction Eryn Counterspell ask spell min=3`, or `/reaction remove Eryn Shield hit` in the Textual chat. Quoted names support spaces. Custom reaction names are allowed; modes are `auto`, `ask`, `manual`, and `off`. `manual` and `off` never pause the game. See `docs/reaction-policies.md` for the bounded interrupt lifecycle and limitations.

### Executable spell integration and catalog audit

`catalog_action` now performs deterministic predeclared reaction preflight for executable spells and incoming spell-attack hits, without asking when no eligible policy matches. It also supports safe player-targeted healing, temporary HP and persisted buff effects outside combat, and it tracks concentration-linked modifiers across exploration and encounters. See [`docs/catalog-spell-integration.md`](docs/catalog-spell-integration.md). The complete per-spell inventory is [`reports/spell_effect_contracts.md`](reports/spell_effect_contracts.md); regenerate using `python scripts/audit_spell_effect_contracts.py`. Spells still marked `manual` require later rule-by-rule work rather than guessed automation.

### Manual spell effect priority audit

Run `python scripts/audit_manual_spell_priorities.py` to generate the complete
per-spell Group 1/2/3 implementation queue in
`reports/manual_spell_priorities.md` and `.csv`. Groups are engineering
estimates derived from current effect operations and SRD catalog descriptions;
Group 1 is *not* a promise of automatic handling until the spell has an
executable, tested effect graph. Flame Strike is the first conversion and uses
one DM-confirmed area with separate fire/radiant components.

### Group 1 spell-effect conversion

The 23 original Group 1 manual spells are now registered with catalog effect
graphs. Generic persistent statuses support typed capabilities, caster-relative
expiry, reversible defense modifiers, selected damage types/skills, and no-healing
restrictions. Use `catalog_action` with `effect_choice` when the spell requires a
player-selected skill or damage type. The DM must still adjudicate area geometry,
movement, information effects and any player-reported bonus dice.

See `docs/group1-spell-effects.md` and regenerate the remaining-manual priority
report with `python scripts/audit_manual_spell_priorities.py`.

### Exploration clock and Group 2 condition effects

Use `advance_exploration` for searches/movement/time-consuming actions; ordinary dialogue costs no time. Scene transitions advance one minute unless the DM supplies a confirmed duration. Resistance damage reduction is DM-rolled (1d4 once per turn). Hold Person, Hold Monster, and Blindness/Deafness now use the persistent event queue for end-turn repeated saves. See `docs/group2-clock-and-conditions.md`.

### Group 2 — Source-owned StatusEffects

Bane, Slow, and Entangle use generic persisted status modifiers, restrictions,
terrain and action-based escape checks. `catalog_action` remains the primary spell
entry point. See `docs/status-effects.md` for declared targeting, DM-rolled
monster penalties, confirmation of difficult-terrain movement and escape rules.

### Behavioral StatusEffects (Group 2)

Fear, Confusion, and Compulsion now use source-owned status instances and the
persistent effect-event queue. The behavior and conditional saving-throw
contracts, bonus-action direction controls, and remaining DM confirmations are
documented in [docs/group2-behavior-status.md](docs/group2-behavior-status.md).

### Cantrip audit

Run `python scripts/audit_cantrips.py` to review all 27 SRD 5.2.1 cantrips. The report separates executable mechanical effects from partial effects, bounded DM-adjudication, and unsupported mechanics. Adjudicated utility cantrips do not mutate world objects or create persistent timers automatically. See `reports/cantrip_effect_audit.md`.

Persistent object light and time-limited equipment modifiers: see [docs/object-light-equipment-effects.md](docs/object-light-equipment-effects.md).

### Cantrip contract verification

Run `python scripts/verify_cantrip_contracts.py` to validate all 27 SRD 5.2.1
cantrip catalogs and regenerate `reports/cantrip_verified_contracts.md`.
The check verifies the registered damage types, concentration flags and
schema-supported effect definitions; separate regression tests cover
concentration replacement between character effects and environmental lights,
combat HUD status, duration expiry and player-declared damage types.
Timed *narrative-adjudication* cantrips still need approved, typed world-object
persistence to display their ongoing results; see the report for limitations.

### Character resources and rests

Use `modify_character` for explicit DM-authorized edits to mutable character
resources, never `modify_inventory`. The `targets` parameter is either `"all"`
or a list of character names. For example, to restore all party HP without
assuming a rest:

```json
{"attribute":"hp","operation":"restore","targets":"all","reason":"DM-authorized recovery"}
```

Use `take_rest` for declared short or long rests. Short rests advance one hour,
recharge tracked short-rest features and spend only player-declared Hit Dice;
long rests advance eight hours, restore HP and all spent Hit Dice, reduce
Exhaustion by one, and recharge tracked features. Both advance the exploration
clock and expire timed effects. A combat encounter or a character with 0 HP
prevents starting a rest. Class/spell resources without machine-readable usage
fields remain under the player honor system, rather than being fabricated.

Explicit party chat declarations (`/rest short`, `/rest long`, `the party takes a
short rest`, `we take a long rest`) are handled locally and persisted. A proposed,
questioned, interrupted or individual rest requires DM adjudication. Legacy
`update_hp` calls now use the shared character resource resolver.
