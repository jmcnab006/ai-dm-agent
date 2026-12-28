# Inventory quantities and consumable uses

Character inventory continues to use `List[str]`. No schema migration is needed.

| Stored entry | Meaning |
| --- | --- |
| `Greatsword` | One item |
| `Dagger (3)` | Three identical items |
| `Rations (10)` | Ten rations |
| `Healer's Kit (7/10)` | One kit with seven of ten uses left |

`modify_inventory` accepts `character_name`, `item`, `action` (`add`, `remove`, `use`), and optional positive integer `quantity` (default 1). Specify the **base item name** for operations on existing entries, not the displayed suffix. Names are matched case-insensitively; stored capitalization is preserved.

- `add`: add or increase a stack; on an existing charged entry, replenish remaining uses up to the maximum. Create a new charged entry by passing `item: "Healer's Kit (7/10)"`, `action: "add"`, without a non-default quantity.
- `use`: consume `quantity` items from a stack, or `quantity` uses from a charged entry.
- `remove`: subtract `quantity` ordinary items, or remove one whole charged item (including empty kits).
- Ordinary inventory entries disappear at zero; charged entries remain as `Item (0/max)` until explicitly removed. This represents a kit that still exists but is empty.
- Operations reject unknown items, insufficient quantities/charges, invalid or ambiguous duplicate entries, and recharging beyond capacity; failed requests do not persist changes.

Example tool arguments:

```json
{"character_name": "Valen", "item": "Rations", "action": "use", "quantity": 1}
```

```json
{"character_name": "Valen", "item": "Healer's Kit", "action": "use", "quantity": 1}
```

```json
{"character_name": "Valen", "item": "Dagger", "action": "add", "quantity": 2}
```

> Conventions: `Item (N)` and `Item (N/M)` are reserved for bookkeeping, so item names literally ending in those numeric forms are ambiguous. A charged entry represents **one** physical item; multiple kits need separately named entries or a future more structured schema. The DM must decide when use is justified; this tool only records confirmed changes.
