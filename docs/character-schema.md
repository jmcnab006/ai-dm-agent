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

Use `passive_perception` for a passive *total*, not a skill modifier.
The obsolete `perception` alias is rejected; omit the field to derive it from ability scores.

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
With no explicit bonus, the tool uses DEX, then +0.

## Passive Perception precedence

1. Explicit `passive_perception` total.
2. Derived `10 + Wisdom modifier + proficiency bonus` when trained in Perception;
   otherwise `10 + Wisdom modifier`. The proficiency bonus defaults to the
   character-level progression if omitted.
3. When ability scores are absent, use 10.

No separate `perception`, `dex_mod`, or `modifiers` compatibility fields are
accepted. Use the canonical ability scores and proficiency fields.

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

## Canonical sheet data and validation

Character data is maintained in the canonical shape. No migration/legacy
aliases are retained. Update existing party JSON to use `passive_perception`,
`initiative` and `ability_scores`, then validate with
`python validate_rules.py --party data/party.json`.

The schema restricts alignment to the nine standard alignments plus Unaligned;
null means unspecified. Hit dice accept d4, d6, d8, d10, d12 and d20.
Proficiency bonus is 2–6 (or null if omitted). Armor training is one or more
of Light, Medium, Heavy, and Shields, without duplicates. Spellcasting ability
is one of str, dex, con, int, wis, cha (or null). Feature `recharge` may be
Short Rest, Long Rest or null. Class, subclass, race, and background remain
extensible free text. Ability score order is STR, DEX, CON, INT, WIS, CHA.

## Identity fields

Character JSON uses `"class"` exclusively, exposed as `character.class_name` in Python. Optional `race`, `sex`, and `alignment` fields are free-text and do not gate player declarations.
