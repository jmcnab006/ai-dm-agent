# Character schema and automatic passive Perception

The `Character` model in `state_manager.py` loads character entries from
`data/party.json`. Only `name`, `class`, `hp`, `max_hp` and `ac` are required.
The application still uses the honor system for player-rolled attacks, checks,
saves and initiative, with one deliberate exception: passive Perception.

## Minimal character

```json
{
  "name": "Valen",
  "class": "Fighter",
  "race": "Human",
  "sex": "Female",
  "alignment": "Lawful Neutral",
  "level": 4,
  "hp": 36,
  "max_hp": 36,
  "ac": 20,
  "speed": 30,
  "passive_perception": 13,
  "inventory": ["Chainmail", "Greatsword", "Backpack"],
  "personality": "When I set my mind to something, I follow through.",
  "flaw": "I overlook risks when pursuing my destiny."
}
```

You may use `"perception": 13` **instead of** `"passive_perception": 13`.
Both represent the *passive check total*, NOT a +3 skill modifier. When both
keys are present, `passive_perception` wins. Omit both to use calculated or
legacy fallback values. Do not conflate passive score and active skill bonus.

## Optional detailed statistics

```json
{
  "ability_scores": [18, 14, 15, 11, 13, 9],
  "proficiency_bonus": 2,
  "saves": ["str", "con"],
  "skills": ["Animal Handling", "Athletics", "Perception", "Survival"],
  "initiative": 2
}
```

The six ability scores are ordered STR, DEX, CON, INT, WIS, CHA and must be
between 1 and 30. `initiative` is a BONUS, not the rolled initiative result.
With no explicit bonus, the tool uses DEX or the older `dex_mod`, then +0.

## Passive Perception precedence

1. Explicit `passive_perception` (e.g. 13).
2. Explicit `perception` (same kind of score, e.g. 13).
3. Derived: `10 + floor((WIS - 10) / 2) + proficiency bonus` if `skills`
   contains "Perception" (case-insensitive), otherwise only 10 + WIS modifier.
   When no explicit proficiency bonus is supplied, use the usual 5e
   `2 + (level - 1) // 4` progression (up to +6).
4. If ability scores are absent, the old `modifiers.Perception` numeric bonus
   is supported as `10 + bonus`.
5. Otherwise fall back to 10 (no assumption of a trained character).

No ability-score modifier is silently double counted against a supplied
passive score. Special bonuses, expertise, feats, and house rules should use
an explicit `passive_perception` total.

## How the Dungeon Master uses this

At every model turn the system prompt includes the effective passive Perception
score for each character. For an appropriate room Perception DC, characters
with a score **greater than or equal to** the DC notice the relevant clue
without rolling. Characters below the DC do **not** notice it passively; this
does not prevent an active check if the party deliberately searches. The DM
must not disclose secret information to the whole party simply because it
appears in adventure data, and must not automatically resolve other skill checks
without the player rolls. This behavior is LLM-instructed, not a deterministic
rules-engine enforcement step.

## Save compatibility

Existing `data/party.json` is not replaced by this patch. Legacy `dex_mod`
and `modifiers` are retained using Pydantic `extra="allow"`. Newly added
character fields are optional. The DM's opening narration, party HUD, combat
HP, and inventory tools continue to work as before.

## Identity fields

Character JSON uses `"class"` exclusively, exposed as `character.class_name` in Python. Optional `race`, `sex`, and `alignment` fields are free-text and do not gate player declarations.
