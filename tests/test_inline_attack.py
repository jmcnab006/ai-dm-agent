"""Inline player attack totals and catalog weapon fallback."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from combat_shorthand import expand_combat_shorthand
from inventory import InventoryItem
from state_manager import Character, Combatant, CombatState, PartyState, MonsterAbility
from tools import execute_tool


def session(*, weapons=None, ac=8, hp=15, monster_name='Zombie 1'):
    char = Character(name='Lyra', class_name='Rogue', hp=18, max_hp=18, ac=14,
                     inventory=weapons if weapons is not None else [{'name':'Dagger', 'equipped':True}])
    player = Combatant(name='Lyra', initiative=16, is_player=True, hp=18, max_hp=18, ac=14)
    monster = Combatant(name=monster_name, initiative=5, is_player=False, hp=hp, max_hp=hp, ac=ac)
    party = PartyState(current_node='room', characters=[char],
                       combat=CombatState(active=True, order=[player, monster]))
    saved=[]
    return SimpleNamespace(party=party, save_party=lambda:saved.append(True)),saved


class InlineAttackTests(unittest.TestCase):
    def test_named_weapon_and_equipped_fallback(self):
        state,_=session()
        expanded=expand_combat_shorthand('Lyra attacks a zombie with her dagger hit=12 damage=7', state)
        self.assertIn("monster_target='Zombie 1'", expanded)
        self.assertIn("damage_type='piercing'", expanded)
        self.assertIn('attack_total=12', expanded)
        self.assertIn('critical=false', expanded)
        expanded=expand_combat_shorthand('Lyra attacks Zombie 1 hit=12 damage=7',state)
        self.assertIn("weapon='Dagger'", expanded)
        self.assertIn("damage_type='piercing'", expanded)

    def test_regular_text_and_incomplete_rejected(self):
        state,_=session()
        self.assertEqual(expand_combat_shorthand('Lyra searches the room',state),'Lyra searches the room')
        with self.assertRaisesRegex(ValueError,'both'):
            expand_combat_shorthand('Lyra attacks Zombie 1 hit=12',state)
        with self.assertRaisesRegex(ValueError,'Multiple'):
            expand_combat_shorthand('hit=12 damage=7 damage=10',state)

    def test_hit_and_miss_are_not_damage(self):
        state,saved=session(ac=8)
        result=json.loads(execute_tool('player_attack',{'character_name':'Lyra','monster_name':'Zombie 1',
            'hit_total':12,'damage':7,'weapon':'Dagger'},state))
        self.assertTrue(result['hit']);self.assertEqual(state.party.combat.order[1].hp,8)
        self.assertEqual(result['damage_type'],'piercing');self.assertEqual(len(saved),1)
        result=json.loads(execute_tool('player_attack',{'character_name':'Lyra','monster_name':'Zombie 1',
            'hit_total':4,'damage':7,'weapon':'Dagger'},state))
        self.assertFalse(result['hit']);self.assertEqual(state.party.combat.order[1].hp,8)
        self.assertEqual(len(saved),1)

    def test_explicit_critical_and_unknown_item(self):
        state,saved=session(weapons=[])
        self.assertIn('critical=true',expand_combat_shorthand('Lyra attacks Zombie 1 with her dagger hit=20 damage=9 crit',state))
        result=json.loads(execute_tool('player_attack',{'character_name':'Lyra','monster_name':'Zombie 1',
              'hit_total':20,'damage':9,'weapon':'Moonblade','damage_type':'slashing','critical':True},state))
        self.assertTrue(result['hit']);self.assertTrue(result['automatically_added_weapon'])
        self.assertEqual(state.party.characters[0].inventory[0].name,'Moonblade')
        self.assertEqual(state.party.combat.order[1].hp,6)

    def test_ambiguity_and_invalid_damage_rollback(self):
        state,saved=session(weapons=[{'name':'Dagger','equipped':True},{'name':'Longsword','equipped':True}])
        self.assertIn('weapon=None',expand_combat_shorthand('Lyra attacks Zombie 1 hit=12 damage=7',state))
        r=json.loads(execute_tool('player_attack',{'character_name':'Lyra','monster_name':'Zombie 1',
          'hit_total':12,'damage':-7},state))
        self.assertIn('error',r);self.assertEqual(state.party.combat.order[1].hp,15)
        self.assertEqual(saved,[])

    def test_undead_fortitude_damage_type_and_no_double_damage(self):
        state,saved=session(hp=5)
        zombie=state.party.combat.order[1]
        zombie.abilities=[MonsterAbility(id='undead_fortitude',name='Undead Fortitude',type='passive')]
        zombie.saving_throws={'con':3}
        with patch('combat_engine.random.randint',return_value=20):
            result=json.loads(execute_tool('player_attack',{'character_name':'Lyra','monster_name':'Zombie 1',
              'hit_total':12,'damage':7,'weapon':'Dagger'},state))
        self.assertTrue(result['hit'])
        self.assertEqual(state.party.combat.order[1].hp,1)
        self.assertEqual(len(saved),1)

if __name__=='__main__':unittest.main()
