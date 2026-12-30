# Item Catalog v1 — SRD 5.2.1

The canonical item schema is `rules/schema/item.schema.json`. An item catalog
entry defines reusable rules, reference information, and source provenance.
**Character inventory owns only instances** (`name`, `quantity`, `equipped`,
`uses_remaining`, and any instance annotations). It must not duplicate item
rules or override the catalog's shared mechanics.

## Source and license

This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.

The imported records reference the **printed** page number in the official PDF:
https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf

The importer covers printed pages 91–100 (weapons, armor, tools, adventuring
gear) and 209–253 (Magic Items A–Z). Existing custom narrative treasures remain
in the catalog. Item headings such as `Weapon, +1, +2, or +3` and `Potions of
Healing` represent families of variants; the SRD reference description and
metadata remain attached to the family, rather than fabricating fully resolved
individual templates for every variation or every possible base weapon.

## Fields and execution

- `id`, `name`, `category`, `ruleset` uniquely identify a catalog definition.
- `source` includes document, printed PDF page, original URL, and CC BY license.
- `description` preserves the extracted item description for local DM lookup.
- `rarity`, `item_type`, `magic`, `attunement` record magic-item reference data.
- `value_gp`, `weight_lb`, `damage`, `properties`, `mastery`, `range_ft`, `armor`,
  `equip_slot`, `consumable`, and `use_action` match the preexisting inventory API.
- `effects` contains **only curated** operations supported by `effect_handlers`.
- `mechanical_review: manual` means reference text is not executable logic;
  `curated` denotes existing executable mechanics or explicit reviewed data.
- `fixed_damage` handles weapons (e.g., Blowgun) whose SRD damage is a constant,
  without pretending the damage is a dice expression.

**Important:** A magic item may contain mechanical instructions in its English
text, but `manual` entries do not automatically implement those instructions.
The narrative/rules orchestrator must adjudicate them or use a later curated
`effects` implementation. A magic weapon template is not automatically treated
as a normal weapon with complete attack stats.

## Reproduce the import

```bash
python -m pip install -r requirements.txt
python import_srd_521_items.py ~/Downloads/SRD_CC_v5.2.1.pdf
python validate_rules.py
python -m unittest discover -s tests -v
```

The importer checks the exact PDF edition, writes a report to
`reports/srd_5_2_1_items.json`, and preserves curated executable fields from
existing entries. Work on a Git branch; review the resulting diff. Avoid
rerunning an import against a mixed or different ruleset. Existing custom
entries are not erased.

## Known manual-review boundaries

1. Complex magic-item effects, charge/restoration behavior, curses, attunement
   prerequisites, and random effect tables remain prose until curated.
2. Variable-rarity and `+1/+2/+3` families remain family templates; they are
   **not** independent fully specified items of each subtype.
3. The import emphasizes the item sections, not the cost-only lifestyle,
   service, hireling, or vehicle tables, which are not inventory item entries.
4. The SRD uses two-column typography, so human spot-checks of especially
   complex artifacts and long tables remain appropriate before automating them.
