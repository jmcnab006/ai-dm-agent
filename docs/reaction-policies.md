# Predeclared reaction policy and safe interrupt windows

A character's `reaction_policies` list is authoritative saved state, validated by the Pydantic model and JSON schema. Policy names are open-ended (new class/race reactions permitted); triggers and modes are controlled enums. Use `reaction_policy` through the model or deterministic `/reaction` chat commands.

`/reaction Eryn Shield auto hit prevent_hit`
`/reaction Eryn Counterspell ask spell min=3`
`/reaction Eryn Opportunity_Attack ask move`
`/reactions Eryn`
`/reaction remove Eryn Shield hit`

Use quotes for names with whitespace: `/reaction "Eryn Fallow" "Opportunity Attack" ask move`.

## Resolution contract

1. Before mutating the triggering action, the DM checks actual trigger, range, visibility, legal casting/reaction prerequisites; invoke `reaction_window` with `confirmed=true`, `trigger`, `actor`, optional `target`, `spell_level`, `attack_total`, and a short `action_context`.
2. Policies marked `off` or `manual` never interrupt; used/incapacitated/dead reactors never interrupt; `minimum_spell_level` filters spell windows. No candidates: no extra model tool round trip beyond the explicit window call. Pre-filter in deterministic application code to avoid this call as later optimization.
3. Eligible `ask` policies (or `auto` reactions without certified implementation) persist a **single pending reaction** in `party.combat.pending_reaction`. The current action's context is saved and relevant action tools and next-turn advancement are blocked until the decision is made.
4. `resolve_reaction_window` with `pass` clears the window; `use` spends the reactor's Reaction and changes the window to awaiting-effect-result; `finish` requires a DM-confirmed `cancel` or `continue` outcome and clears it. Caller explicitly resumes the original action, rather than replaying arbitrary model-supplied Python/tool calls. A canceled action must not be executed.
5. **Only Shield** supports automatic execution, and only when `prevent_hit=true`, an attack total is reported, the DM confirms eligibility, and +5 AC definitely prevents the incoming hit. Its AC expires at the start of the reactor's next turn; the player's spell slot is honor-system. All other automatic policies fall back to `ask`.

A requested `Counterspell` does **not** automatically cancel a spell; resolve its current SRD Constitution save first. The engine does not infer visibility, range, unseen spell identity, reaction triggers, availability of spell slots/components, or other characters' intentions. Multiple simultaneous eligible reaction policies are offered as choices within one window; only one is resolved in this foundation. Nested Counterspell and full action-command replay are future work. Player preferences should be confirmed before enabling `auto` mode, and `/reaction` commands do not require an AI call.

## Automatic preflight for executable spells

`catalog_action` now evaluates spell-declaration policies and incoming spell-attack-hit policies internally. You **do not** need a separate `reaction_window` call for those executable spell windows. A matching policy requires `reactions_confirmed=true` after DM verification. A confirmed eligible `ask` reaction pauses the spell; complete the reaction then resubmit the identical spell invocation to continue without a repeated preflight loop. Other weapon/monster action paths still need their explicit reaction adjudication. See `docs/catalog-spell-integration.md`.
