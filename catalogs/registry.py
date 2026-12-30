"""Shared typed read facade over the JSON spell, monster, ability, item stores.

Catalog lookups are read-only and preserve ruleset boundaries. Imported 2014
material must be requested with an explicit root; it never overrides SRD 5.2.1.
"""
from pathlib import Path
from rules_catalog import load_entry, CATALOG
from inventory import catalog as item_catalog


class CatalogRegistry:
    def __init__(self, rules_root: Path = CATALOG):
        self.rules_root = Path(rules_root)

    def get(self, kind: str, entry_id: str):
        if kind == "items":
            item = item_catalog().get(entry_id)
            if item is None:
                raise ValueError(f"Unknown item: {entry_id}")
            return item.model_copy(deep=True) if hasattr(item, "model_copy") else item
        if kind not in {"spells", "monsters", "abilities"}:
            raise ValueError(f"Unknown catalog type: {kind}")
        return load_entry(kind, entry_id, self.rules_root)
