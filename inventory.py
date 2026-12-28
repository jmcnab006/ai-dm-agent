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
            if item.category == 'weapon':
                if not item.damage or not DICE.fullmatch(item.damage.get('dice','')) or not item.damage.get('damage_type'):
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


def change_inventory(items: list[InventoryItem], name: str, action: str, quantity: int = 1, *, item_id: str | None = None) -> dict[str, Any]:
    """Add/remove physical instances or spend charges without partial mutation.

    `use` with an effectful consumable is routed through use_item() instead.
    This function provides the old modify_inventory tool's simple semantics.
    """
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
    if action == 'remove' and existing.equipped and quantity == existing.quantity:
        raise ValueError('Unequip item before removing it')
    existing.quantity -= quantity
    if existing.quantity == 0:
        items.remove(existing)
    return {'item':existing.model_dump(), 'action':action}


def equip_item(items: list[InventoryItem], name: str, equipped: bool, *, item_id: str | None = None) -> dict[str, Any]:
    """Enforce one suit of armor/shield; do not invent proficiency or overwrite AC."""
    entry = find_item(items, name, item_id)
    if not entry:
        raise ValueError(f'Item not found: {name}')
    definition = catalog().get(entry.name)
    if not definition or not definition.equip_slot:
        raise ValueError('Item has no equippable catalog definition')
    if equipped and definition.equip_slot in {'armor','shield'}:
        for other in items:
            if other is entry or not other.equipped:
                continue
            ot = catalog().get(other.name)
            if ot and ot.equip_slot == definition.equip_slot:
                raise ValueError(f'Already equipped: {other.name}')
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
    """Inspect, equip, attack-declare, or execute supported item effects atomically.

    `attack` spends one matching ammunition on confirmed firing, but never
    invents a player's attack roll, weapon proficiency, hit, or damage.
    """
    operation = args.get('operation')
    actor_name = str(args.get('character_name',''))
    character = next((c for c in state.party.characters if c.name.casefold() == actor_name.casefold()), None)
    if character is None:
        raise ValueError('Character not found')
    name = str(args.get('item',''))
    instance = find_item(character.inventory, name, args.get('item_id'))
    if not instance:
        raise ValueError(f'Item not found: {name}')
    definition = catalog().get(instance.name)
    if operation == 'inspect':
        return {'item':instance.model_dump(), 'catalog':definition.model_dump() if definition else None}
    if operation in {'equip','unequip'}:
        result = equip_item(character.inventory, name, operation=='equip', item_id=args.get('item_id'))
        result['armor_preview'] = armor_class_preview(character)
        state.save_party()
        return result
    if definition is None:
        raise ValueError('Unknown item has no executable rules; define it in the catalog')
    if operation == 'attack':
        if definition.category != 'weapon':
            raise ValueError('Item is not a catalog weapon')
        if not instance.equipped:
            raise ValueError('Weapon must be equipped to use it')
        if definition.ammunition and args.get('confirmed_fired') is not True:
            raise ValueError('Confirm a ranged shot before spending ammunition')
        consumed = None
        if definition.ammunition:
            ammo = find_item(character.inventory, definition.ammunition)
            if ammo is None or ammo.quantity < 1:
                raise ValueError(f'Missing ammunition: {definition.ammunition}')
            change_inventory(character.inventory, ammo.name, 'remove', 1)
            consumed = definition.ammunition
        state.save_party()
        return {'operation':'attack_declaration','weapon':definition.model_dump(), 'ammunition_spent':consumed,
                'damage_roll_by_player':True, 'attack_roll_by_player':True,
                'note':'No hit or damage was applied; resolve the attack before updating HP.'}
    if operation != 'use':
        raise ValueError('Unsupported item operation')
    if definition.max_uses is not None:
        if state.party.combat.active:
            from combat_events import spend_budget, find_unit
            spend_budget(state.party.combat, find_unit(state.party.combat, character.name), 'action')
        result = change_inventory(character.inventory, instance.name, 'use', 1, item_id=args.get('item_id'))
        state.save_party()
        return {'operation':'use','item':instance.name, **result}
    if not definition.consumable:
        raise ValueError('Item is not consumable')
    if not definition.effects:
        raise ValueError('Effect requires manual adjudication; use modify_inventory after resolving it')
    target_name = str(args.get('target',character.name))
    target = next((c for c in state.party.characters if c.name.casefold() == target_name.casefold()),None)
    if target is None:
        raise ValueError('Item target must be a player character')
    # Existing generic handlers operate on combatants. Out of combat use a
    # transient combatant, then synchronize back to the character sheet.
    from state_manager import Combatant
    from effect_handlers import EffectContext, execute_effects
    from combat_events import find_unit
    active = state.party.combat.active
    if active:
        actor_unit = find_unit(state.party.combat, character.name)
        target_unit = find_unit(state.party.combat, target.name)
    else:
        actor_unit = Combatant(name=character.name,is_player=True,hp=character.hp,max_hp=character.max_hp,ac=character.ac,initiative=0)
        target_unit = Combatant(name=target.name,is_player=True,hp=target.hp,max_hp=target.max_hp,ac=target.ac,initiative=0)
    if active:
        from combat_events import spend_budget
        spend_budget(state.party.combat, actor_unit, 'bonus_action' if definition.use_action == 'bonus_action' else 'action')
    events = execute_effects(EffectContext(state=state,actor=actor_unit,target=target_unit),definition.effects)
    change_inventory(character.inventory,instance.name,'remove',1,item_id=args.get('item_id'))
    target.hp = target_unit.hp
    state.save_party()
    return {'operation':'use','item':definition.name,'target':target.name,'effects':events}
