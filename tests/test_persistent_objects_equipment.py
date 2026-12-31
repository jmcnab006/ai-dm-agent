"""Generic persistent light and per-item modifier contracts."""
import unittest
from types import SimpleNamespace
from inventory import InventoryItem, resolve_item_action
from catalog_actions import resolve_catalog_action
from engines.narrative.exploration_clock import advance_exploration
from engines.rules.object_effects import weapon_modifiers
from state_manager import Character, PartyState
from rules_catalog import load_entry


class ObjectsEquipmentTests(unittest.TestCase):
    def setUp(self):
        self.mage = Character(name='Eryn', **{'class':'Druid'}, hp=25, max_hp=25,
            ac=12, level=11, spellcasting_ability='wis', ability_scores=[10,12,12,10,18,10],
            inventory=[InventoryItem(name='Torch', quantity=2),
                       InventoryItem(name='Club', equipped=True),
                       InventoryItem(name='Quarterstaff', equipped=True),
                       InventoryItem(name='Dagger', equipped=True)])
        self.party = PartyState(current_node='crypt', characters=[self.mage])
        self.saves = 0
        self.state = SimpleNamespace(party=self.party, save_party=lambda: setattr(self,'saves',self.saves+1))

    def cast(self, spell, **args):
        return resolve_catalog_action(self.state, {'kind':'spell','id':spell,'actor':'Eryn',
            'object_confirmed':True, **args})

    def test_light_source_replaces_prior_cast_and_expires(self):
        first = self.cast('light', object_name='bronze bowl')
        self.assertEqual(first['status'],'created')
        second = self.cast('light', object_name='stone lantern')
        self.assertEqual(len(self.party.world_lights), 1)
        self.assertEqual(self.party.world_lights[0].object_name,'stone lantern')
        self.assertNotEqual(first['object']['id'],second['object']['id'])
        self.assertEqual(self.party.world_lights[0].bright_ft,20)
        advance_exploration(self.state,activity='search',seconds=3600)
        self.assertEqual(self.party.world_lights,[])

    def test_torch_uses_same_light_state_and_can_extinguish(self):
        lit = resolve_item_action(self.state, {'operation':'light','character_name':'Eryn',
            'item':'Torch','object_confirmed':True})
        self.assertEqual(lit['status'],'created')
        self.assertEqual(self.party.world_lights[0].source,'item')
        self.assertEqual(self.party.world_lights[0].expires_at_seconds,3600)
        self.assertEqual(len(self.mage.inventory),4)
        gone = resolve_item_action(self.state, {'operation':'extinguish','character_name':'Eryn',
            'item':'Torch','object_confirmed':True})
        self.assertEqual(gone['removed'],1)
        self.assertFalse(self.party.world_lights)

    def test_missing_item_dismisses_item_bound_light(self):
        from engines.rules.object_effects import expire_objects
        resolve_item_action(self.state, {'operation':'light','character_name':'Eryn',
            'item':'Torch','object_confirmed':True})
        self.mage.inventory.pop(0)
        removed=expire_objects(self.state)
        self.assertEqual(len(removed['expired_objects']),1)
        self.assertEqual(self.party.world_lights,[])

    def test_torch_burns_out_and_consumes_one(self):
        resolve_item_action(self.state, {'operation':'light','character_name':'Eryn',
            'item':'Torch','object_confirmed':True})
        advance_exploration(self.state, activity='search', seconds=3600)
        self.assertEqual(self.mage.inventory[0].quantity, 1)
        self.assertEqual(self.party.world_lights, [])
        again = resolve_item_action(self.state, {'operation':'light','character_name':'Eryn',
            'item':'Torch','object_confirmed':True})
        self.assertEqual(again['status'],'created')

    def test_explicit_removal_single_modifier_and_added_dice_contract(self):
        from engines.rules.object_effects import equipment_modifier
        mod = equipment_modifier(self.state,caster='Eryn',owner='Eryn',item_name='Club',
            source='Homebrew Fire Weapon',duration_seconds=60,extra_damage_dice='1d6',confirmed=True)
        self.assertEqual(mod['modifier']['extra_damage_dice'],'1d6')
        removed=resolve_item_action(self.state,{'operation':'end_modifier','character_name':'Eryn',
            'item':'Club','effect_id':mod['modifier']['id']})
        self.assertEqual(removed['status'],'removed')
        self.assertEqual(self.mage.equipment_modifiers,[])

    def test_late_combat_cast_has_correct_deadline(self):
        from state_manager import CombatState
        from engines.rules.object_effects import expire_objects, equipment_modifier
        self.party.combat=CombatState(active=True,round_num=10)
        mod=equipment_modifier(self.state,caster='Eryn',owner='Eryn',item_name='Club',
            source='Shillelagh',duration_seconds=60,ends_if_unequipped=True,confirmed=True)
        self.assertEqual(mod['modifier']['expires_at_seconds'], 114)
        self.party.combat.round_num=19
        expire_objects(self.state)
        self.assertEqual(len(self.mage.equipment_modifiers),1)
        self.party.combat.round_num=20
        expire_objects(self.state)
        self.assertEqual(len(self.mage.equipment_modifiers),0)

    def test_magic_weapon_bound_to_instance_and_expires(self):
        cast = self.cast('magic_weapon',item_name='Dagger',slot_level=5)
        self.assertEqual(cast['modifier']['attack_bonus'],2)
        self.assertEqual(cast['modifier']['damage_bonus'],2)
        self.assertTrue(cast['modifier']['magic'])
        self.assertEqual(weapon_modifiers(self.mage,'Club'),[])
        self.assertEqual(len(weapon_modifiers(self.mage,'Dagger')),1)
        from jsonschema import Draft202012Validator
        from pathlib import Path
        import json
        contract=json.loads((Path(__file__).resolve().parents[1]/"rules/schema/character.schema.json").read_text())
        Draft202012Validator(contract).validate(self.mage.model_dump(by_alias=True))
        restored=PartyState.model_validate_json(self.party.model_dump_json())
        self.assertEqual(restored.characters[0].equipment_modifiers[0].source,'Magic Weapon')
        advance_exploration(self.state,activity='search',seconds=3600)
        self.assertEqual(weapon_modifiers(self.mage,'Dagger'),[])

    def test_shillelagh_scaling_and_unequip(self):
        result=self.cast('shillelagh',item_name='Club')
        self.assertEqual(result['modifier']['damage_die_override'],'d12')
        self.assertEqual(result['modifier']['ability_override'],'spellcasting')
        resolve_item_action(self.state,{'operation':'unequip','character_name':'Eryn','item':'Club'})
        self.assertEqual(weapon_modifiers(self.mage,'Club'),[])

    def test_reject_ineligible_target_without_mutation(self):
        self._double_cast()  # Same caster can replace the same enchantment.
        self.assertEqual(len(self.mage.equipment_modifiers),1)
        with self.assertRaisesRegex(ValueError,'Club or Quarterstaff'):
            self.cast('shillelagh',item_name='Dagger')
        with self.assertRaisesRegex(ValueError,'confirm'):
            resolve_catalog_action(self.state, {'kind':'spell','id':'light','actor':'Eryn','object_name':'bowl','object_confirmed':False})
        with self.assertRaisesRegex(ValueError,'already exist'):
            self.cast('magic_weapon',item_name='Unknown sword')

    def _double_cast(self):
        self.cast('magic_weapon',item_name='Dagger')
        return self.cast('magic_weapon',item_name='Dagger')

    def test_light_and_weapon_cantrips_are_catalog_effects(self):
        for key in ('dancing_lights','produce_flame','true_strike'):
            self.assertEqual(load_entry('spells',key)['resolution'],'effects')

if __name__ == '__main__':
    unittest.main()

class DeclaredBurstDamageTests(unittest.TestCase):
    def setUp(self):
        from state_manager import CombatState, Combatant
        caster=Character(name='Eryn', **{'class':'Sorcerer'},hp=25,max_hp=25,ac=12,
                          level=5,ability_scores=[10,10,12,10,10,18])
        self.caster=Combatant(name='Eryn',initiative=20,is_player=True,hp=25,max_hp=25,ac=12)
        self.target=Combatant(name='Orc',initiative=10,is_player=False,hp=30,max_hp=30,ac=12)
        party=PartyState(current_node='room',characters=[caster],
             combat=CombatState(active=True,order=[self.caster,self.target],turn_phase='active_turn'))
        self.state=SimpleNamespace(party=party,save_party=lambda:None)

    def burst(self,**kwargs):
        return resolve_catalog_action(self.state,{'kind':'spell','id':'sorcerous_burst',
            'actor':'Eryn','targets':['Orc'],**kwargs})

    def test_reported_damage_applied_once(self):
        outcome=self.burst(hit_total=18,damage=16,damage_type='lightning')
        self.assertEqual(outcome['id'],'sorcerous_burst')
        self.assertEqual(self.target.hp,14)

    def test_damage_required_and_invalid_damage_type(self):
        self.assertEqual(self.burst(hit_total=18,damage_type='cold')['status'],'pending_damage')
        self.assertEqual(self.target.hp,30)
        with self.assertRaisesRegex(ValueError,'damage_type'):
            self.burst(hit_total=18,damage=9,damage_type='radiant')
        self.assertEqual(self.target.hp,30)

    def test_miss_does_not_need_damage_roll(self):
        outcome=self.burst(hit_total=1,damage_type='fire')
        self.assertEqual(outcome['targets'][0]['hit'],False)
        self.assertEqual(self.target.hp,30)
