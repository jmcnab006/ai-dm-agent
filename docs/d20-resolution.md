# SRD 5.2.1 — D20 resolution foundation (phases 1–3)

Source: uploaded **System Reference Document 5.2.1**, *Playing the Game*, pages 5–18 (D20 Tests, Ability Checks, Saving Throws, Attack Rolls, Advantage/Disadvantage, Proficiency). This implementation reuses the existing 2024/5.5e ruleset rather than introducing a 2014-rule assumption.

## What is implemented

1. **Single, pure D20 evaluator**: `resolve_d20` compares a player-reported **final total** with the known DC or AC, with optional natural-die exceptions for attack rolls. The same logic is available for ability checks, saves and attacks. The evaluator never rolls for players.
2. **Modifiers**: base ability modifier from six raw scores; proficiency based on level (or character override); trained skill/save detection; optionally doubled proficiency for Expertise; user/DM-supplied other modifiers. Skills' standard ability associations are stored in one mapping, but a DM-selected alternate ability is allowed. The modifier breakdown is explanatory: **do not add it to the player's already-reported total a second time**. Advantages and disadvantages cancel, and their presence is reported; the player's actual pair of dice is not simulated.
3. **Persistent action lifecycle**: `PartyState.pending_resolution` stores one `D20Request`. `request_check` only accepts named party actors and refuses a second open check. `submit_check` records `PartyState.last_resolution` and clears the pending request on success. The result/event is structured JSON and preserves the request ID. Errors do not consume a pending roll.
4. **Zero-model roll continuation**: when a check is pending, a standalone `check=17` or `check=17 natural=14` in the Textual input completes the check without an OpenAI request. The answer states the test result but does *not* grant loot, change HP, or claim to discover private scene content.

## Example tool operations

Request (a trusted scene definition or GM has set DC 15):

```json
{"actor":"Lyra","kind":"ability_check","ability":"wis","skill":"perception","dc":15,"target":"waterproof_chest","description":"Search for traps"}
```

Submit:

```json
{"total":17}
```

The response includes `status`, `result` (`id`, `kind`, `actor`, `target`, `total`, `dc`, `success`, `modifier_breakdown`, `mode`), and an event (`check_resolved`). Only the last outcome is stored; event output itself isn't a permanent audit log.

## Boundaries and security invariants

- Only ask for a check when the DC is established by a scene or GM. Do not have the model invent unknown checks or DCs.
- Only one pending check is supported per campaign for now. Future multiple-character saves need a queue and actor-scoped responses.
- `check=` is only the direct continuation command; `hit=`, `damage=`, `initiative=` and `save=` keep their existing behavior. Combat modules have not yet been unified with `resolve_d20`.
- A result is an adjudication datum, not a state change to a chest, combatant, or inventory. Model-facing prompts instruct the DM to use appropriate existing tools for consequences. The direct continuation response does not automatically narrate discovery.
- Modifiers describe the expected character bonus. Player-reported totals remain authoritative under the trust-the-players philosophy; they are never recalculated or rejected for differing from a hypothetical roll.
- Natural 20 and 1 automatically affect **attacks only**; they do not automatically pass or fail ability checks or saving throws.
- `PartyState` defaults make saved games without these fields backward-compatible.

## Future integration seams

**Phase 4 — Discovery and social interaction:** consume the structured result to update revealed facts and NPC attitudes, with explicit access controls so hidden chest contents cannot leak. Keep scene-secret data out of player-facing context until revelation.

**Phase 5 — Combat consistency:** integrate `resolve_d20` into existing attack/save paths, but preserve monster-generated dice, action economy, death saves, resistance and encounter lifecycle; model cover, range, and conditions as source-tagged modifiers. Track natural d20 values separately from total.

**Phase 6 — Hazards and recovery:** centralize falling, environmental saves, temporary HP, rest recovery, resource expiry and timed conditions; connect their results to the same typed action/event workflow.

**Phase 7 — Context/token optimization:** include only active participant modifiers and pending action information, not full unrelated character sheets or entire catalogs. Once deterministic effects and narrative discovery gates are implemented, permit narration from compact result events without another tool-call loop.

**Phase 8 — Persistent event queue:** move beyond one pending request and one last result to an actor-scoped resolution queue with idempotency keys, bounded event history and migration support. Implement this before multi-target saves or simultaneous reactions.

## Validation

```bash
python -m unittest discover -s tests -v
python validate_rules.py
python -m compileall -q .
git diff --check
```
