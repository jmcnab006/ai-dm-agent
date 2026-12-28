# Narrative-first gameplay and adventure item tracking

## Intent

The **player is the authority on their character's declared capabilities and
possessions**. The SRD 5.2.1 catalog describes default mechanics; it is not an
allowlist of class features, spells, weapons, or inventory. A human GM or the
players can correct the fiction at any time. The system should not demand proof
that a player has a listed ability, prepared spell, or owned item.

- `item_action` automatically records an unlisted item and accepts an attack,
  equipment declaration, or narrative use. A custom item is not assigned
  invented official SRD rules. Pass `consumed=true` when the player says a
  homebrew item is used up. Known consumables still execute safe effect graphs.
- Known weapons expose their mechanics; ammunition counts are deducted only
  for confirmed shots **when ammunition is already tracked**. A missing
  ammunition entry does not invalidate the player's shot.
- `catalog_action` executes known effects and returns
  `status=narrative_adjudication` for an unknown **player** ability/spell or a
  manual-only spell. The DM then narrates the described effect, without
  pretending an unsupported saving throw or damage graph was executed.
- NPC/monster actions remain subject to their adventure definitions. The
  narrative fallback does not grant monsters arbitrary unidentified abilities.
- Validity checks still protect file integrity: nonnegative quantities, valid
  character and target IDs for state mutations, and effect-handler operations.

## Adventure item data model

Scene placements live in `nodes.<node_id>.items`, distinct from player
inventory. Standard items are referenced **only by name** and resolved against
`rules/srd_5_2_1/items`; custom items live in the adventure file's top-level
`items` registry. No homebrew content is written into the distributable SRD.

```json
{
  "overview": {"title": "Example"},
  "items": {
    "moonstone_compass": {
      "name": "Moonstone Compass",
      "category": "treasure",
      "description": "Its needle points toward the ancient lighthouse.",
      "source": "adventure"
    }
  },
  "nodes": {
    "old_lighthouse": {
      "name": "Old Lighthouse", "read_aloud": "...", "dm_secrets": "...",
      "checks": [], "monsters": [], "exits": {},
      "items": [
        {"name": "Dagger"},
        {"name": "Moonstone Compass", "quantity": 1,
         "location": "Under the stair", "hidden": true}
      ]
    }
  }
}
```

### Parsing and validation

`parse_adventure.py` asks the model to extract all **explicitly described**
items into node placements, and registers unrecognized names into the
adventure-local `items` registry while writing/merging. It does not modify the
SRD. Review extracted placements and hidden status; model extraction can miss
items or hallucinate them.

`validate_adventure.py` audits every **explicit** placement. It exits nonzero
if a name is neither a known SRD item nor a registered adventure item:

```bash
python validate_adventure.py --adventure data/adventure.json
python validate_adventure.py --adventure data/adventure.json --register-items
```

`--register-items` creates missing local definitions and writes the adventure;
it does not create item mechanics. A validator cannot reliably detect an item
mentioned only in free-form `read_aloud` or `dm_secrets` text. Rebuild the
adventure with the updated parser to extract those references first.

## Intellectual property

The base repository's rules catalog should contain only content permitted by
SRD 5.2.1 (CC BY 4.0) and properly attributed. Importers should not copy
unlicensed commercial source-book content into `rules/srd_5_2_1`.
