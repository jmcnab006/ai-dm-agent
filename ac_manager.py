"""Catalog-driven additive equipment AC adjustments and explicit DM overrides.

AC on the character is authoritative. Never recompute an entire character build
from equipment: that would discard spells, racial traits and house rules.
"""
from inventory import catalog


def equipped_ac_bonus(inventory):
    """Count additive AC bonuses; highest bonus only for each named slot."""
    by_slot, unassigned = {}, 0
    for item in inventory:
        if not item.equipped:
            continue
        entry = catalog().get(item.name)
        armor = entry.armor if entry else None
        bonus = armor.get('ac_bonus') if isinstance(armor, dict) else None
        if type(bonus) is not int:
            continue
        if entry.equip_slot:
            by_slot[entry.equip_slot] = max(by_slot.get(entry.equip_slot, 0), bonus)
        else:
            unassigned += bonus
    return unassigned + sum(by_slot.values())


def sync_combat_ac(state, character):
    for unit in state.party.combat.order:
        if unit.is_player and unit.name.casefold() == character.name.casefold():
            unit.ac = character.ac


def apply_equipment_ac_delta(state, character, previous_bonus):
    delta = equipped_ac_bonus(character.inventory) - previous_bonus
    if delta:
        character.ac = max(0, character.ac + delta)
        sync_combat_ac(state, character)
    return delta


def change_character_ac(state, character, *, ac=None, delta=None):
    """Set absolute AC or apply relative adjustment; require exactly one."""
    if (ac is None) == (delta is None):
        raise ValueError('Provide exactly one of ac or delta')
    if ac is not None and (type(ac) is not int or not 0 <= ac <= 100):
        raise ValueError('ac must be an integer from 0 to 100')
    if delta is not None and (type(delta) is not int or not -100 <= delta <= 100):
        raise ValueError('delta must be an integer from -100 to 100')
    new_ac = ac if ac is not None else character.ac + delta
    if not 0 <= new_ac <= 100:
        raise ValueError('Resulting AC must be between 0 and 100')
    previous = character.ac
    character.ac = new_ac
    sync_combat_ac(state, character)
    state.save_party()
    return {'status': 'ok', 'character': character.name, 'previous_ac': previous,
            'new_ac': new_ac, 'delta': new_ac - previous}
