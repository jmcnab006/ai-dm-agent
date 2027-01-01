# Mechanical handler inventory

Static inventory of every registered handler and its catalog usage. Counts include nested operations. This is not proof of end-to-end execution or SRD completeness.

| Handler | Catalog occurrences | Implementation entry |
|---|---:|---|
| `area_sequence` | 3 | `effect_handlers.py:224` — requires specialized catalog plan |
| `chain_attack` | 1 | `effect_handlers.py:229` — requires specialized catalog plan |
| `delayed_attack` | 1 | `effect_handlers.py:234` — requires specialized catalog plan |
| `projectile_sequence` | 3 | `effect_handlers.py:239` — requires specialized catalog plan |
| `set_damage` | 22 | `effect_handlers.py:245` |
| `get_damage` | 0 | `effect_handlers.py:252` |
| `modify_damage` | 10 | `effect_handlers.py:258` |
| `apply_damage` | 32 | `effect_handlers.py:278` |
| `start_persistent_effect` | 33 | `effect_handlers.py:329` |
| `create_status_area` | 1 | `effect_handlers.py:403` |
| `set_condition` | 0 | `effect_handlers.py:423` |
| `apply_condition` | 0 | `effect_handlers.py:437` |
| `modify_condition` | 0 | `effect_handlers.py:450` |
| `remove_condition` | 3 | `effect_handlers.py:465` |
| `get_condition` | 0 | `effect_handlers.py:471` |
| `set_advantage` | 0 | `effect_handlers.py:476` |
| `apply_advantage` | 0 | `effect_handlers.py:489` |
| `modify_advantage` | 0 | `effect_handlers.py:499` |
| `remove_advantage` | 0 | `effect_handlers.py:505` |
| `set_movement` | 0 | `effect_handlers.py:512` |
| `apply_movement` | 0 | `effect_handlers.py:520` |
| `modify_movement` | 0 | `effect_handlers.py:531` |
| `remove_movement` | 0 | `effect_handlers.py:540` |
| `get_movement` | 0 | `effect_handlers.py:547` |
| `set_effect` | 0 | `effect_handlers.py:552` |
| `apply_effect` | 0 | `effect_handlers.py:565` |
| `modify_effect` | 0 | `effect_handlers.py:579` |
| `remove_effect` | 0 | `effect_handlers.py:589` |
| `get_effect` | 0 | `effect_handlers.py:596` |
| `stabilize` | 1 | `effect_handlers.py:601` |
| `restore_hp` | 6 | `effect_handlers.py:613` |
| `set_hp` | 2 | `effect_handlers.py:626` |
| `grant_temp_hp` | 2 | `effect_handlers.py:632` |
| `saving_throw` | 24 | `effect_handlers.py:642` |
| `conditional` | 0 | `effect_handlers.py:673` |
| `modify_resource` | 0 | `effect_handlers.py:693` |
| `set_resource` | 0 | `effect_handlers.py:708` |
| `get_resource` | 0 | `effect_handlers.py:718` |
| `apply_resistance` | 0 | `effect_handlers.py:738` |
| `remove_resistance` | 0 | `effect_handlers.py:746` |
| `set_resistance` | 0 | `effect_handlers.py:754` |
| `get_resistance` | 0 | `effect_handlers.py:763` |
| `apply_immunity` | 0 | `effect_handlers.py:768` |
| `remove_immunity` | 0 | `effect_handlers.py:776` |
| `set_immunity` | 0 | `effect_handlers.py:784` |
| `get_immunity` | 0 | `effect_handlers.py:793` |
| `apply_vulnerability` | 0 | `effect_handlers.py:798` |
| `remove_vulnerability` | 0 | `effect_handlers.py:806` |
| `set_vulnerability` | 0 | `effect_handlers.py:814` |
| `get_vulnerability` | 0 | `effect_handlers.py:823` |
| `set_armor_class` | 0 | `effect_handlers.py:828` |
| `modify_armor_class` | 0 | `effect_handlers.py:834` |
| `get_armor_class` | 0 | `effect_handlers.py:840` |
| `get_advantage` | 0 | `effect_handlers.py:845` |
| `get_hp` | 0 | `effect_handlers.py:854` |
| `set_speed` | 0 | `effect_handlers.py:860` |
| `get_speed` | 0 | `effect_handlers.py:869` |
| `dm_adjudication` | 11 | `effect_handlers.py:874` |
| `create_light_source` | 5 | `effect_handlers.py:883` |
| `modify_equipment` | 2 | `effect_handlers.py:893` |

## Outstanding coverage

Before-roll events are integrated into request_check only; combat attack and save paths still require integration. Optional activation, usage counters, damage events, world entities, resource triggers and shared cross-catalog schema remain outstanding. Existing active effects using the former flat condition shape must be cleared/recast.
