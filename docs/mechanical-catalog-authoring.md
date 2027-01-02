# Phase 03A — Mechanical catalog authoring contract

Use the existing runtime, not a new interpreter. Party declares actions; AI
confirms intent, targets, geometry and world facts; Python validates and executes;
state records outcomes. A validated definition is not proof of automation.

## Authoring workflow

1. Identify the SRD rule and record its source. Separate prerequisites, cost,
   timing, targets, rolls, effects, duration and recharge from narrative facts.
2. Select the existing catalog and runtime route below. If no route exists,
   record a gap rather than invent a JSON field or silently grant a benefit.
3. Reuse registered operations and supported triggers. Inspect `validate_effects`
   and `validate_trigger` for exact fields and restrictions; registration alone
   does not establish that an operation works in every execution context.
4. Run `python validate_rules.py` and `python scripts/audit_mechanical_catalog.py`.
5. Add a runtime test using the public action/resolution path: legal and illegal
   actions, cost once, success/failure, state mutation, expiration/recharge,
   and save/reload plus duplicate submission for suspended mechanics.
6. Only mark a mechanic verified after testing its actual route. Do not infer
   automation from an operation name or a curated reference entry.

## Current routes and gaps

| Domain | Current contract / route | Gap to address |
|---|---|---|
| Spells | `spell.schema.json`, `load_entry`, `resolve_action` / catalog action | Manual spells; specialized attack/area paths; context-dependent effects |
| Abilities | `validate_ability`, `abilities/`, catalog action and monster hooks | Player ownership, prerequisites, action costs and feature resource binding need explicit verification |
| Feats / species | Character feature/feat records | No standalone executable feat/species catalog in this baseline |
| Items | `item.schema.json`, inventory and item action | Item-specific activation and passive integration; not measured by spell effect counts |
| Monsters | `monster.schema.json`, stat block projection | Stat-block traits are not automatically executable |
| Standard actions | Combat/rules tool handlers | Audit action economy and player authorization per route |
| Rest | `take_rest`, rest dispatch in `mechanical_events.py` | Feature recharge exists; generic catalog rest triggers are not supported by `validate_trigger` |

## Reusable operation example

A persistent end-turn trigger can contain the following effects (the enclosing
persistent effect supplies its source and duration):

```json
[
  {"op":"saving_throw","ability":"wis","dc":"save_dc","result":"resisted"},
  {"op":"expire_effect","when":{"field":"resisted","equals":true}}
]
```

Use `branch` for nested conditional sequences and `roll_dice` for named random
results. Persistent lifecycle triggers use serializable frames. Ordinary catalog
actions and synchronous roll modifiers do not universally share that suspension
path. Do not place a new input-requiring operation in a synchronous path without
an integration test. DM adjudication supplies facts, not arbitrary HP or resource
changes. Player rolls are requested through the existing resolution lifecycle.

## Audit and development order

`python scripts/audit_mechanical_catalog.py --summary` produces the checked-in
`reports/mechanical_catalog_audit.json` snapshot. Without `--summary`, it includes
per-entry operation and trigger inventories. Counts are entries containing an
operation, not invocation counts. The scanner covers top-level effect graphs
and their nested declarations, not monster stat-block prose or specialized item
mechanics. An unused operation is not necessarily dead code.

03B: establish player feature ownership, activation, resource expenditure and
recharge using existing character records and action engine. Start with a small
representative class ability and test the complete route before bulk imports.
03C: feats/species and passive modifiers; 03D: spell coverage; 03E: items;
03F: standard actions; 03G: rest integration; 03H: end-to-end AI gameplay.
