"""Audit all SRD 5.2.1 cantrips and distinguish execution from completeness.

Run from the repository root: python scripts/audit_cantrips.py
The classifications are reviewed contracts, NOT derived automatically from resolution.
"""
from __future__ import annotations
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW = {'acid_splash': ('mechanical', 'Damage and save use generic resolver; verify partial-cover/target placement with DM.'), 'chill_touch': ('mechanical', 'Damage and no-healing restriction implemented; creature/object targeting remains DM-confirmed.'), 'dancing_lights': ('manual', 'Needs movable light source instances, concentration, and up to four positions.'), 'druidcraft': ('adjudicated', 'Minor environmental choice; DM adjudication, not world-state automation.'), 'eldritch_blast': ('mechanical', 'Independent beams with level scaling; DM confirms each target.'), 'elementalism': ('adjudicated', 'Minor elemental choice; DM adjudication, no object/terrain mutation.'), 'fire_bolt': ('partial', 'Fire damage and cantrip scaling implemented; ignition of unattended flammables awaits world objects.'), 'guidance': ('partial', 'Duration/concentration/skill choice tracked; +1d4 checks still reported by player.'), 'light': ('manual', 'Needs persistent object light source, object eligibility and replacement.'), 'mage_hand': ('adjudicated', 'DM adjudication of hand manipulation; timed hand position/object state untracked.'), 'mending': ('adjudicated', 'DM adjudication of repairs; no authoritative world-object condition model.'), 'message': ('adjudicated', 'DM adjudication of communication, range and barriers.'), 'minor_illusion': ('adjudicated', 'Existing DM-adjudication operation; duration and discovery remain DM-managed.'), 'poison_spray': ('mechanical', 'Spell attack and level-scaling poison damage supported.'), 'prestidigitation': ('adjudicated', 'Chosen effect DM-adjudicated; three-effect cap and durations remain manual.'), 'produce_flame': ('manual', 'Needs held persistent light source plus separate Magic action to throw it, with scaling.'), 'ray_of_frost': ('mechanical', 'Damage and caster-relative speed penalty supported.'), 'resistance': ('mechanical', 'Concentration and DM-rolled once-per-turn damage reduction supported.'), 'sacred_flame': ('partial', 'Damage and Dexterity save supported; full cover exception needs DM confirmation.'), 'shillelagh': ('manual', 'Needs equipment-bound weapon overrides, casting ability attacks, and drop/cast expiry.'), 'shocking_grasp': ('partial', 'Damage and temporary OA restriction tracked; universal OA enforcement still needs review.'), 'sorcerous_burst': ('manual', 'Needs reusable exploding-d8 dice capped by spellcasting ability modifier.'), 'spare_the_dying': ('mechanical', 'Zero-HP stabilization through existing handler.'), 'starry_wisp': ('partial', 'Damage and light/invisibility status tracked; visibility interaction remains DM-confirmed.'), 'thaumaturgy': ('adjudicated', 'Chosen wonder DM-adjudicated; three-effect cap/durations and Intimidation advantage need timed world/status tracking.'), 'true_strike': ('manual', 'Needs weapon-bound one-shot attack with spellcasting modifier, radiant choice and scaling.'), 'vicious_mockery': ('partial', 'Psychic damage and next-attack disadvantage tracked; confirm all attack paths consume it.')}
VALID = {"mechanical", "partial", "adjudicated", "manual"}


def audit():
    files = sorted((ROOT / "rules/srd_5_2_1/spells").glob("*.json"))
    spells = {entry["id"]: entry for file in files if (entry := json.loads(file.read_text(encoding="utf-8")))["level"] == 0}
    if set(spells) != set(REVIEW):
        raise ValueError(f"Cantrip audit drift: added={sorted(set(spells)-set(REVIEW))}, missing={sorted(set(REVIEW)-set(spells))}")
    if any(v[0] not in VALID for v in REVIEW.values()):
        raise ValueError("Unknown audit category")
    rows = []
    for identifier, entry in sorted(spells.items()):
        status, rationale = REVIEW[identifier]
        if (status == "manual") != (entry["resolution"] == "manual"):
            raise ValueError(f"Inconsistent execution status for {identifier}")
        if status == "adjudicated" and not any(e["op"] == "dm_adjudication" for e in entry["effects"]):
            raise ValueError(f"Missing adjudication for {identifier}")
        rows.append((identifier, entry["name"], status, entry["resolution"], rationale))
    return rows


def write_report(path: Path):
    rows = audit()
    totals = Counter(row[2] for row in rows)
    lines = ["# SRD 5.2.1 cantrip effect audit", "", "**A registered effect graph is not proof of full automation.**",
             "The DM still confirms geometry, line of sight, and world-object changes.", "",
             f"Total: {len(rows)}; " + ", ".join(f"{k}: {totals[k]}" for k in ("mechanical", "partial", "adjudicated", "manual")), "",
             "| ID | Spell | Coverage | Catalog resolution | Remaining work / notes |", "|---|---|---|---|---|"]
    lines.extend("| " + " | ".join(map(str, row)) + " |" for row in rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines)+"\n",encoding="utf-8")
    return totals


if __name__ == "__main__":
    destination = ROOT / "reports/cantrip_effect_audit.md"
    print(f"Wrote {destination}: {dict(write_report(destination))}")
