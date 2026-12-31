# SRD 5.2.1: AI-assisted spell adjudication

## Purpose

Keep mechanical rule resolution in Python while asking the **existing** DM
model/tool loop for scene-specific judgments about informational, social,
illusion, and world effects. This operation does **not** add a second model
service or a new model call for ordinary damage/healing spells.

## Data contract

```json
{
  "resolution": "effects",
  "effects": [{
    "op": "dm_adjudication",
    "category": "discovery",
    "instruction": "Check only the spell's authorized detection range and known scene facts."
  }]
}
```

Categories: `discovery`, `location`, `social`, `illusion`, `world`.
`instruction` is limited to 10–800 characters; unknown keys are forbidden.
For now, a DM-adjudication spell must have **only this effect**, with no nested
branches. This prevents partial mechanical execution before a deferred ruling.

## Tool lifecycle

1. `catalog_action` locates the SRD spell and its `dm_adjudication` effect.
2. Python validates the effect and the actor; unlike combat effects, the
   request can be queued **outside combat**.
3. The party state stores one `pending_adjudication` with a unique request ID,
   source spell description, actor, target, category, and *current scene ID*.
4. The existing orchestrator exposes the request to the DM model through the
   tool response and compact pending context (no new system prompt or model).
5. The model calls `submit_dm_adjudication`, passing the exact request ID,
   an enum `outcome`, and a brief grounded `summary` (up to 600 chars).
6. Python validates the request ID and scene, then persists `last_adjudication`
   and clears the pending request; duplicate replies cannot replay.

The result explicitly says `state_changes_applied: false`. There is **no**
model-controlled arbitrary state changes field, no on-the-fly custom code, no
hidden treasure grant, and no automatic condition application. Use existing
separate authorized tools to make mechanical changes, after the requisite
checks. Unknown scene facts => `uncertain` instead of hallucinated discoveries.

### Representative SRD cases

| Spell | Category | Rules requiring DM judgment |
| --- | --- | --- |
| Detect Magic | discovery | Established magical effects, distance, cover, aura visibility, action to examine |
| Locate Object | location | Familiar object, distance, lead obstruction, direction |
| Charm Person | social | Eligible Humanoid, Wisdom saving throw, advantage conditions, behavior, duration and awareness |
| Minor Illusion | illusion | Valid image/sound, apparent behavior, interactions, Investigation |

**Important:** The first two need real world/discovery data to give positive
results. Charm Person's saving throw and Charmed status are **not automatically
resolved** by this narrative effect. The illusion is not automatically believed
or dispelled. Those mechanics must be separately adjudicated until the generic
save/condition and timed effect continuation work is complete.

## Later phases

- Trusted discoverable fact IDs and player-vs-DM visibility projection.
- Model proposals validated against authoritative source fact IDs.
- Pausable effect interpreter with atomic commit and mixed mechanic/DM branches.
- Structured world state, social attitude, summons, concentration and durations.
- More SRD spells migrated only after their relevant constraints are supported.

## Regression checks

`python -m unittest tests.test_dm_spell_adjudication -v`

`python validate_rules.py && python -m unittest discover -s tests -q`
