# Monster combat rules engine (initial SRD 5.2.1 implementation)

The adventure JSON defines each monster's stats and traits. At `start_combat`,
those definitions are **copied** into `party.combat.order` and saved to `party.json`.
The Python engine applies supported rules and returns structured outcomes to
the DM model; the model still narrates and asks players for their own rolls.

## Currently automated

- **Attack criticals:** `roll_monster_attack` rolls twice the damage dice on
  natural 20, but applies the flat modifier only once.
- **Damage:** valid SRD 5e damage types, immunity, resistance (floor division),
  vulnerability, applied in the SRD order. Damage already includes critical dice
  and other preliminary modifiers. The engine does not roll player damage.
- **Undead Fortitude:** automatically triggers on lethal *effective* damage.
  Constitution saving throw = d20 + configured `saving_throws.con`; DC = 5 +
  effective damage. Radiant or critical damage bypasses the save. On success,
  the zombie remains at 1 HP. `damage_type` and `critical` must be supplied for
  lethal hits on creatures with this trait; otherwise the tool returns an error.
- **Regeneration (living monsters):** start-of-turn healing up to max HP;
  `blocked_by` types suppress the next regeneration tick. Zero-HP/troll-style
  continuation is **not yet supported**, because the existing turn scheduler
  skips combatants at 0 HP.
- **Recharge X–6:** a spent action becomes available on a d6 roll of X or above
  at the start of the monster's subsequent turns. `max_uses` models limited-use
  actions, with no automatic recovery on rest yet.
- **Monster action declaration:** `use_monster_ability` validates the active
  monster, expends/recharges resources and optionally rolls damage dice. It
  reports saving throw details; it does NOT roll player saves or apply damage
  to players. The DM must resolve these with player-reported rolls and `update_hp`.
- **Condition immunity:** `apply_monster_condition` rejects immune conditions
  and records allowed condition labels. Duration, advantage, incapacitation,
  targeting, concentration and other condition effects are **not automated**.

## Example: Zombie Sailor (excerpt of a monster inside adventure.json)

```json
{
  "name": "Zombie",
  "hp": 22,
  "ac": 8,
  "dex_mod": -2,
  "attack_bonus": 3,
  "damage_dice": "1d6+1",
  "saving_throws": {"con": 3},
  "damage_immunities": ["poison"],
  "condition_immunities": ["poisoned", "exhaustion"],
  "abilities": [
    {
      "id": "undead_fortitude",
      "name": "Undead Fortitude",
      "type": "passive"
    }
  ]
}
```

An attack that deals 12 slashing damage, **not** from a critical hit, calls:

```json
{"monster_name":"Zombie 1", "damage":12, "damage_type":"slashing", "critical":false}
```

If this reduces that zombie to 0 HP, the engine rolls the Constitution save
against DC 17 (5 + 12), reporting the die roll and whether it stays at 1 HP.
Keep the custom adventure HP of 22; SRD 5.2.1 standard zombie HP is 15.

## Example: generic rechargeable special attack

```json
{
  "id": "fire_breath",
  "name": "Fire Breath",
  "type": "action",
  "description": "Each creature in the cone makes a Dexterity saving throw.",
  "mechanics": {
    "recharge_min": 5,
    "save_ability": "dex",
    "save_dc": 12,
    "damage_dice": "6d6",
    "damage_type": "fire",
    "half_on_success": true
  }
}
```

The DM can call `use_monster_ability` with the active monster name and `fire_breath`.
The tool rolls 6d6 and returns the DC; the DM asks players for saves. **Target
positions, number of targets, line of sight, secondary damage effects, and
application to each player's HP remain manual.**

## Design and extension points

- `state_manager.MonsterAbility` is declarative data. Add ability objects to
  adventure nodes; do not insert Python code into JSON.
- `combat_engine.ABILITY_HANDLERS` is the set of supported passive IDs.
  Unsupported passives fail at combat initialization, rather than being silently
  forgotten. Add a handler in `combat_engine.py` and its validation before
  enabling a new passive ID.
- `combat_engine.apply_monster_damage` is the single location for damage rules;
  `start_monster_turn` is the turn-start hook.
- `tools.execute_tool` handles persistence; engine functions do not write files.
- Avoid editing `party.combat.order` directly while an encounter is active.
  Restart combat to copy newly edited adventure monster templates.
- No general multiattack, full 2024 conditions, reactions, legendary actions,
  concentration, grappling, spellcasting, death saves, timed effects, or
  zero-HP regeneration are claimed in this starter engine.
- This does **not** change the simple player character schema.

Run the tests with `python -m unittest discover -s tests -v`.

## License and sources

This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.

Rules source: https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf

Relevant SRD sections: Damage and Healing (pp. 16–18), monster stat blocks and
recharge rules (Bestiary), and Zombie / Undead Fortitude (p. 343).
