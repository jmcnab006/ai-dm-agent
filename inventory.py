"""Catalog-backed inventory service (SRD 5.2.1).

Character sheets contain only ownership state: item name, optional quantity,
equipped, remaining uses, and unique-instance annotations. Standard stats and
mechanical effects always live in the versioned item catalog. Unknown items
are allowed as narrative objects, not implicitly valid weapons or potions.

This module has no automatic legacy-list migration; new sheets use objects.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ConfigDict

CATALOG = Path(__file__).parent / 'rules' / 'srd_5_2_1' / 'items'
KEY = re.compile(r'^[a-z0-9][a-z0-9_]*$')
DICE = re.compile(r'^[1-9]\d?d(?:[2-9]|[1-9]\d{1,2})(?:[+-]\d+)?$')


class InventoryItem(BaseModel):
    """Owned instance; simple `{\"name\": \"Dagger\"}` is sufficient."""
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1)
    quantity: int = Field(default=1, ge=1)
    equipped: bool = False
    uses_remaining: int | None = Field(default=None, ge=0)
    id: str | None = None  # Distinguishes unique treasure or separate used kits.
    value_gp: float | None = Field(default=None, ge=0)  # Per-instance appraisal ONLY.
    description: str = ''


class CatalogItem(BaseModel):
    """Validated reusable standard definition, never copied onto a character."""
    model_config = ConfigDict(extra='forbid')
    id: str
    name: str
    category: str
    ruleset: str = 'srd_5_2_1'
    aliases: list[str] = Field(default_factory=list)
    weight_lb: float | None = Field(default=None, ge=0)
    value_gp: float | None = Field(default=None, ge=0)
    damage: dict[str, str] | None = None
    properties: list[str] = Field(default_factory=list)
    mastery: str | None = None
    weapon_group: str | None = None
    attack_kind: str | None = None
    reach_ft: int | None = None
    range_ft: dict[str, int] | None = None
    versatile_damage_dice: str | None = None
    ammunition: str | None = None
    armor: dict[str, Any] | None = None
    equip_slot: str | None = None
    consumable: bool = False
    pack_quantity: int | None = Field(default=None, ge=1)
    max_uses: int | None = Field(default=None, ge=1)
    use_action: str | None = None
    effects: list[dict[str, Any]] = Field(default_factory=list)
    manual_effect: str | None = None
    notes: str = ''
    schema_version: int = Field(default=1, ge=1)
    source: dict[str, Any] = Field(default_factory=dict)
    description: str = ''
    magic: bool = False
    item_type: str | None = None
    rarity: str | None = None
    attunement: str | None = None
    mechanical_review: str = 'curated'
    fixed_damage: int | None = Field(default=None, ge=0)
    variants: list[dict[str, Any]] = Field(default_factory=list)


def _normalized(text: str) -> str:
    """Case-/punctuation-insensitive display lookup; no path interpolation."""
    return re.sub(r'[^a-z0-9]', '', text.casefold())


class ItemCatalog:
    """Immutable definitions looked up by names, aliases, or item IDs."""
    def __init__(self, root: Path = CATALOG):
        self.by_id: dict[str, CatalogItem] = {}
        self.by_name: dict[str, CatalogItem] = {}
        for path in sorted(Path(root).glob('*.json')):
            data = json.loads(path.read_text(encoding='utf-8'))
            item = CatalogItem.model_validate(data)
            if not KEY.fullmatch(item.id) or path.stem != item.id:
                raise ValueError(f'Invalid catalog item ID/path: {path.name}')
            if item.id in self.by_id:
                raise ValueError(f'Duplicate item ID: {item.id}')
            if item.category == 'weapon' and not item.magic:
                if (not item.damage and item.fixed_damage is None) or (item.damage and (not DICE.fullmatch(item.damage.get('dice','')) or not item.damage.get('damage_type'))):
                    raise ValueError(f'Invalid weapon damage: {item.name}')
                if 'ammunition' in item.properties and not item.ammunition:
                    raise ValueError(f'Missing ammunition type: {item.name}')
            if item.effects:
                from effect_handlers import validate_effects
                validate_effects(item.effects)
            self.by_id[item.id] = item
            for alias in [item.id, item.name, *item.aliases]:
                key = _normalized(alias)
                if key in self.by_name and self.by_name[key] != item:
                    raise ValueError(f'Item lookup collision: {alias}')
                self.by_name[key] = item

    def get(self, name: str) -> CatalogItem | None:
        if not isinstance(name, str):
            raise ValueError('Item name must be a string')
        return self.by_name.get(_normalized(name))


_DEFAULT_CATALOG: ItemCatalog | None = None


def catalog() -> ItemCatalog:
    global _DEFAULT_CATALOG
    if _DEFAULT_CATALOG is None:
        _DEFAULT_CATALOG = ItemCatalog()
    return _DEFAULT_CATALOG


def item_display(item: InventoryItem) -> str:
    """Compact rendering without duplicating catalog details in party JSON."""
    resolved = catalog().get(item.name)
    label = resolved.name if resolved else item.name
    if item.quantity > 1:
        label += f' ({item.quantity})'
    if resolved and resolved.max_uses is not None:
        label += f' ({item.uses_remaining if item.uses_remaining is not None else resolved.max_uses}/{resolved.max_uses} uses)'
    if item.equipped:
        label += ' [equipped]'
    return label


def find_item(items: list[InventoryItem], name: str, item_id: str | None = None) -> InventoryItem | None:
    """Find one instance; refuse ambiguous entries with identical names."""
    if item_id:
        return next((x for x in items if x.id == item_id), None)
    wanted = catalog().get(name)
    matches = [x for x in items if (catalog().get(x.name) == wanted if wanted else _normalized(x.name) == _normalized(name))]
    if len(matches) > 1:
        raise ValueError('Ambiguous item name: supply its instance id')
    return matches[0] if matches else None


# Resource names are never physical items, even when a DM selects the wrong tool.
PROTECTED_RESOURCES = frozenset({"hp", "hit point", "hit points", "health", "temporary hit points", "temp hp", "max hp", "maximum hit points", "exhaustion", "hit dice", "spell slots", "spell slot", "armor class", "ac", "experience points", "xp", "proficiency bonus"})


def reject_character_resource(name: str) -> None:
    if not isinstance(name, str) or _normalized(name) in {_normalized(n) for n in PROTECTED_RESOURCES}:
        raise ValueError("Character resources are not inventory items; use modify_character or take_rest")


def change_inventory(items: list[InventoryItem], name: str, action: str, quantity: int = 1, *, item_id: str | None = None) -> dict[str, Any]:
    """Add/remove physical instances or spend charges without partial mutation.

    `use` with an effectful consumable is routed through use_item() instead.
    This function provides the old modify_inventory tool's simple semantics.
    """
    reject_character_resource(name)
    if type(quantity) is not int or quantity < 1:
        raise ValueError('quantity must be a positive integer')
    if action not in {'add', 'remove', 'use'}:
        raise ValueError('action must be add, remove, or use')
    existing = find_item(items, name, item_id)
    template = catalog().get(name)
    if action == 'add':
        if existing:
            if existing.uses_remaining is not None or (template and template.max_uses is not None):
                raise ValueError('Cannot stack charged items; create a separate instance')
            existing.quantity += quantity
            return {'item':existing.model_dump(), 'action':action}
        entry = InventoryItem(name=template.name if template else name, quantity=quantity)
        if template and template.max_uses is not None and quantity != 1:
            raise ValueError('Charged items must be added separately')
        items.append(entry)
        return {'item':entry.model_dump(), 'action':action}
    if not existing:
        raise ValueError(f'Item not found: {name}')
    resolved = catalog().get(existing.name)
    if action == 'use' and resolved and resolved.effects:
        raise ValueError('Use item_action/use for effectful items')
    if action == 'use' and resolved and resolved.max_uses is not None:
        available = existing.uses_remaining if existing.uses_remaining is not None else resolved.max_uses
        if quantity > available:
            raise ValueError('Insufficient item uses')
        existing.uses_remaining = available - quantity
        return {'item':existing.model_dump(), 'action':action, 'manual_effect':resolved.manual_effect}
    if action == 'use' and resolved and not resolved.consumable:
        raise ValueError('Item is not consumed; declare its action instead')
    if quantity > existing.quantity:
        raise ValueError('Insufficient item quantity')
    existing.quantity -= quantity
    if existing.quantity == 0:
        items.remove(existing)
    return {'item':existing.model_dump(), 'action':action}


def equip_item(items: list[InventoryItem], name: str, equipped: bool, *, item_id: str | None = None) -> dict[str, Any]:
    """Record equipment declarations; AC remains a nonauthoritative preview."""
    entry = find_item(items, name, item_id)
    if not entry:
        raise ValueError(f'Item not found: {name}')
    definition = catalog().get(entry.name)
    # A declared custom item may be worn, wielded or equipped even without
    # a catalog definition. This is ownership state, not proof of proficiency.
    if not definition or not definition.equip_slot:
        entry.equipped = equipped
        return {'item': entry.model_dump(), 'equipped': equipped,
                'adjudication': 'narrative', 'armor_class_preview_only': True}
    # Deliberately do not reject simultaneous equipment declarations. The
    # calculated AC remains a preview, not a rules-enforcement decision.
    entry.equipped = equipped
    return {'item':entry.model_dump(), 'equipped':equipped, 'armor_class_preview_only': True}


def armor_class_preview(character) -> dict[str, Any]:
    """Compute equipment-only AC when DEX available; never mutate sheet AC."""
    dex = ((character.ability_scores[1] - 10)//2) if character.ability_scores is not None else None
    body = None
    shield = 0
    notes = []
    for instance in character.inventory:
        if not instance.equipped:
            continue
        defn = catalog().get(instance.name)
        if not defn or not defn.armor:
            continue
        armor = defn.armor
        if 'base_ac' in armor:
            body = armor
        if 'ac_bonus' in armor:
            shield += armor['ac_bonus']
    if body is not None and body.get('dex_cap') != 0 and dex is None:
        return {'ac': None, 'notes':['DEX ability score needed to calculate armor AC; existing character AC unchanged']}
    base = body['base_ac'] if body else 10
    if body is None:
        base += dex or 0
    elif body.get('dex_cap') is None:
        base += dex or 0
    elif body['dex_cap'] > 0:
        base += min(body['dex_cap'], dex)
    notes.append('Equipment-only calculation; training, magic, class features and other AC sources not applied')
    return {'ac':base+shield, 'notes':notes}


def resolve_item_action(state, args: dict[str, Any]) -> dict[str, Any]:
    """Honor player item declarations, resolve known SRD effects when possible.

    An unlisted item is automatically entered on the sheet. Custom or
    unsupported effects produce a narrative handoff rather than a hard error.
    No character permission/proficiency/action-economy checks are imposed.
    Valid state mutations remain atomic via the tool dispatcher's snapshot.
    """
    operation = args.get('operation')
    if operation not in {'inspect', 'equip', 'unequip', 'attack', 'use', 'light', 'extinguish', 'end_modifier'}:
        raise ValueError('Unsupported item operation')
    actor_name = str(args.get('character_name', ''))
    character = next((c for c in state.party.characters if c.matches_name(actor_name)), None)
    if character is None:
        raise ValueError('Character not found')
    name = str(args.get('item', '')).strip()
    if not name:
        raise ValueError('Item name is required')
    if operation == 'end_modifier':
        from engines.rules.object_effects import remove_equipment_modifier
        instance = find_item(character.inventory, name, args.get('item_id'))
        effect = next((m for m in character.equipment_modifiers
                       if m.id == args.get('effect_id')), None)
        if instance is None or effect is None or effect.item_id != instance.id:
            raise ValueError('Modifier must belong to the declared owned weapon')
        return remove_equipment_modifier(state, owner=character.name, effect_id=effect.id)
    instance = find_item(character.inventory, name, args.get('item_id'))
    added = False
    if instance is None:
        # Trust the character's assertion of possession; absent sheet entries
        # are not evidence that they cannot use something in the story.
        definition = catalog().get(name)
        # Preserve custom adventure metadata when a player claims or receives
        # an adventure-only item. Do not copy executable mechanics into sheets.
        local = None
        if definition is None and getattr(state, 'module', None) is not None:
            from adventure_items import find_adventure_item
            local = find_adventure_item(state.module, name)
        instance = InventoryItem(name=definition.name if definition else name,
                                 description=local.description if local else '')
        character.inventory.append(instance)
        added = True
    definition = catalog().get(instance.name)
    if operation in {'light', 'extinguish'}:
        if instance.name.casefold() != 'torch':
            raise ValueError('Only catalog Torch supports this light lifecycle')
        if args.get('object_confirmed') is not True:
            raise ValueError('DM must confirm torch lighting or extinguishing')
        from engines.rules.object_effects import light_source
        from uuid import uuid4
        if operation == 'light':
            # A torch is not consumed on ignition; its burning time is tracked.
            if instance.id is None:
                instance.id = uuid4().hex
            result = light_source(state, caster='', name='Torch', object_name=instance.name,
                bright_ft=20, dim_ft=20, duration_seconds=3600,
                owner=character.name, item_id=instance.id, confirmed=True)
        else:
            before = len(state.party.world_lights)
            state.party.world_lights = [light for light in state.party.world_lights
                if not (light.name == 'Torch' and light.owner == character.name and
                        light.item_id == instance.id)]
            from engines.rules.object_effects import refresh_scene_lighting
            lighting = refresh_scene_lighting(state.party)
            result = {'status':'extinguished', 'removed': before-len(state.party.world_lights),
                      'environment': lighting}
            state.save_party()
        return result
    if operation == 'inspect':
        if added:
            state.save_party()
        return {'item': instance.model_dump(),
                'catalog': definition.model_dump() if definition else None,
                'automatically_added': added}
    if operation in {'equip', 'unequip'}:
        from ac_manager import equipped_ac_bonus, apply_equipment_ac_delta
        previous_bonus = equipped_ac_bonus(character.inventory)
        result = equip_item(character.inventory, instance.name, operation == 'equip', item_id=instance.id)
        result.pop('armor_class_preview_only', None)
        result['ac_delta'] = apply_equipment_ac_delta(state, character, previous_bonus)
        if operation == 'equip' and definition and definition.armor and 'base_ac' in definition.armor:
            from engines.combat.persistent_effects import remove_effect_stats
            from state_manager import Combatant
            all_targets = [character] + [u for u in state.party.combat.order
                                         if u.is_player and u.name.casefold() == character.name.casefold()]
            for item_target in all_targets:
                # Keep each sheet/combatant's own effect record synchronized.
                for effect in list(item_target.effect_state.get('active_effects', [])):
                    if effect.get('name') == 'Mage Armor':
                        item_target.effect_state['active_effects'].remove(effect)
                        remove_effect_stats(item_target, effect)
            result['mage_armor_ended'] = True
        from engines.rules.object_effects import expire_objects
        if hasattr(state.party, "exploration_seconds"):
            cleanup = expire_objects(state)
            result.update(cleanup)
        result['new_ac'] = character.ac
        result.update({'armor_preview': armor_class_preview(character),
                       'automatically_added': added})
        state.save_party()
        return result
    if operation == 'attack':
        # The player can improvise weapons and attacks, even without a catalog
        # entry. Damage and attack rolls are supplied by the player.
        instance.equipped = True
        spent = None
        ammo_note = None
        if definition and definition.ammunition and args.get('confirmed_fired') is True:
            ammo = find_item(character.inventory, definition.ammunition)
            if ammo and ammo.quantity:
                change_inventory(character.inventory, ammo.name, 'remove', 1, item_id=ammo.id)
                spent = definition.ammunition
            else:
                ammo_note = 'Ammunition was not on the sheet; accepted the declared shot without inventing an ammo count.'
        state.save_party()
        from engines.rules.object_effects import weapon_modifiers
        bonuses = weapon_modifiers(character, instance.name, instance.id)
        return {'operation': 'attack_declaration', 'item': instance.name,
                'weapon': definition.model_dump() if definition else None,
                'ammunition_spent': spent, 'ammunition_note': ammo_note,
                'automatically_added': added, 'attack_roll_by_player': True,
                'damage_roll_by_player': True, 'weapon_modifiers': bonuses,
                'modifier_note': 'Include weapon bonuses and dice in declared totals; they are not rerolled or added twice.' if bonuses else None,
                'resolution': 'catalog' if definition and definition.category == 'weapon' else 'narrative'}

    # operation == 'use'
    if definition is None:
        # Unknown item effects are not invented or silently consumed. A player
        # may say the item was consumed, in which case the record is updated.
        consumed = args.get('consumed') is True
        if consumed:
            change_inventory(character.inventory, instance.name, 'remove', 1, item_id=instance.id)
        state.save_party()
        return {'operation': 'use', 'item': instance.name,
                'resolution': 'narrative', 'automatically_added': added,
                'consumed': consumed,
                'description': instance.description,
                'note': 'Accept the player-described effect; no catalog mechanics were inferred.'}
    if definition.max_uses is not None:
        available = instance.uses_remaining if instance.uses_remaining is not None else definition.max_uses
        if available > 0:
            change_inventory(character.inventory, instance.name, 'use', 1, item_id=instance.id)
        state.save_party()
        return {'operation':'use', 'item':instance.name, 'resolution':'catalog_or_manual',
                'uses_remaining':instance.uses_remaining,
                'manual_effect':definition.manual_effect,
                'automatically_added':added}
    if not definition.effects:
        # Tools, unusual potions, and magical miscellany can all be used as
        # declared without requiring a hard-coded mechanics handler.
        consumed = args.get('consumed', definition.consumable) is True
        if consumed:
            change_inventory(character.inventory, instance.name, 'remove', 1, item_id=instance.id)
        state.save_party()
        return {'operation':'use', 'item':instance.name, 'resolution':'narrative',
                'manual_effect':definition.manual_effect or definition.notes,
                'consumed':consumed, 'automatically_added':added}

    target_name = str(args.get('target',character.name))
    target = next((c for c in state.party.characters if c.matches_name(target_name)),None)
    if target is None:
        raise ValueError('Item target must be a player character for the supported effect')
    from state_manager import Combatant
    from effect_handlers import MechanicalContext, execute_effects
    from combat_events import find_unit
    active = state.party.combat.active
    if active:
        actor_unit = find_unit(state.party.combat, character.name)
        target_unit = find_unit(state.party.combat, target.name)
    else:
        actor_unit = Combatant(name=character.name,is_player=True,hp=character.hp,max_hp=character.max_hp,ac=character.ac,initiative=0)
        target_unit = Combatant(name=target.name,is_player=True,hp=target.hp,max_hp=target.max_hp,ac=target.ac,initiative=0)
    events = execute_effects(MechanicalContext(state=state,actor=actor_unit,target=target_unit),definition.effects)
    if definition.consumable:
        change_inventory(character.inventory,instance.name,'remove',1,item_id=instance.id)
    target.hp = target_unit.hp
    state.save_party()
    return {'operation':'use','item':definition.name,'target':target.name,'effects':events,
            'automatically_added':added}
