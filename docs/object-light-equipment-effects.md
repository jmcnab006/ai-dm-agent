# Persistent world lights and equipment modifiers

Spell entrypoint: `catalog_action`, requiring DM-confirmed `object_name` for Light or `item_name` (and optionally `item_id`) for Magic Weapon/Shillelagh. Item tool `item_action` supports `light` / `extinguish` for owned torches. All state is saved on `PartyState` and character inventory; exploration clock expiration is deterministic. A torch stays in inventory after lighting, until consumption/destruction is explicitly declared.

Light instances have an ID, source, scene, owner, radii, optional position and absolute exploration deadline. Light replacement uses source+caster, without removing other casters' sources. Inventory-bound lights automatically disappear when the owned item disappears. Light coverage, opaque objects, line of sight, and magical-darkness interactions remain DM rulings.

Equipment modifiers have an ID, caster, weapon instance ID, absolute deadline, bonuses and optional die/ability overrides. The player declares final attack/damage rolls and incorporates applicable enhancements; the engine **does not double add** reported totals. Shillelagh is limited to held SRD clubs/quarterstaffs, expires on unequip, and uses a level-scaled die. Magic Weapon requires a nonmagical SRD weapon and scales +1/+2/+3 with slot level. The engine does not grant weapon proficiency or assume player possession.

`advance_exploration` advances the existing in-world clock and purges expired light and equipment effects. At the end of combat the existing clock advances and runs the same cleanup. Dialogue remains free. Sorcerous Burst uses the ordinary single-attack pipeline: the caster supplies `hit_total`, final `damage` (including bonus/exploding d8s) and an allowed `damage_type`. The engine validates and applies damage and defenses; it does not roll exploding dice.

Pending: light movement by bonus action for Dancing Lights, Produce Flame's distinct throw action, weapon attack style for True Strike, full concentration upkeep for world-anchored light in combat. These remain manual rather than claiming complete resolution.
