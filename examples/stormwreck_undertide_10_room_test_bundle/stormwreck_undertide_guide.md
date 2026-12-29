# Stormwreck Isle — The Undertide Beacon

**Original 10-room functionality trial** for the `ai-dm-agent` project. This is a standalone side adventure set alongside the *Dragons of Stormwreck Isle* campaign data already in your uploaded repository, not a reproduction of the published dungeon or its text.

## What this is for

This module is designed to deliberately exercise dungeon traversal, the environment sidebar, passive and active checks, story/narration, SRD monster templates, turn order, the generic effects engine, monster defenses, player-declared spells, item catalog lookup, stack/charge accounting, custom adventure loot, equipment draw/stow, and treasure/currency management.

**Player trust remains central.** Nothing requires the DM to reject invented abilities or possessions. Most example actions below are *test prompts*, not compulsory solutions or automatic trigger scripts. The application must still call appropriate tools when it understands player intent.

## Files

- `stormwreck_undertide_10_rooms.json` — **complete adventure.json** with 10 connected rooms, descriptions, private DM notes, checks, monsters, item placements, custom items, and environmental defaults.
- `stormwreck_undertide_test_party.json` — optional **test-only** three-character sheet using the current JSON `"class"` convention and minimal inventory objects.
- This guide — room-by-room test checklist and safe installation instructions.

## Layout and route

```text
01 Breakwater Door
       |
02 Salvage Gearroom
       |
03 Surge Gallery
       |
04 Drowned Watch -- (2 × SRD-template zombies)
       |
05 Salt Infirmary
       |
06 Signal Archive
       |
07 Ash Vault -- (2 × SRD-template skeletons)
       |
08 Drowned Chapel -- (custom Tidebound Warden; negotiation possible)
       |
09 Tide Engine
       |
10 Beacon Heart
```

All adjacent links permit return travel, except the intended entrance to room 1 is outside the 10-room graph. Characters can bypass encounters and puzzles through imaginative roleplaying.

## Safe setup

The app currently reads **fixed paths** under `data/` for the active adventure and party. Work in a **test copy or branch**, and back up any existing campaign state.

From your repository root, after placing the files there:

```bash
cp data/adventure.json data/adventure.json.before-trial
cp data/party.json data/party.json.before-trial

cp stormwreck_undertide_10_rooms.json data/adventure.json

# Option A: start with the dedicated test party
cp stormwreck_undertide_test_party.json data/party.json

# Option B: keep your real party and update only its current_node
# python - <<'PY'
# import json
# p='data/party.json'
# d=json.load(open(p)); d['current_node']='trial_01_breakwater'
# d['combat']={'active':False,'round_num':1,'turn_index':0,'order':[]}
# with open(p,'w') as f: json.dump(d,f,indent=2)
# PY

python validate_rules.py
python validate_adventure.py --adventure data/adventure.json --start trial_01_breakwater
python main.py
```

Use the optional test party if testing the strict current `"class"` character schema. Do **not** apply `parse_adventure.py` to the JSON again; it is already a fully authored module. The parser is exercised separately by exporting/importing the authored Markdown outline or other test inputs.

**To restore your campaign:**

```bash
cp data/adventure.json.before-trial data/adventure.json
cp data/party.json.before-trial data/party.json
```

Session history may also affect the opening story. For a clean test, back up `data/session_history.json` if present and temporarily move it aside before launching.

## Room-by-room test matrix

| Room | Story feature | What to try | Expected application behavior |
|---|---|---|---|
| **01 Breakwater Door** | Exploration, checks, supplies | `I inspect the wheel; Perception=15.` Then collect four torches. | DM narrates check outcomes, registers item pickup, displays outdoor environment. |
| **02 Salvage Gearroom** | Equipment, stacks, custom loot | `Lyra draws her dagger.` `Lyra stows her dagger.` Take 20 arrows, find the Sea-Glass Key. | Equipped toggles; quantities update; custom key remains adventure-local. |
| **03 Surge Gallery** | Environmental hazards, skill checks | Attempt a jump; give `Acrobatics=13`. Close sluice wheel. | DM adjudicates roll, `update_environment` clears hazards when resolved. |
| **04 Drowned Watch** | Initiative, monster defenses, attack shorthand | Start combat, supply player initiative. `Lyra attacks Drowned Sailor 1 with her dagger hit=12 damage=7`. Then attempt radiant and explicit `crit` on separate strikes. | Engine compares attack total with AC, uses piercing from dagger, resolves automatic Undead Fortitude unless bypassed, updates HP and initiative. |
| **05 Salt Infirmary** | Potions, charged tools, healing, narrative spells | Take two potions. Use a Potion of Healing; spend a Healer's Kit use. Declare a healing spell even if not on sheet. | Inventory quantity/uses and HP are updated when a supported effect succeeds; unknown declared spells remain narrative-first. |
| **06 Signal Archive** | Perception, Arcana, clues, non-SRD item | Search the wall; report `Investigation=14`. Take Resonance Lens; improvise a detection spell. | DM uses checks and passive perception, preserves story-only quest item without inventing official mechanics. |
| **07 Ash Vault** | Skeleton defenses, damage types | Attack skeletons with a mace; contrast piercing with bludgeoning. Try poison damage. | Bludgeoning vulnerability and poison immunity evaluated when correctly typed; combat and item interactions persist. |
| **08 Drowned Chapel** | Conversation, monster save, resistances, conditions | Persuade the Tidebound Warden; optionally test cold damage or a condition and a concentration check. | NPC may negotiate instead of fighting; when fought, cold resistance/poison immunity are known; player rolls are supplied by players. |
| **09 Tide Engine** | Puzzle, environment, saves, movement | Set wheels wave→star→sun or invent a solution; try a player-reported Dexterity save when caught in spray. | DM narrates resolution; hazard/lighting state changes; no automatic unreported player dice. |
| **10 Beacon Heart** | Resolution, rewards, persistence | Repair beacon using Resonance Lens or other solution; take Emerald/Medallion, award gold, inspect inventory, save/restart. | Items, coin balance, and environment persist. Unique treasure stays local; session can be resumed. |

### Inline combat shorthand

The application has the inline notation `hit=... damage=...`. Here `hit=` is the **attack roll total**, NOT automatic damage. `damage=` is damage reported by the player.

```text
Lyra attacks Drowned Sailor 1 with her dagger hit=12 damage=7
Lyra attacks Drowned Sailor 1 with her dagger hit=20 damage=11 crit
Mara attacks Ash Skeleton 1 with her mace hit=17 damage=8
```

An unspecified critical flag means a noncritical hit. A named catalog weapon determines damage type where possible; if not specified, the app should use an unambiguous equipped weapon. Example character names are from the optional test party.

### More engine functions to inspect

These are **test actions**, not a requirement to force combat or enforce player permissions:

- `start_combat` / `next_turn` / `end_combat`: two-sailor and two-skeleton encounters.
- `player_attack` / `damage_monster` / `update_hp`: hits, monster HP, player healing and damage.
- `use_monster_ability`: zombie Undead Fortitude should trigger automatically, not through narration alone.
- `combat_event`: apply/remove conditions, saving throws, concentration, and damage-related events in a consensual scenario.
- `catalog_action`: use a known spell (e.g. Burning Hands) against the zombie or an invented spell as narrative fallback.
- `item_action` / inventory changes: potion, healer's kit, daggers, arrows, custom item and equipped flags.
- `modify_currency`: reward coin for reactivating the signal station.
- `move_to_node`: transitions along the ten-room graph; do not move mid-combat.
- `update_environment`: wet walkway, dim archive, hot fissure, stabilized tide engine, relit beacon.

### Intentional limitations

- JSON sets the adventure data and *suggests* gameplay; it does not automatically run a scripted test harness, pick up loot, or grant rewards.
- Player invented items and abilities should be accepted and can remain narrative-only; avoid making up official SRD item mechanics.
- Some advanced effects require manual DM adjudication (range, geometry, concentration, conditions, custom effects).
- All descriptions and custom gear in this side quest are original; the SRD content is referenced via local templates/catalog rather than copied from non-SRD published text.
- Room 8's Warden is **original custom test data**, not a claim about an official Stormwreck Isle monster.

## Data validation performed during preparation

The JSON was parsed with the repository's `AdventureModule` Pydantic model, all ten rooms were reachable, every exit pointed to a known room, all **25** item placements matched either the local SRD item catalog or one of **7** adventure-local item definitions, and the monster templates were resolved by the repository's template loader. This does not establish full end-to-end Textual/UI or LLM behavior.
