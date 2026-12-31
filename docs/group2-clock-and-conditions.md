# Exploration clock and recurring condition spells

The saved party now tracks `exploration_seconds`. In-game time advances **only** through declared actions: `advance_exploration` (search/investigate 600s, travel/move/interact 60s, dialogue 0s) and successful `move_to_node` transitions (60s by default, overridable with a confirmed `travel_seconds`). The DM may set an explicit duration; no wall clock or model conversation length affects it. A failed scene transition does not advance the clock. Exploration spell durations are derived from catalog rounds (six seconds per round), and expiry reverses owned stat modifiers and cleans up concentration. Combat time remains on the encounter turn clock.

Resistance's chosen damage type reduces damage by a DM-rolled d4, once per active creature turn; roll and effective damage appear in the defensive event output. This does not spend a player roll. For ordinary monster hits on a player, use `combat_event` with `operation=damage_player` and `damage_type`; `update_hp` is for manual HP adjustments rather than typed combat damage.

Hold Person, Hold Monster and Blindness/Deafness use generic `saving_throw` and `start_persistent_effect` graphs. On a failed initial save, they apply a persistent condition with a repeated save due at each target end-turn. `resolve_effect_event` removes this exact effect on a successful save; it will never erase an unrelated same-named condition. The DM still confirms legal targets, sight/range, and turn triggers. Player saves remain player-reported. Blindness/Deafness requires `effect_choice` of `blinded` or `deafened`.

Other Group 2 entries (Slow, Bane, Entangle, etc.) remain manual until their action restrictions, geometry, save-or-escape actions, and roll modifiers can be represented faithfully.
