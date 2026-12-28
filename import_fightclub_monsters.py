"""Convert local Fight Club 5e XML monsters into reviewable, private JSON.

This is a structural importer, NOT an SRD/2024 conversion. Imported legacy text
is retained for human review and is not automatically executable. Verify rights
to use or redistribute source materials before sharing output.
"""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from monster_compendium import MonsterStatBlock

ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
SIZES = {"T": "Tiny", "S": "Small", "M": "Medium", "L": "Large", "H": "Huge", "G": "Gargantuan"}
SAVE_RE = re.compile(r"\b(Str|Dex|Con|Int|Wis|Cha)\s*([+-]\d+)\b", re.I)
SPEED_RE = re.compile(r"(?:(walk|fly|swim|climb|burrow)\s*)?(\d+)\s*ft", re.I)
SENSE_RE = re.compile(r"(darkvision|blindsight|tremorsense|truesight)\s*(\d+)\s*ft", re.I)
DAMAGE_RE = re.compile(r"\b(\d+d\d+(?:\s*[+-]\s*\d+)?)\)?\s+(acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|radiant|slashing|thunder)\b", re.I)


def node_text(element, tag: str, default: str = "") -> str:
    value = element.findtext(tag)
    return value.strip() if value is not None else default


def list_text(raw: str) -> list[str]:
    return [x.strip() for x in re.split(r"[,;]", raw) if x.strip()]


def convert_monster(element: ET.Element, source: str) -> dict:
    """Parse explicitly available FC5 XML fields, never synthesize 2024 rules.

    Traits/actions with prose-only effects retain `resolution: manual` and
    require a human to map to approved generic combat effects before use.
    """
    name = node_text(element, "name")
    if not name:
        raise ValueError("Monster has no name")
    hp_text = node_text(element, "hp", "1")
    hp_match = re.match(r"(\d+)(?:\s*\(([^)]+)\))?", hp_text)
    if not hp_match:
        raise ValueError(f"Malformed HP for {name}")
    scores = {a: int(node_text(element, a, "10")) for a in ABILITIES}
    saves = {match[1].lower(): int(match[2]) for match in SAVE_RE.finditer(node_text(element, "save"))}
    speed = {}
    for match in SPEED_RE.finditer(node_text(element, "speed")):
        speed[(match[1] or "walk").lower()] = int(match[2])
    senses = {match[1].lower(): {"range_ft": int(match[2])} for match in SENSE_RE.finditer(node_text(element, "senses"))}
    actions = []
    attacks = []
    for action in element.findall("action"):
        aname = node_text(action, "name", "Action")
        desc = " ".join(t.text.strip() for t in action.findall("text") if t.text)
        actions.append({"id": re.sub(r"[^a-z0-9]+", "_", aname.lower()).strip("_"), "name": aname,
                        "description": desc, "resolution": "manual"})
        compact = node_text(action, "attack")
        if compact:
            bits = compact.split("|")
            if len(bits) >= 3:
                damage = DAMAGE_RE.search(desc)
                dmg_dice = re.sub(r"\s+", "", bits[2])
                attack = {"id": re.sub(r"[^a-z0-9]+", "_", aname.lower()).strip("_"), "name": aname,
                          "attack_bonus": int(bits[1]), "damage": [], "description": desc}
                if damage and re.fullmatch(r"\d+d\d+(?:[+-]\d+)?", dmg_dice):
                    attack["damage"].append({"dice": dmg_dice, "damage_type": damage[2].lower()})
                attacks.append(attack)
    traits = [{"name": node_text(t, "name"), "description": " ".join((v.text or "").strip()
               for v in t.findall("text")), "resolution": "manual"} for t in element.findall("trait")]
    block = {
        "name": name, "size": SIZES.get(node_text(element, "size"), node_text(element, "size", "Medium")),
        "creature_type": node_text(element, "type", "unknown"),
        "alignment": node_text(element, "alignment", "Unaligned"),
        "ac": int(re.match(r"\d+", node_text(element, "ac", "10"))[0]),
        "hp": int(hp_match[1]), "hit_dice": hp_match[2],
        "speed": speed or {"walk": 30}, "ability_scores": scores, "saving_throws": saves,
        "senses": senses, "passive_perception": int(node_text(element, "passive", "10")),
        "languages": [node_text(element, "languages")] if node_text(element, "languages") else [],
        "cr": node_text(element, "cr", "0"),
        "damage_resistances": list_text(node_text(element, "resist")),
        "damage_immunities": list_text(node_text(element, "immune")),
        "damage_vulnerabilities": list_text(node_text(element, "vulnerable")),
        "condition_immunities": list_text(node_text(element, "conditionImmune")),
        "abilities": traits, "actions": actions, "attacks": attacks,
        "description": node_text(element, "description"),
        "habitats": list_text(node_text(element, "environment")),
    }
    MonsterStatBlock.model_validate(block)
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return {"id": slug, "name": name, "ruleset": "legacy_2014_xml",
            "source": source, "license": "source-specific; verify before redistribution", "monster": block}


def import_xml(path: Path, output: Path) -> int:
    """Import a local XML file with bounded file size and no DTD/entities."""
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("Input XML is too large (64 MiB limit)")
    raw = path.read_bytes()
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("DTD and entity declarations are not allowed")
    root = ET.fromstring(raw)
    monsters = list(root.findall(".//monster"))
    output.mkdir(parents=True, exist_ok=True)
    for element in monsters:
        entry = convert_monster(element, str(path))
        target = output / (entry["id"] + ".json")
        if target.exists():
            raise FileExistsError(f"Refusing to overwrite {target}")
        target.write_text(json.dumps(entry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(monsters)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Import local Fight Club 5e monsters for review")
    cli.add_argument("xml", type=Path)
    cli.add_argument("--output", type=Path, default=Path("data/imported_monsters"))
    args = cli.parse_args()
    print(f"Imported {import_xml(args.xml, args.output)} monsters (legacy rules; manual review required)")
