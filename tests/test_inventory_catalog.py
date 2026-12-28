"""SRD item catalog, minimal owned instances, and rules-engine integration."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from inventory import (InventoryItem, ItemCatalog, catalog, change_inventory,
                       equip_item, item_display, armor_class_preview)
from state_manager import Character, PartyState, Combatant, CombatState
from tools import execute_tool


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.hero = Character(name='Valen',**{"class": 'Fighter'},hp=8,max_hp=20,ac=16,
                              ability_scores=[14,14,12,10,10,10],
                              inventory=[{'name':'Dagger'}, {'name':'Longbow','equipped':True},
                                         {'name':'Arrows','quantity':3}, {'name':'Potion of Healing','quantity':2},
                                         {'name':"Healer's Kit"}, {'name':'Chain Mail'}])
        self.party = PartyState(current_node='entry',characters=[self.hero])
        self.saved = 0
        self.state = SimpleNamespace(party=self.party,save_party=lambda: setattr(self,'saved',self.saved+1))

    def run_tool(self,name,args):
        return json.loads(execute_tool(name,args,self.state))

    def test_catalog_has_diverse_srd_entries(self):
        db = ItemCatalog()
        self.assertGreaterEqual(len(db.by_id),70)
        self.assertEqual(db.get('Dagger').damage['dice'],'1d4')
        self.assertEqual(db.get('Dagger').mastery,'nick')
        self.assertEqual(db.get('Chainmail').armor['base_ac'],16)
        self.assertEqual(db.get('longbow').ammunition,'Arrows')
        self.assertIsNone(db.get('A custom relic'))

    def test_minimal_sheet_defaults(self):
        entry = InventoryItem.model_validate({'name':'Dagger'})
        self.assertEqual(entry.quantity,1)
        self.assertFalse(entry.equipped)
        self.assertEqual(item_display(entry),'Dagger')

    def test_stacks_and_overdraw(self):
        self.assertEqual(self.run_tool('modify_inventory',dict(character_name='Valen',item='Dagger',action='add',quantity=3))['status'],'ok')
        self.assertEqual(self.hero.inventory[0].quantity,4)
        bad=self.run_tool('modify_inventory',dict(character_name='Valen',item='Dagger',action='remove',quantity=5))
        self.assertIn('error',bad)
        self.assertEqual(self.hero.inventory[0].quantity,4)

    def test_equipped_and_armor_preview(self):
        self.assertEqual(self.run_tool('item_action',dict(character_name='Valen',item='Chain Mail',operation='equip'))['status'],'ok')
        self.assertEqual(armor_class_preview(self.hero)['ac'],16)
        self.assertTrue(next(x for x in self.hero.inventory if x.name=='Chain Mail').equipped)

    def test_ammo_declared_shot_and_no_automatic_damage(self):
        params=dict(character_name='Valen',item='Longbow',operation='attack')
        denied=self.run_tool('item_action',params)
        self.assertEqual(denied['status'],'ok')
        self.assertIsNone(denied['ammunition_spent'])
        self.assertEqual(self.hero.inventory[2].quantity,3)
        shot=self.run_tool('item_action',{**params,'confirmed_fired':True})
        self.assertEqual(shot['status'],'ok')
        self.assertEqual(shot['ammunition_spent'],'Arrows')
        self.assertEqual(self.state.party.characters[0].inventory[2].quantity,2)
        self.assertTrue(shot['attack_roll_by_player'])

    def test_potion_generic_heal_and_consume(self):
        with patch('combat_engine.random.randint',return_value=2):
            result=self.run_tool('item_action',dict(character_name='Valen',item='Potion of Healing',operation='use',target='Valen'))
        self.assertEqual(result['status'],'ok')
        self.assertEqual(self.hero.hp,14)
        self.assertEqual(next(x for x in self.hero.inventory if x.name=='Potion of Healing').quantity,1)
        self.assertEqual(result['effects'][0]['effect'],'restore_hp')

    def test_charged_kit(self):
        result=self.run_tool('item_action',dict(character_name='Valen',item="Healer's Kit",operation='use'))
        self.assertEqual(result['status'],'ok')
        self.assertEqual(next(x for x in self.hero.inventory if x.name=="Healer's Kit").uses_remaining,9)
        self.assertIn('manual_effect',result)
        self.assertIn('9/10 uses',item_display(next(x for x in self.hero.inventory if x.name=="Healer's Kit")))

    def test_no_unverified_effect(self):
        self.hero.inventory.append(InventoryItem(name='Unknown Potion'))
        out=self.run_tool('item_action',dict(character_name='Valen',item='Unknown Potion',operation='use'))
        self.assertEqual(out['status'],'ok')
        self.assertEqual(out['resolution'],'narrative')
        self.assertEqual(self.hero.inventory[-1].quantity,1)

    def test_potion_spends_bonus_action_in_combat(self):
        combatant = Combatant(name='Valen', initiative=20, is_player=True,
                              hp=8, max_hp=20, ac=16)
        self.state.party.combat = CombatState(active=True, order=[combatant], turn_index=0)
        with patch('combat_engine.random.randint', return_value=2):
            result = self.run_tool('item_action',dict(character_name='Valen',item='Potion of Healing',operation='use'))
        self.assertEqual(result['status'], 'ok')
        self.assertFalse(combatant.bonus_action_used)  # No player resource policing.
        self.assertEqual(self.state.party.characters[0].hp,14)
        second=self.run_tool('item_action',dict(character_name='Valen',item='Potion of Healing',operation='use'))
        self.assertEqual(second['status'],'ok')
        self.assertFalse(any(x.name=='Potion of Healing'
                             for x in self.state.party.characters[0].inventory))

    def test_bad_item_action_rollback(self):
        before = self.hero.model_dump()
        result=self.run_tool('item_action',dict(character_name='Valen',item='Potion of Healing',operation='use', target='Ghost'))
        self.assertIn('error',result)
        self.assertEqual(self.state.party.characters[0].model_dump(),before)

    def test_treasure_in_single_inventory(self):
        entry=InventoryItem(name='Sapphire',value_gp=125,description='Uncut blue stone')
        self.hero.inventory.append(entry)
        self.assertIsNone(catalog().get(entry.name))
        self.assertEqual(entry.value_gp,125)
        self.assertFalse(hasattr(self.hero,'valuables'))

    def test_serialize_and_parse(self):
        parsed=Character.model_validate(self.hero.model_dump())
        self.assertEqual(parsed.inventory[0].name,'Dagger')
        self.assertEqual(parsed.inventory[0].quantity,1)


if __name__=='__main__': unittest.main()
