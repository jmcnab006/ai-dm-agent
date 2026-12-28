# Unified inventory / SRD 5.2.1 item catalog

## Character sheet

Standard item mechanics belong to `rules/srd_5_2_1/items/*.json`, never to individual character sheets. A valid owned item is as small as:

```json
{"name": "Dagger"}
```

`quantity` defaults to **1** and `equipped` defaults to **false**. Example:

```json
"inventory": [
  {"name": "Greatsword", "equipped": true},
  {"name": "Dagger", "quantity": 3},
  {"name": "Longbow", "equipped": true},
  {"name": "Arrows", "quantity": 20},
  {"name": "Healer's Kit", "uses_remaining": 7},
  {"name": "Potion of Healing", "quantity": 2},
  {"name": "Uncut Emerald", "value_gp": null, "description": "Found in the crypt"}
]
```

There is **no separate `valuables` field**. Currency remains `character.currency`. Custom treasure appraisals (`value_gp`), descriptions, and IDs may be stored on the instance; standard item price, damage, effects, armor, mastery, weight, etc. are read from the catalog. Unknown custom items are allowed but have **no automatic combat effect**.

An optional instance `id` disambiguates two separately charged kits or individually described objects. A charged kit is one item; add a second kit as another entry, then assign distinct IDs if needed. No automatic migration utility is included. The bundled `data/party.json` was updated as an **example** to the new format, preserving its previous characters and known treasure data. Protect any local campaign edits before applying patches that touch this file.

## Catalog

`ItemCatalog()` validates and loads JSON definitions from `rules/srd_5_2_1/items/`. Items are found by case-insensitive name, ID or alias. New definitions can be added without code changes if they use existing properties and effect operations. A weapon supplies damage, mastery, reach/range, and ammunition type; armor supplies base AC/formula; consumables can declare supported `effect_handlers` effects (such as `restore_hp`). A manual-only effect must not be automatically resolved.

Example catalog use:

```python
from inventory import catalog
print(catalog().get('Dagger').damage)  # {'dice': '1d4', 'damage_type': 'piercing'}
```

## Tool integration

- `modify_inventory` — add/remove ordinary stacks; spend charges for items with no executable effect.
- `item_action inspect` — view resolved catalog properties without storing them in the character.
- `item_action equip/unequip` — track owned equipment. Armor previews are *informational* and do not overwrite character AC, as training, magic, and class features may matter.
- `item_action attack` — retrieve the weapon's data and, for a confirmed fired shot, decrement the matching ammunition. It does **not** invent player attack rolls, proficiency, hits, targets, or damage.
- `item_action use` — execute existing generic effect handlers for effect-bearing consumables (initially Potion of Healing, `2d4+2` restoration), synchronize HP, and then consume the item. Healer's Kit tracks charges, but stabilization remains adjudicated by the DM. Manually adjudicated gear must be resolved by the DM before separately recording consumption.

In active combat, Potion of Healing spends the actor's Bonus Action, and Healer's Kit use spends the actor's Action, following the supported 2024 action economy. A failed action rolls back both item and action state.

**Limits:** Weapon mastery mechanics, training prerequisites, range/LOS, firing action budget, ammunition recovery, encumbrance, magic bonuses, resistance interactions and inventory containers are not fully automated by this patch. `item_action attack` is a declaration and ammo bookkeeping operation, not a replacement for the existing combat attack resolver. This is the *initial* equipment connection, not full combat equipment enforcement. To fully unify attacks, route this declaration through one authoritative attack resolver in a subsequent patch.

## Reference and attribution

This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.

Item figures were selected from the SRD 5.2.1 equipment tables and examples. Supplementary non-SRD treasure examples in this catalog have no canonical valuations or executable rules. Some included entries (such as custom treasure names) are placeholders, not official SRD items.
