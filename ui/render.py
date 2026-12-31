"""Presentation-only Rich renderers and narrative sanitization."""

from rich import box
from rich.columns import Columns
from rich.table import Table
from rich.text import Text
from state_manager import GameState
from inventory import item_display

def build_inventory_renderable(items) -> Text:
    """Compact comma-separated inventory with equipped items highlighted.

    Sort a copy, not the saved inventory. Stable sorting keeps item order within
    each group. Text spans style only the item labels, never the separators.
    """
    rendered = Text()
    ordered = sorted(items, key=lambda item: not item.equipped)
    for index, item in enumerate(ordered):
        if index:
            rendered.append(", ")
        label = item_display(item).strip()
        # The legacy item formatter adds a verbose equipment label. Equipment
        # is indicated visually here, but other item details remain intact.
        if item.equipped and label.endswith(" [equipped]"):
            label = label[:-len(" [equipped]")]
        rendered.append(label, style="bold cyan" if item.equipped else "")
    if not ordered:
        rendered.append("—")
    return rendered


def build_hud_renderable(state: GameState):
    """Builds the Rich tables for Party and live Combat side-by-side at the top."""
    party_table = Table(
        title=f"{state.module.overview.title} — Location: {state.active_node.name}",
        show_header=True,
        expand=True,
    )
    party_table.add_column("Character", style="cyan")
    party_table.add_column("Race", style="blue")
    party_table.add_column("Class", style="magenta")
    party_table.add_column("HP", style="green")
    party_table.add_column("AC", style="yellow")
    party_table.add_column("Inventory", style="white")

    for c in state.party.characters:
        party_table.add_row(
            c.full_name,
            c.race or "—",
            c.class_name,
            f"{c.hp}/{c.max_hp}",
            str(c.ac),
            build_inventory_renderable(c.inventory),
        )

    if not state.party.combat.active:
        return party_table

    combat_table = Table(
        title=f"⚔️ COMBAT — Round {state.party.combat.round_num}",
        border_style="red",
        expand=True,
    )
    combat_table.add_column("Turn", style="bold yellow", width=4)
    combat_table.add_column("Init", style="cyan", width=4)
    combat_table.add_column("Combatant", style="white")
    combat_table.add_column("HP", style="red")
    combat_table.add_column("AC", style="yellow", width=4)

    for idx, unit in enumerate(state.party.combat.order):
        pointer = "▶" if idx == state.party.combat.turn_index else ""
        status = "DEAD" if unit.hp == 0 else f"{unit.hp}/{unit.max_hp}"
        style = "dim strike" if unit.hp == 0 else ("bold" if pointer else "")
        combat_table.add_row(
            pointer,
            str(unit.initiative),
            unit.name,
            status,
            str(unit.ac),
            style=style,
        )

    return Columns([party_table, combat_table], equal=True, expand=True)


# Remove internal graph identifiers from human-readable DM narration.
# Substitute active-room exit keys with spaced display labels, then remove every
# adventure node ID. This is a presentation safeguard rather than a security
# boundary: simple substring replacement may also affect coincidental prose.
# Args: text is untrusted model narration; state supplies IDs/exit names.
# Returns: a cleaned copy; neither the conversation history nor state is changed.
def build_party_renderable(state: GameState):
    """Render only the party table; initiative has a dedicated sidebar."""
    party = Table(title=f"{state.module.overview.title} — {state.active_node.name}",
                  expand=True, box=box.SIMPLE_HEAVY)
    # Reserve compact widths for numeric values; let long inventories wrap in
    # the remaining area instead of squeezing every column equally.
    party.add_column("Character", no_wrap=True)
    party.add_column("Race", no_wrap=True)
    party.add_column("Class", no_wrap=True)
    party.add_column("HP", no_wrap=True, justify="right")
    party.add_column("AC", no_wrap=True, justify="right")
    party.add_column("Effects", overflow="fold", ratio=2)
    party.add_column("Coins (gp)", no_wrap=True, justify="right")
    party.add_column("Inventory", overflow="fold", ratio=5)
    for character in state.party.characters:
        coins = character.currency.copper_value / 100
        # Rich Text retains style spans while wrapping naturally at the column edge.
        inventory = build_inventory_renderable(character.inventory)
        unit = next((u for u in state.party.combat.order if u.is_player and u.name.casefold() == character.name.casefold()), None)
        status = []
        status.extend(
            f"{effect['name']} ({effect['object_name']})"
            for effect in state.party.environment.lighting_effects
            if effect.get('caster') == character.name or
               (effect.get('source') == 'item' and any(
                   light.id == effect['id'] and light.owner == character.name
                   for light in state.party.world_lights))
        )
        # Outside combat, the character sheet is the authoritative status store.
        # During combat, the live combatant carries the current effects, but
        # preserve sheet-backed statuses if the combatant has not been synced.
        source = unit if state.party.combat.active and unit is not None else character
        status.extend(source.conditions)
        status.extend(effect["name"] for effect in source.effect_state.get("active_effects", []))
        concentration = source.concentration
        if concentration:
            status.append("Concentrating: " + concentration.get("effect", "spell"))
        if unit is not None and character.reaction_policies:
            status.append("Reaction: " + ("used" if unit.reaction_used else "ready"))
        party.add_row(character.full_name, character.race or "—", character.class_name,
                      f"{character.hp}/{character.max_hp}", str(character.ac),
                      ", ".join(dict.fromkeys(status)) or "—",
                      f"{coins:.2f}", inventory)
    return party


def build_initiative_renderable(state: GameState):
    """Show the active initiative pointer, round and combatant health."""
    combat = state.party.combat
    table = Table(title=f"Initiative — Round {combat.round_num}" if combat.active else "Initiative",
                  box=box.SIMPLE, expand=True)
    table.add_column("", width=2, no_wrap=True)
    table.add_column("Init", justify="right", width=4)
    table.add_column("Combatant", overflow="fold", ratio=2)
    table.add_column("HP", justify="right", no_wrap=True)
    if not combat.active:
        table.add_row("", "", "No active combat", "")
    else:
        for index, unit in enumerate(combat.order):
            pointer = "▶" if index == combat.turn_index else ""
            health = "DOWN" if unit.hp <= 0 else f"{unit.hp}/{unit.max_hp}"
            style = "dim" if unit.hp <= 0 else ("bold yellow" if pointer else "")
            table.add_row(pointer, str(unit.initiative), unit.name, health, style=style)
    return table


def build_environment_renderable(state: GameState):
    """Render persisted, player-known scene conditions without DM secrets."""
    scene = state.party.environment
    table = Table(title="Environment", box=box.SIMPLE, expand=True, show_header=False)
    table.add_column("Field", style="cyan", width=10, no_wrap=True)
    table.add_column("Condition", overflow="fold", ratio=2)
    for label, value in (("Lighting", scene.lighting),
                         ("Light effects", ", ".join(e["name"] for e in scene.lighting_effects) or "None"),
                         ("Visibility", scene.visibility),
                         ("Terrain", scene.terrain), ("Weather", scene.weather),
                         ("Hazards", ", ".join(scene.hazards) or "None reported"),
                         ("Notes", scene.notes or "None")):
        table.add_row(label, value)
    return table


def sanitize_narration(text: str, state: GameState) -> str:
    """Strips any accidental raw exit keys or node IDs from DM output."""
    cleaned = text
    for exit_key in state.active_node.exits.keys():
        readable = exit_key.replace("_", " ")
        cleaned = cleaned.replace(f'"{exit_key}"', readable)
        cleaned = cleaned.replace(f"`{exit_key}`", readable)
        cleaned = cleaned.replace(exit_key, readable)
    for node_id in state.module.nodes.keys():
        cleaned = cleaned.replace(f'"{node_id}"', "")
        cleaned = cleaned.replace(f"`{node_id}`", "")
        cleaned = cleaned.replace(node_id, "")
    return cleaned
