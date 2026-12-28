"""Adventure item registry. No imported/homebrew items modify the SRD catalog.

The parser registers newly discovered non-SRD items in adventure.json, and
validation audits all explicit scene placements. Unknown item prose in a room
is not mechanically discoverable by the offline validator: parser extraction
must represent it under `items` first.
"""
from __future__ import annotations
import re
from typing import Any
from inventory import ItemCatalog, catalog
from state_manager import AdventureItemDefinition, AdventureModule


def item_key(name: str) -> str:
    """Stable readable identifier for adventure-only definitions."""
    slug = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")
    if not slug:
        raise ValueError("Item name must contain a letter or digit")
    return slug


def find_adventure_item(module: AdventureModule, name: str) -> AdventureItemDefinition | None:
    wanted = item_key(name)
    for key, definition in module.items.items():
        if item_key(definition.name) == wanted or key == wanted:
            return definition
    return None


def audit_adventure_items(module: AdventureModule, *, register: bool = False,
                          srds: ItemCatalog | None = None) -> dict[str, Any]:
    """Report missing references; optionally register custom items locally.

    Registration is idempotent. Never edits `rules/srd_5_2_1/items` and never
    claims that an unknown item's mechanical rules are executable.
    """
    srds = srds or catalog()
    registered: list[str] = []
    missing: list[dict[str, str]] = []
    known = 0
    for node_id, node in module.nodes.items():
        for placement in node.items:
            if srds.get(placement.name) or find_adventure_item(module, placement.name):
                known += 1
                continue
            if register:
                key = item_key(placement.name)
                # Duplicate slug under a conflicting display name must never
                # overwrite a previously authored definition.
                if key in module.items and module.items[key].name != placement.name:
                    missing.append({"node": node_id, "item": placement.name,
                                    "reason": f"conflicting identifier: {key}"})
                    continue
                module.items[key] = AdventureItemDefinition(
                    name=placement.name, description=placement.description)
                registered.append(placement.name)
            else:
                missing.append({"node": node_id, "item": placement.name,
                                "reason": "not in SRD or adventure item registry"})
    return {"known": known, "registered": registered, "missing": missing}
