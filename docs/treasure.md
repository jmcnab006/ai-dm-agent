# Currency and valuables

`Character.currency` holds the five coin counts (`pp`, `gp`, `ep`, `sp`, `cp`); omitted balances default to zero. `Character.valuables` is a list of separately identifiable treasures, not ordinary equipment. Both are optional in saved sheets.

```json
{
  "currency": {"pp": 0, "gp": 100, "ep": 3, "sp": 22, "cp": 464},
  "valuables": [
    {"id": "ruby-1", "name": "Ruby", "quantity": 2, "value_gp": 100, "description": "Two polished rubies"},
    {"id": "jade-frog-1", "name": "Jade frog", "quantity": 1, "value_gp": null, "description": "Unappraised carving"}
  ]
}
```

`value_gp` is an estimate **per item**, not a guaranteed sale price. `null` means unknown and is excluded from known-value HUD totals. IDs distinguish otherwise identical valuables; the add tool generates a random stable ID if one is not given.

- `modify_currency(character_name, denomination, amount)` changes a single denomination using a signed integer; negative balances are rejected. A coin exchange requires separate adjustments.
- `modify_valuable(character_name, action, ...)` supports `add` with `name`, optional `quantity`, `description`, `value_gp`; `remove` with `valuable_id` and optional `quantity`; and `appraise` with `valuable_id`, `value_gp`.
- Selling an item requires a successful removal and a separate currency credit; there is no atomic transaction or automatic price calculation.
- The top party HUD shows gold-equivalent coins and the total *known* value of valuables. There is no automatic conversion of inventory strings (e.g. `50 gold pieces`); migrate these manually to avoid double counting.

The attached `data/party.json` was malformed in the submitted ZIP and is repaired in this patch; all characters and their original contents remain, with missing currency/valuables initialized to zero/empty. The example mirrors that corrected data.
