"""Offline SRD catalog validation; run before committing new JSON entries."""
import argparse
from pathlib import Path
from rules_catalog import validate_catalog


def main():
    parser = argparse.ArgumentParser(description="Validate all versioned rules entries")
    parser.add_argument("--root", type=Path, help="Catalog root containing spells/, monsters/, abilities/")
    args = parser.parse_args()
    result = validate_catalog(args.root)
    from inventory import ItemCatalog, CATALOG
    item_root = (args.root / "items") if args.root else CATALOG
    result["items"] = len(ItemCatalog(item_root).by_id)
    from jsonschema import Draft202012Validator
    import json
    schema_path = Path(__file__).resolve().parent / "rules/schema/item.schema.json"
    item_validator = Draft202012Validator(json.loads(schema_path.read_text(encoding="utf-8")))
    for path in sorted(item_root.glob("*.json")):
        item_validator.validate(json.loads(path.read_text(encoding="utf-8")))
    for category, count in result.items():
        print(f"{category}: {count} valid definitions")


if __name__ == "__main__":
    main()
