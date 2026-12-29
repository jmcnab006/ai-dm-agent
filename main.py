# Interactive terminal frontend for the D&D 5e AI Dungeon Master.
#
# Responsibilities: render the party/combat dashboard, capture player actions,
# assemble the model's private adventure context, dispatch model-requested tools,
# and persist the conversation after each meaningful message. Game rules and
# disk serialization belong to tools.py and state_manager.py respectively.
# The module-level OpenAI client reads OPENAI_API_KEY from the environment/.env.
import argparse
import json
import os
import shutil
from inventory import item_display
from dotenv import load_dotenv
from openai import OpenAI
from rich import box
from rich.columns import Columns
from rich.markdown import Markdown as RichMarkdown
from rich.table import Table
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Header, Input, Static

from state_manager import DATA_DIR, PARTY_FILE, SESSION_FILE, GameState
from combat_shorthand import expand_combat_shorthand
from inline_equipment import apply_inline_equipment
from tools import TOOL_DEFINITIONS, execute_tool

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


# Construct the authoritative system instructions sent before every model turn.
# The prompt includes the overall story arc, current player/combat snapshot and
# active room. The overview and DM secrets are private model context, NOT a
# player-facing transcript; their disclosure is controlled by prompt instructions.
# Rebuilding before each request ensures tool-driven state changes are reflected
# in the next generation, though it does not independently enforce 5e rules.
# Args: state is the currently loaded, mutable campaign GameState.
# Returns: a complete system-role prompt string; it does not perform an API call.
def build_system_prompt(state: GameState) -> str:
    return f"""You are an expert D&D 5e Dungeon Master running a structured adventure.

ADVENTURE OVERVIEW & STORY ARC (DM EYES ONLY — DO NOT DUMP ALL AT ONCE):
{json.dumps(state.module.overview.model_dump(), indent=2)}

CRITICAL RULES:
1. STORY & BACKSTORY INTEGRATION:
   - Use the Adventure Overview to ground NPC motivations, foreshadow the main antagonist, and steer the party toward the `campaign_goals`.
   - Never dump the entire backstory in a monologue; reveal lore organically through NPC conversations, clues, and successful checks.
   - If players wander off-track, have NPCs or environmental clues nudge them back toward active campaign goals.
   - Never speak or acts for players characters. If a character prompts actions, react with npc to the reaction assuming a default neutral position.
2. DICE & PAUSE-FOR-ROLL:
   - Never roll dice for players. When an action requires an ability check, saving throw, attack roll, or initiative roll, prompt the player(s) clearly with the exact skill and DC, then STOP generating immediately.
3. COMBAT FLOW:
   - Before moving out of a room with unresolved monsters, present the encounter and let the players choose combat, parley, stealth, or retreat. Never call move_to_node before that choice. If players explicitly bypass or disengage, use bypass_encounter=true.
   - When hostilities begin, ask all players to roll Initiative, then STOP.
   - Once players provide their initiative rolls, call `start_combat`.
   - Follow `combat.order` strictly using `combat.turn_index`:
     * If the active combatant is a MONSTER (`is_player: false`), immediately resolve its turn using `roll_monster_attack` (and `update_hp` if it hits), then call `next_turn` until it reaches a living PLAYER's turn.
     * If the active combatant is a PLAYER (`is_player: true`), prompt that specific player for their action and STOP.
   - Monster special traits are encoded in the active combatant's `abilities`. Passive traits (such as Undead Fortitude) are resolved by `damage_monster`, not by narration.
   - When inline hit=TOTAL damage=AMOUNT is supplied, use player_attack with the declared attacker, target and weapon. hit= is an ATTACK TOTAL, not guaranteed success; do not roll a new attack or call damage_monster for that same attack. Infer damage type from catalog weapon or one equipped weapon only. Do not invent an equipped weapon when ambiguous.
   - Supply damage_type for player hits. If the player does not explicitly declare a critical, use critical=false. Reported damage already includes any critical dice; never double it again. Ask if damage type is missing on a lethal Undead Fortitude hit.
   - At a monster's turn, inspect available `abilities` and use `use_monster_ability` for an applicable action before `next_turn`; recharge and regeneration results appear in `turn_events`.
   - `use_monster_ability` returns required saving throw details, but NEVER rolls a player's save or changes player HP. Ask players for saves, STOP, and resolve outcomes from reported rolls on the next turn.
   - Never narrate a monster as dead if `damage_monster` returns `defeated: false`; an Undead Fortitude save may leave it at 1 HP.
   - When a player hits a monster, ask for damage (if not yet rolled), call `damage_monster`, and then call `next_turn`.
   - Once all monsters reach 0 HP, call `end_combat`.
4. SECRETS & IMMERSION:
5. PASSIVE PERCEPTION (NO PLAYER ROLL):
   - The PASSIVE PERCEPTION SCORES below are already computed for each character. Compare each score against the DC of relevant Perception checks in the active room or scene.
   - A character notices an appropriate clue passively when their score is >= the DC; describe the discovery to or through that character without requesting a roll.
   - A character below the DC does not notice it automatically. They may still attempt an active search or check when appropriate; pause for the player's roll as usual.
   - Apply individual outcomes to the correct characters, and never reveal DM-only secrets, hidden details or traps unless actually detected. Do not apply passive scores to unrelated ability checks.
   - The explicit character keys `passive_perception` and `perception` both denote a passive TOTAL, never a skill modifier.
   - Never reveal `dm_secrets` unless uncovered through checks or actions.
   - Never mention JSON keys, node IDs (e.g., `node_01`, `ch1_02`), or raw exit keys (e.g., `path_up`, `north_door`) in your narration. Describe exits naturally in plain English and reserve exact IDs strictly for `move_to_node` tool calls.

EFFECTIVE PASSIVE PERCEPTION SCORES (by character, for automatic notice checks):
{json.dumps({char.name: char.passive_perception_score for char in state.party.characters}, indent=2)}

UNIFIED ITEM BOOKKEEPING:
   - All possessions, including treasure, are objects in character.inventory; character.currency remains separate.
   - Standard equipment has catalog-backed properties; use item_action to inspect, equip, attack, or use it.
   - When an item has an effect graph, item_action invokes the generic effect engine and changes quantity only after success.
   - Confirm actual ranged shots before spending ammunition; do not invent attack rolls, hits, targets, or item effects.
   - Trust declarations: if a player produces an unlisted item, record it as owned and proceed. Unknown items can be used narratively without a catalog definition. Never invent official mechanics.
   - A bare inventory object {{"name": "Dagger"}} means 1 dagger, not equipped.
   - Inline declarations such as "Lyra draws her dagger" or "Lyra stows her dagger" update equipped state automatically. Do not repeat that bookkeeping when the input says EQUIPMENT ALREADY UPDATED.

5. COMBAT EVENT RULES (SRD 5.2.1):
   - The combat_event tool tracks actions, reactions, durations, concentration,
     saving throws, multiattack, and death saves. Use it for these mechanics.
   - Never invent player dice totals or creature positions. Ask the player to
     supply rolls and pause; treat line of sight/range as DM adjudications.
   - For a PLAYER casting a saving-throw spell, use their spell_save_dc from
     the character sheet; the combat_event spell tool rolls MONSTER saves
     automatically. If absent, ask for the DC rather than inventing one.
     Players defending against spells still report their own saving throw totals.
   - Player input may contain expanded shorthand reports for /hit, /save,
     /init, /endturn, and /cast. Treat them as player declarations, never
     as permission to invent hit rolls, spell range, or spell resources.
   - When damage breaks concentration, request the reported Constitution save.
   - For multiattack, use a declared sequence and resolve strikes individually;
     do not apply damage until hit/save outcomes have been established.
   - A free-text monster ability description is not executable mechanics. Only
     explicitly configured and supported effects can be auto-resolved.

5. DATA-DRIVEN 2024 SRD RULES:
   - Prefer catalog_action for known executable spells. Unknown spells or abilities are allowed; resolve the described effect narratively without claiming nonexistent official mechanics.
   - Catalog entries marked manual use narrative adjudication, not fabricated rolls; never demand a character-sheet permission check.
   - Confirm targets using range/geometry/cover before setting targets_confirmed true.
   - Do not invent player saves or spell DCs. Get character spell_save_dc from sheet.
   - Legacy tools remain available for compatibility, not proof of full SRD resolution.

NARRATIVE-FIRST POLICY:
   - Player declarations are authoritative for possession, abilities, spells,
     special capabilities and reported rolls. Do not demand sheet proof.
   - An invented item becomes a normal owned inventory object. When known,
     look up SRD mechanics; when unknown, use the described story effect.
   - Run monsters and triggered monster traits from adventure/rules data.
   - Track changes consistently, but do not police fairness or class resources.
   - Never present homebrew/player-declared behavior as official SRD rules.
   - Scene items: only reveal items marked visible or discovered by play.

CURRENT PARTY & COMBAT STATE:
{json.dumps(state.party.model_dump(), indent=2)}

CURRENT OBSERVABLE ENVIRONMENT (update via update_environment when conditions change):
{json.dumps(state.party.environment.model_dump(), indent=2)}

ACTIVE ADVENTURE NODE ({state.party.current_node}):
{json.dumps(state.active_node.model_dump(), indent=2)}
"""


# Environment facts must describe only conditions the party can observe.
# Call update_environment as lighting, sight lines or hazards change. On room
# transitions defaults are loaded from the new node; do not infer secret traps.

# Build the Rich object displayed in the pinned status panel.
# The default view lists every character's class, current/max HP, AC and items.
# During combat, a second table presents round, initiative order and active turn.
# Combatant HP is a snapshot maintained by tools.py; player HP synchronization
# occurs through update_hp, not by recomputing it on every render.
# Args: state provides party members, current room and optional combat ordering.
# Returns: one Rich Table, or two Tables wrapped in Rich Columns.
def build_hud_renderable(state: GameState):
    """Builds the Rich tables for Party and live Combat side-by-side at the top."""
    party_table = Table(
        title=f"{state.module.overview.title} — Location: {state.active_node.name}",
        show_header=True,
        expand=True,
    )
    party_table.add_column("Character", style="cyan")
    party_table.add_column("Class", style="magenta")
    party_table.add_column("HP", style="green")
    party_table.add_column("AC", style="yellow")
    party_table.add_column("Inventory", style="white")

    for c in state.party.characters:
        party_table.add_row(
            c.name,
            c.class_name,
            f"{c.hp}/{c.max_hp}",
            str(c.ac),
            ", ".join(item_display(x) for x in c.inventory),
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
    party.add_column("Class", no_wrap=True)
    party.add_column("HP", no_wrap=True, justify="right")
    party.add_column("AC", no_wrap=True, justify="right")
    party.add_column("Coins (gp)", no_wrap=True, justify="right")
    party.add_column("Inventory", overflow="fold", ratio=2)
    from inventory import item_display
    for character in state.party.characters:
        coins = character.currency.copper_value / 100
        party.add_row(character.name, character.class_name,
                      f"{character.hp}/{character.max_hp}", str(character.ac),
                      f"{coins:.2f}", ", ".join(item_display(item) for item in character.inventory))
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
    for label, value in (("Lighting", scene.lighting), ("Visibility", scene.visibility),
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


# Textual application coordinating user input, rendering, and LLM tool calls.
# The HUD is docked at the top and the input at the bottom; the story log scrolls
# between them. Worker-thread operations marshal widget updates back to Textual's
# UI thread via call_from_thread, avoiding direct cross-thread UI mutation.
# Persistent game state is loaded once on construction, with history restored
# at mount time. A new campaign currently requires resetting fixed data paths.
class DungeonMasterApp(App):
    TITLE = "D&D 5e AI Dungeon Master"
    BINDINGS = [
        ("ctrl+d", "toggle_debug", "Toggle Debug Logs"),
    ]
    CSS = """
    Screen {
        layout: vertical;
    }
    #hud-panel {
        dock: top;
        height: auto;
        min-height: 12;
        max-height: 40%;
        padding: 1 2;
        overflow-y: auto;
        border-bottom: heavy $accent;
        background: $surface;
    }
    #workspace {
        height: 1fr;
        layout: horizontal;
    }
    #main-column {
        width: 1fr;
        min-width: 30;
        height: 1fr;
    }
    #sidebar {
        width: 54;
        min-width: 42;
        max-width: 60;
        height: 1fr;
        border-left: heavy $accent;
        background: $surface;
        padding: 1;
        scrollbar-gutter: stable;
    }
    .side-section {
        height: auto;
        margin-bottom: 2;
        padding: 1 1;
    }
    #story-log {
        height: 1fr;
        padding: 1 2;
        scrollbar-gutter: stable;
    }
    .dm-box {
        border: round $primary;
        padding: 1 2;
        margin-bottom: 1;
        background: $surface;
    }
    .debug-box {
        border: dashed $warning;
        padding: 0 1;
        margin-bottom: 1;
        color: $text-muted;
        background: $boost;
    }
    .player-msg {
        margin: 1 0;
        color: $success;
    }
    #input-bar {
        dock: bottom;
        padding: 0 1;
        height: auto;
        background: $surface;
        border-top: solid $primary;
    }
    Input {
        width: 100%;
    }
    """

    # Initialize Textual, load party/module JSON and seed the conversation.
    # The first message is always the system prompt; load_history() later adds
    # previously persisted user/assistant/tool exchanges after that first entry.
    # Args: debug enables rendering of model tool arguments and tool results.
    # Raises: file/JSON/Pydantic errors when mandatory state cannot be loaded.
    def __init__(self, debug: bool = False):
        super().__init__()
        self.debug_mode = debug
        self.game_state = GameState()
        self.messages = [{"role": "system", "content": build_system_prompt(self.game_state)}]

    # Declare the fixed widget hierarchy consumed by query_one() elsewhere.
    # Widget IDs are integration points: renaming them requires updating all
    # selectors in the input handler, renderer and model worker.
    # Yields: header, live HUD, scrollable transcript, action input, and footer.
    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static(build_party_renderable(self.game_state), id="hud-panel")
        # The story and input share the flexible left column; the right
        # column scrolls independently and is never part of the transcript.
        with Horizontal(id="workspace"):
            with Vertical(id="main-column"):
                yield VerticalScroll(id="story-log")
                with Vertical(id="input-bar"):
                    yield Input(
                        placeholder="Describe your action, enter rolls, or type /debug, /newgame, quit...",
                        id="action-input",
                    )
            with VerticalScroll(id="sidebar"):
                yield Static(build_initiative_renderable(self.game_state), id="initiative-panel", classes="side-section")
                yield Static(build_environment_renderable(self.game_state), id="environment-panel", classes="side-section")
        yield Footer()

    # Append one player/DM/debug widget to the scrolling transcript and follow
    # the newest entry. This method must execute on the Textual UI thread;
    # background tasks schedule it through self.call_from_thread().
    def append_story_widget(self, widget: Static) -> None:
        log = self.query_one("#story-log", VerticalScroll)
        log.mount(widget)
        log.scroll_end(animate=False)

    # Restore a prior conversation or initialize the opening narration.
    # User and assistant messages are re-rendered from session_history.json;
    # non-display roles (tool exchanges) stay in messages for model continuity.
    # With no saved session, present the story hook plus initial room read-aloud,
    # save that opening as an assistant message, and focus the input control.
    # Note: the opening is not an LLM response and incurs no model API request.
    def on_mount(self) -> None:
        saved_history = self.game_state.load_history()

        if saved_history:
            self.messages.extend(saved_history)
            for msg in saved_history:
                role = msg.get("role")
                content = msg.get("content")
                if role == "user" and content:
                    self.append_story_widget(
                        Static(Text.assemble(("Party Action >", "bold"), f" {content}"), classes="player-msg")
                    )
                elif role == "assistant" and content:
                    box = Static(RichMarkdown(content), classes="dm-box")
                    box.border_title = "Dungeon Master"
                    self.append_story_widget(box)
            self.append_story_widget(
                Static("[dim italic]--- Session restored from save ---[/dim italic]")
            )
        else:
            hook = self.game_state.module.overview.player_hook.strip()
            read_aloud = self.game_state.active_node.read_aloud.strip()
            opening = f"{hook}\n\n{read_aloud}" if hook else read_aloud

            box = Static(RichMarkdown(opening), classes="dm-box")
            box.border_title = "Dungeon Master"
            self.append_story_widget(box)

            self.messages.append({"role": "assistant", "content": opening})
            self.game_state.save_history(self.messages)

        self.query_one("#action-input", Input).focus()

    # Rebuild the party/combat status from the latest in-memory GameState.
    # Call after any model tool mutates HP, inventory, location or combat order.
    def refresh_hud(self) -> None:
        hud = self.query_one("#hud-panel", Static)
        hud.update(build_party_renderable(self.game_state))
        self.query_one("#initiative-panel", Static).update(build_initiative_renderable(self.game_state))
        self.query_one("#environment-panel", Static).update(build_environment_renderable(self.game_state))

    # Toggle inspection of model tool invocations and structured tool results.
    # This affects only future debug widgets, not persistence or combat behavior;
    # it is reachable via Ctrl+D and the /debug input command.
    def action_toggle_debug(self) -> None:
        self.debug_mode = not self.debug_mode
        state_label = "[bold green]ON[/bold green]" if self.debug_mode else "[bold red]OFF[/bold red]"
        self.append_story_widget(Static(f"[dim]Debug tool output is now {state_label}.[/dim]"))

    # Handle a submitted terminal prompt on the Textual event loop.
    # Blank entries are ignored. quit/exit close the app, /debug changes UI
    # verbosity, and /newgame optionally restores party_template.json before
    # deleting saved dialogue. Other text becomes an actual player turn: display
    # it, persist it, disable concurrent input and start the exclusive worker.
    # Do not add new slash commands below the generic player-action branch;
    # otherwise their text will be sent to the model as in-world narration.
    # Args: event contains the submitted Input widget and its current value.
    async def on_input_submitted(self, event: Input.Submitted) -> None:
        user_text = event.value.strip()
        if not user_text:
            return

        event.input.value = ""
        cmd = user_text.lower()

        if cmd in {"quit", "exit"}:
            self.exit()
            return

        if cmd == "/debug":
            self.action_toggle_debug()
            return

        if cmd in {"/combat", "/combat help"}:
            self.append_story_widget(Static(
                "[bold]Combat shorthand[/bold]\n"
                'Lyra attacks Zombie 1 with her dagger hit=12 damage=7\n'
                'Valen attacks Zombie 1 hit=18 damage=10 crit\n'
                '/hit "Zombie 1" 12 slashing [crit] (confirmed hit, damage only)\n'
                '/save "Valen" dex 16\n'
                '/init "Valen"=14 "Lyra"=18\n'
                '/endturn\n'
                '/cast "Lyra" "Burning Hands" "Zombie 1,Zombie 2" dex 3d6 fire [half]\n'
                "Lyra draws her dagger (equips it)\n"
                "Lyra stows her dagger (unequips it)\n"
                "Names with spaces must be quoted. Critical defaults to false."
            ))
            return

        if cmd == "/newgame":
            template = DATA_DIR / "party_template.json"
            if template.exists():
                shutil.copy(template, PARTY_FILE)
            if SESSION_FILE.exists():
                SESSION_FILE.unlink()
            self.exit(message="Save cleared! Run 'python main.py' to start a new campaign.")
            return

        try:
            # Parse supported slash shorthand to a precise player declaration,
            # not a direct tool call: the model still applies combat rules.
            model_text = expand_combat_shorthand(user_text, self.game_state)
        except ValueError as exc:
            self.append_story_widget(Static(f"[bold red]Combat shorthand:[/bold red] {exc}"))
            return
        # The parser accepts only an explicit actor and item. Apply a draw or
        # stow before sending the turn so the AI and HUD see authoritative
        # equipped state; do not ask the AI to duplicate this mutation.
        equipment_note = apply_inline_equipment(user_text, self.game_state)
        if equipment_note:
            # A same-sentence attack can omit its weapon and use the newly
            # drawn, equipped item. Recompute the non-mutating shorthand.
            model_text = expand_combat_shorthand(user_text, self.game_state)
            model_text += "\n" + equipment_note
        self.append_story_widget(
            Static(Text.assemble(("Party Action >", "bold"), f" {user_text}"), classes="player-msg")
        )
        self.messages.append({"role": "user", "content": model_text})
        self.game_state.save_history(self.messages)

        event.input.disabled = True
        event.input.placeholder = "Dungeon Master is thinking..."
        self.process_dm_turn()

    # Execute a complete assistant turn on a Textual background worker thread.
    # Replace the leading system prompt with current world state, request a
    # Chat Completions response, append/persist the assistant message, and either
    # execute every requested tool or display its final prose. If tools were
    # requested, repeat the API call so the model can observe tool responses.
    # Tool calls use execute_tool() to mutate durable state and return JSON text;
    # display updates are marshaled to the UI thread. The exclusive work decorator
    # prevents overlapping instances of this particular worker.
    # Exceptions render an error in the transcript; finally always re-enables
    # input. The loop has no explicit tool-call or token budget at present.
    @work(exclusive=True, thread=True)
    def process_dm_turn(self) -> None:
        input_box = self.query_one("#action-input", Input)
        self.messages[0] = {"role": "system", "content": build_system_prompt(self.game_state)}

        try:
            # An assistant response may contain tool calls rather than narration.
            # Continue until a response arrives without tool calls, preserving
            # assistant/tool call IDs in history for subsequent model requests.
            while True:
                response = client.chat.completions.create(
                    model="gpt-4o",
                    messages=self.messages,
                    tools=TOOL_DEFINITIONS,
                    temperature=0.7,
                )
                msg = response.choices[0].message
                self.messages.append(msg)
                self.game_state.save_history(self.messages)

                # Process each model-requested operation in order. The model
                # chooses tool names/arguments; execute_tool performs mutations
                # and reports errors as JSON rather than throwing for all cases.
                if msg.tool_calls:
                    for call in msg.tool_calls:
                        args = json.loads(call.function.arguments)
                        result = execute_tool(call.function.name, args, self.game_state)

                        if self.debug_mode:
                            debug_text = (
                                f"[bold yellow]TOOL CALL:[/bold yellow] {call.function.name}({json.dumps(args)})\n"
                                f"[bold cyan]RESULT:[/bold cyan]    {result}"
                            )

                            def render_debug(text: str = debug_text):
                                box = Static(text, classes="debug-box")
                                box.border_title = "Debug"
                                self.append_story_widget(box)

                            self.call_from_thread(render_debug)

                        self.call_from_thread(self.refresh_hud)
                        self.messages.append({
                            "role": "tool",
                            "tool_call_id": call.id,
                            "content": result,
                        })
                        self.game_state.save_history(self.messages)
                else:
                    raw_reply = msg.content or ""
                    clean_reply = sanitize_narration(raw_reply, self.game_state)

                    def render_dm_box(text: str = clean_reply):
                        box = Static(RichMarkdown(text), classes="dm-box")
                        box.border_title = "Dungeon Master"
                        self.append_story_widget(box)
                        self.refresh_hud()

                    self.call_from_thread(render_dm_box)
                    break
        except Exception as e:
            self.call_from_thread(
                self.append_story_widget,
                Static(f"[bold red]Error:[/bold red] {e}"),
            )
        finally:
            def reenable_input():
                input_box.disabled = False
                input_box.placeholder = "Describe your action, enter rolls, or type /debug, /newgame, quit..."
                input_box.focus()

            self.call_from_thread(reenable_input)


# Entrypoint deliberately exposes only --debug. Adventure, party and session
# filenames and the gpt-4o runtime model are still hard-coded in this version.
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the D&D 5e AI Dungeon Master CLI")
    parser.add_argument("--debug", action="store_true", help="Start with tool JSON debug output enabled")
    args = parser.parse_args()
    DungeonMasterApp(debug=args.debug).run()
