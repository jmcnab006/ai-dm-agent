"""Source-owned light sources and bounded, time-limited equipment modifiers.

The existing exploration clock is authoritative. Player-reported attack/damage
rolls include equipment bonuses; this subsystem does not reroll player dice.
World objects are NOT creature conditions, and equipment effects are tied to an
inventory instance rather than to a weapon name alone.
"""
from __future__ import annotations
from uuid import uuid4
import re
from math import dist
from typing import Literal
from pydantic import BaseModel, Field
from inventory import catalog, find_item


class WorldLight(BaseModel):
    id: str
    name: str
    source: str
    caster: str | None = None
    scene: str
    object_name: str
    owner: str | None = None
    item_id: str | None = None
    bright_ft: int = Field(ge=0, le=120)
    dim_ft: int = Field(ge=0, le=120)
    expires_at_seconds: int | None = Field(default=None, ge=0)
    concentration_group: str | None = None
    opaque_covered: bool = False
    position: str | None = None
    kind: Literal['light', 'darkness'] = 'light'
    spell_level: int = Field(default=0, ge=0, le=9)
    positions: list[tuple[float, float]] = Field(default_factory=list, max_length=4)
    max_move_ft: int = Field(default=0, ge=0, le=120)
    mobile: bool = False


class EquipmentModifier(BaseModel):
    id: str
    source: str
    caster: str
    owner: str
    item_id: str
    name: str
    attack_bonus: int = Field(default=0, ge=-10, le=10)
    damage_bonus: int = Field(default=0, ge=-10, le=10)
    extra_damage_dice: str | None = None
    damage_die_override: str | None = None
    ability_override: str | None = None
    damage_type_choice: list[str] = Field(default_factory=list)
    magic: bool = False
    expires_at_seconds: int = Field(ge=0)
    ends_if_unequipped: bool = False


def game_seconds(party) -> int:
    """Current deterministic game time, including completed combat rounds."""
    combat = getattr(party, 'combat', None)
    return party.exploration_seconds + (max(0, combat.round_num - 1) * 6
         if combat is not None and combat.active else 0)


def refresh_scene_lighting(party) -> dict:
    """Derive current observable lighting from source-owned WorldLight records.

    The ambient room lighting is never permanently overwritten by a spell.
    Each light/darkness object contributes an identifiable StatusEffect; no
    grid or line-of-sight assumption is made about the entire room.
    """
    from engines.rules.status_effects import StatusEffect
    scene = party.environment
    active = [light for light in party.world_lights
              if light.scene == party.current_node]
    if scene.ambient_lighting is None:
        scene.ambient_lighting = scene.lighting
    statuses = []
    for light in active:
        status = StatusEffect(id=light.id, name=light.name, source=light.source,
                              caster=light.caster,
                              group_id=light.concentration_group,
                              concentration=light.concentration_group is not None)
        effect = status.model_dump()
        effect.update(kind=light.kind, object_name=light.object_name,
                      bright_ft=light.bright_ft, dim_ft=light.dim_ft,
                      spell_level=light.spell_level,
                      opaque_covered=light.opaque_covered,
                      expires_at_seconds=light.expires_at_seconds,
                      scene=light.scene)
        statuses.append(effect)
    scene.lighting_effects = statuses
    visible = [light for light in active if not light.opaque_covered]
    descriptions = []
    for light in visible:
        if light.kind == 'darkness':
            descriptions.append(f'{light.name}: magical darkness (15-ft radius)')
        else:
            descriptions.append(f'{light.name}: bright {light.bright_ft} ft, dim +{light.dim_ft} ft')
    scene.lighting = (scene.ambient_lighting + ' | Local: ' + '; '.join(descriptions)
                      if descriptions else scene.ambient_lighting)
    return {'lighting': scene.lighting, 'lighting_effects': statuses}


def synchronize_concentration(party) -> dict:
    """Reconcile concentration in combat, character sheets and world objects.

    Concentration is caster-owned, never scene-owned. This is deliberately
    reusable by world-object and creature-status effects: replacing one kind
    must expire the other kind immediately, including its HUD projection.
    """
    from engines.combat.persistent_effects import (
        expire_character_concentration, expire_caster_effects,
    )
    expire_character_concentration(party)
    combat = party.combat
    if combat.active:
        for unit in combat.order:
            if unit.is_player:
                expire_caster_effects(combat, unit)
    keep = []
    removed = []
    for light in party.world_lights:
        if light.concentration_group is None:
            keep.append(light)
            continue
        caster = next((c for c in party.characters if c.name == light.caster), None)
        if caster and caster.concentration and caster.concentration.get('instance_id') == light.concentration_group:
            keep.append(light)
        else:
            removed.append({'id': light.id, 'name': light.name})
    if removed:
        party.world_lights = keep
        refresh_scene_lighting(party)
    return {'expired_concentration_lights': removed}


def release_unreferenced_concentration(party) -> None:
    """Release focus when no live world object or creature status uses it."""
    for character in party.characters:
        group = (character.concentration or {}).get('instance_id')
        if not group:
            continue
        if any(light.concentration_group == group for light in party.world_lights):
            continue
        if any(e.get('concentration') and e.get('group_id') == group
               for sheet in party.characters
               for e in sheet.effect_state.get('active_effects', [])):
            continue
        if party.combat.active and any(
            e.get('concentration') and e.get('group_id') == group
            for unit in party.combat.order
            for e in unit.effect_state.get('active_effects', [])):
            continue
        character.concentration = None
        character.pending_concentration_dc = None
        if party.combat.active:
            unit = next((u for u in party.combat.order if u.is_player and
                         u.name.casefold() == character.name.casefold()), None)
            if unit:
                unit.concentration = None
                unit.pending_concentration_dc = None


def item_key(owner, item) -> str:
    # Inventory instances typically omit IDs. Materialize one only when
    # targeted and preserve it for future lookups; no name-wide enchantment.
    if item.id is None:
        item.id = uuid4().hex
    return item.id


def light_source(state, *, caster: str, name: str, object_name: str,
                 bright_ft: int, dim_ft: int, duration_seconds: int | None,
                 owner: str | None = None, item_id: str | None = None,
                 concentration: bool = False, position: str | None = None,
                 confirmed: bool = False, kind: str = 'light', spell_level: int = 0,
                 positions: list | None = None, max_lights: int = 1,
                 max_move_ft: int = 0, mobile: bool = False,
                 overlap_ids: list[str] | None = None) -> dict:
    if confirmed is not True:
        raise ValueError('DM must confirm object placement and eligibility')
    if not isinstance(object_name, str) or not object_name.strip() or len(object_name) > 160:
        raise ValueError('A named object is required')
    if any(type(n) is not int or n < 0 or n > 120 for n in (bright_ft, dim_ft)):
        raise ValueError('Invalid light radii')
    if duration_seconds is not None and (type(duration_seconds) is not int or not 1 <= duration_seconds <= 86400):
        raise ValueError('Invalid light duration')
    if kind not in {'light', 'darkness'} or type(spell_level) is not int or not 0 <= spell_level <= 9:
        raise ValueError('Invalid light/darkness spell type or level')
    if type(max_lights) is not int or not 1 <= max_lights <= 4 or type(max_move_ft) is not int or not 0 <= max_move_ft <= 120:
        raise ValueError('Invalid mobile light configuration')
    if positions is None:
        positions = []
    if not isinstance(positions, list) or len(positions) > max_lights or any(
        not isinstance(pt, (list, tuple)) or len(pt) != 2 or
        any(type(n) not in (int, float) or not -100000 <= n <= 100000 for n in pt)
        for pt in positions):
        raise ValueError('Invalid DM-confirmed light positions')
    if name == 'Dancing Lights' and len(positions) not in {0, 1, 4}:
        raise ValueError('Dancing Lights requires one combined form or four separate lights')
    if name == 'Dancing Lights' and len(positions) == 4 and any(
        not any(i != j and dist(pt, other) <= 20 for j, other in enumerate(positions))
        for i, pt in enumerate(positions)):
        raise ValueError('Each Dancing Light must be within 20 feet of another')
    if overlap_ids is None:
        overlap_ids = []
    if not isinstance(overlap_ids, list) or len(set(overlap_ids)) != len(overlap_ids) or any(not isinstance(i, str) for i in overlap_ids):
        raise ValueError('Invalid confirmed overlap IDs')
    # Validate all overlap targets BEFORE modifying concentration or any state.
    overlapped = []
    for light_id in overlap_ids:
        target = next((l for l in state.party.world_lights if l.id == light_id), None)
        if target is None or target.scene != state.party.current_node or target.kind == kind:
            raise ValueError('Overlap must reference an opposing effect in this scene')
        if not ((name == 'Daylight' and target.kind == 'darkness' and target.spell_level <= 3)
                or (name == 'Darkness' and target.kind == 'light' and target.source == 'spell' and target.spell_level <= 2)):
            raise ValueError('Overlapping effect is not dispellable by this spell')
        overlapped.append(target)
    if concentration:
        actor = next((c for c in state.party.characters if c.matches_name(caster)), None)
        if actor is None or actor.hp <= 0:
            raise ValueError('Concentration requires a conscious player caster')
        from engines.combat.persistent_effects import expire_character_concentration
        actor.concentration = {'effect': name, 'instance_id': uuid4().hex}
        actor.pending_concentration_dc = None
        # Character sheets and combatants are mirrors of one caster's focus.
        if state.party.combat.active:
            unit = next((u for u in state.party.combat.order
                         if u.is_player and u.name.casefold() == actor.name.casefold()), None)
            if unit is not None:
                unit.concentration = actor.concentration.copy()
                unit.pending_concentration_dc = None
        synchronize_concentration(state.party)
    if owner is not None:
        character = next((c for c in state.party.characters if c.matches_name(owner)), None)
        if character is None:
            raise ValueError('Light owner not found')
        if item_id is not None and not any(i.id == item_id for i in character.inventory):
            raise ValueError('Light item ID is not owned by the declared character')
    # Light and other nonstacking castings replace only their own source and
    # caster, not a different caster's independent enchantment or mundane torch.
    state.party.world_lights = [l for l in state.party.world_lights if not (
        (l.caster == caster and l.name == name and l.source == 'spell') or
        (item_id is not None and l.owner == owner and l.item_id == item_id and l.source == 'item'))]
    light = WorldLight(id=uuid4().hex, name=name, source='spell' if caster else 'item',
        caster=caster or None, scene=state.party.current_node, object_name=object_name,
        owner=owner, item_id=item_id, bright_ft=bright_ft, dim_ft=dim_ft,
        expires_at_seconds=(game_seconds(state.party) + duration_seconds if duration_seconds is not None else None),
        concentration_group=(actor.concentration['instance_id'] if concentration else None),
        position=position, kind=kind, spell_level=spell_level,
        positions=[tuple(pt) for pt in positions], max_move_ft=max_move_ft,
        mobile=mobile)
    state.party.world_lights = [l for l in state.party.world_lights if l.id not in overlap_ids]
    state.party.world_lights.append(light)
    release_unreferenced_concentration(state.party)
    lighting = refresh_scene_lighting(state.party)
    state.save_party()
    return {'status':'created', 'object': light.model_dump(), 'environment': lighting,
            'dispelled': [{'id': l.id, 'name': l.name} for l in overlapped],
            'note': 'Overlaps are DM-confirmed; nonmagical lights remain as objects even inside Darkness.'}



def end_light_source(state, *, caster: str, name: str | None = None,
                     light_id: str | None = None) -> dict:
    """End one caster-owned spell light and reconcile both status displays.

    Light is a world object; its environmental StatusEffect is a derived view.
    Remove the authoritative object, then recompute that view. Never report
    successful dismissal without a matching persistent object.
    """
    character = next((c for c in state.party.characters if c.matches_name(caster)), None)
    if character is None:
        raise ValueError('Unknown spellcaster')
    matches = [light for light in state.party.world_lights
               if light.source == 'spell' and light.caster == character.name
               and (light_id is None or light.id == light_id)
               and (name is None or light.name.casefold() == name.casefold())]
    if not matches:
        return {'status': 'not_active', 'caster': character.name,
                'name': name, 'light_id': light_id,
                'environment': refresh_scene_lighting(state.party)}
    if len(matches) != 1:
        raise ValueError('More than one active light matches; specify a light_id or spell')
    light = matches[0]
    state.party.world_lights = [item for item in state.party.world_lights if item.id != light.id]
    release_unreferenced_concentration(state.party)
    environment = refresh_scene_lighting(state.party)
    state.save_party()
    return {'status': 'ended', 'light_id': light.id, 'name': light.name,
            'object_name': light.object_name, 'environment': environment}


def change_light(state, *, caster: str, light_id: str, operation: str,
                 confirmed: bool, positions: list | None = None,
                 covered: bool | None = None) -> dict:
    """Source-bound, DM-confirmed movement and opaque-cover changes."""
    light = next((l for l in state.party.world_lights if l.id == light_id), None)
    if not light or light.caster != caster or light.scene != state.party.current_node:
        raise ValueError('Light source does not belong to this caster and scene')
    if confirmed is not True:
        raise ValueError('DM confirmation required for light interaction')
    if operation == 'move':
        if not light.mobile:
            raise ValueError('This light source cannot be moved by this spell action')
        if not light.positions or not isinstance(positions, list) or len(positions) != len(light.positions):
            raise ValueError('Known old and new positions required for movement')
        if any(not isinstance(pt, (list, tuple)) or len(pt) != 2 or
               any(type(n) not in (int, float) or not -100000 <= n <= 100000 for n in pt)
               for pt in positions):
            raise ValueError('Invalid movement coordinates')
        if any(dist(a, b) > light.max_move_ft for a, b in zip(light.positions, positions)):
            raise ValueError('Light movement exceeds allowed distance')
        if light.name == 'Dancing Lights' and len(positions) == 4 and any(
            not any(i != j and dist(pt, other) <= 20 for j, other in enumerate(positions))
            for i, pt in enumerate(positions)):
            raise ValueError('Dancing Lights separation exceeds 20 feet')
        light.positions = [tuple(p) for p in positions]
    elif operation == 'cover':
        if type(covered) is not bool:
            raise ValueError('Specify whether the opaque cover is applied')
        light.opaque_covered = covered
    else:
        raise ValueError('Unsupported light action')
    lighting = refresh_scene_lighting(state.party)
    state.save_party()
    return {'status': 'updated', 'light': light.model_dump(), 'environment': lighting}


def equipment_modifier(state, *, caster: str, owner: str, item_name: str,
                       source: str, duration_seconds: int, item_id: str | None = None,
                       attack_bonus: int = 0, damage_bonus: int = 0,
                       extra_damage_dice: str | None = None,
                       damage_die_override: str | None = None,
                       ability_override: str | None = None, magic: bool = False,
                       ends_if_unequipped: bool = False, confirmed: bool = False) -> dict:
    if confirmed is not True:
        raise ValueError('DM confirms eligible, held weapon and casting')
    if type(duration_seconds) is not int or not 1 <= duration_seconds <= 86400:
        raise ValueError('Invalid equipment effect duration')
    if extra_damage_dice is not None and (not isinstance(extra_damage_dice, str) or
        not re.fullmatch(r'[1-9]\d?d(?:[2-9]|[1-9]\d{1,2})', extra_damage_dice)):
        raise ValueError('Invalid extra damage dice')
    character = next((c for c in state.party.characters if c.matches_name(owner)), None)
    if character is None:
        raise ValueError('Weapon owner is not a party character')
    item = find_item(character.inventory, item_name, item_id)
    if item is None:
        raise ValueError('Weapon must already exist in inventory')
    definition = catalog().get(item.name)
    if definition is None or definition.category != 'weapon':
        raise ValueError('An SRD weapon is required')
    if source == 'Magic Weapon' and (definition.magic or
        any(e.magic and (e.source != source or e.caster != caster)
            for e in character.equipment_modifiers if e.item_id == item.id)):
        raise ValueError('Magic Weapon requires a nonmagical weapon')
    if source == 'Shillelagh' and definition.id not in {'club', 'quarterstaff'}:
        raise ValueError('Shillelagh requires a Club or Quarterstaff')
    if ends_if_unequipped and not item.equipped:
        raise ValueError('Weapon must be held/equipped')
    key = item_key(character, item)
    # A casting replaces only its own named modifier, not unrelated effects.
    character.equipment_modifiers = [m for m in character.equipment_modifiers
        if not (m.source == source and m.caster == caster)]
    mod = EquipmentModifier(id=uuid4().hex, source=source, caster=caster,
        owner=character.name, item_id=key, name=item.name,
        attack_bonus=attack_bonus, damage_bonus=damage_bonus, extra_damage_dice=extra_damage_dice,
        damage_die_override=damage_die_override, ability_override=ability_override,
        magic=magic, ends_if_unequipped=ends_if_unequipped,
        expires_at_seconds=game_seconds(state.party) + duration_seconds)
    character.equipment_modifiers.append(mod)
    state.save_party()
    return {'status':'modified', 'modifier':mod.model_dump(),
       'note':'Player includes applicable attack and damage modifiers in reported totals; do not add them twice.'}


def weapon_modifiers(character, weapon: str, item_id: str | None = None) -> list[dict]:
    item = find_item(character.inventory, weapon, item_id)
    if item is None or item.id is None:
        return []
    return [m.model_dump() for m in character.equipment_modifiers if m.item_id == item.id]


def expire_objects(state) -> dict:
    """Idempotent cleanup shared by exploration and encounter transitions."""
    now = game_seconds(state.party)
    expired = []
    kept = []
    for light in state.party.world_lights:
        owner = next((c for c in state.party.characters if c.name == light.owner), None)
        caster = next((c for c in state.party.characters if c.name == light.caster), None)
        invalid_concentration = light.concentration_group is not None and (
            caster is None or not caster.concentration or
            caster.concentration.get('instance_id') != light.concentration_group)
        lost_item = light.item_id is not None and (owner is None or
                     not any(i.id == light.item_id for i in owner.inventory))
        reached_deadline = light.expires_at_seconds is not None and light.expires_at_seconds <= now
        if reached_deadline or invalid_concentration or lost_item:
            expired.append({'kind':'light','id':light.id,'name':light.name})
            # An uninterrupted hour consumes a mundane torch, but extinguishing
            # it early doesn't destroy the inventory item.
            if reached_deadline and light.source == 'item' and light.name == 'Torch' and owner:
                item = next((i for i in owner.inventory if i.id == light.item_id), None)
                if item:
                    if item.quantity > 1:
                        item.quantity -= 1
                    else:
                        owner.inventory.remove(item)
        else:
            kept.append(light)
    state.party.world_lights = kept
    release_unreferenced_concentration(state.party)
    lighting = refresh_scene_lighting(state.party)
    for character in state.party.characters:
        valid = {i.id for i in character.inventory}
        keep = []
        for mod in character.equipment_modifiers:
            item = next((i for i in character.inventory if i.id == mod.item_id), None)
            if mod.expires_at_seconds <= now or mod.item_id not in valid or (
                    mod.ends_if_unequipped and (item is None or not item.equipped)):
                expired.append({'kind':'equipment','id':mod.id,'name':mod.source})
            else:
                keep.append(mod)
        character.equipment_modifiers = keep
    return {'expired_objects': expired, 'environment': lighting}


def remove_equipment_modifier(state, *, owner: str, effect_id: str) -> dict:
    """End exactly one equipment modifier, never all effects on the weapon."""
    character = next((c for c in state.party.characters if c.matches_name(owner)), None)
    if character is None:
        raise ValueError('Unknown item owner')
    effect = next((m for m in character.equipment_modifiers if m.id == effect_id), None)
    if effect is None:
        raise ValueError('Effect instance not owned by this character')
    character.equipment_modifiers.remove(effect)
    state.save_party()
    return {'status':'removed', 'effect_id': effect_id, 'source': effect.source}
