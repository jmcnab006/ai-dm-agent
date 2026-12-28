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
    result["items"] = len(ItemCatalog((args.root / "items") if args.root else CATALOG).by_id)
    for category, count in result.items():
        print(f"{category}: {count} valid definitions")


if __name__ == "__main__":
    main()
