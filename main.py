# Textual terminal frontend for the orchestrated AI Dungeon Master.
#
# This module only handles widgets, user input and rendering. The orchestrator
# owns prompts, model calls, tool flow and conversation persistence; the engine
# domains implement game mechanics and the state manager persists campaign data.
import argparse
import json
import shutil
from rich.markdown import Markdown as RichMarkdown
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Header, Input, Static

from state_manager import DATA_DIR, PARTY_FILE, SESSION_FILE, GameState
from ui.render import (
    build_party_renderable, build_initiative_renderable,
    build_environment_renderable, sanitize_narration,
)
from ui.styles import APP_CSS
from agent.orchestrator import AgentOrchestrator
from agent.prompt_composer import PromptComposer
from agent.intent_router import IntentRouter



# Retained for older callers; dynamically delegates to the prompt composer.
def build_system_prompt(state: GameState) -> str:
    """Compatibility helper: dynamically compose instructions from engine prompts."""
    return PromptComposer().compose(state, IntentRouter().route("", state))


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
    CSS = APP_CSS

    # Initialize Textual and the orchestrator; no fixed system prompt is saved.
    # Session history stores only actual user/assistant/tool messages.
    # Args: debug enables rendering of model tool arguments and tool results.
    # Raises: file/JSON/Pydantic errors when mandatory state cannot be loaded.
    def __init__(self, debug: bool = False):
        super().__init__()
        self.debug_mode = debug
        self.game_state = GameState()
        self.agent = AgentOrchestrator(self.game_state)
        self.messages = []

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

        if cmd.startswith("/reaction ") or cmd.startswith("/reactions "):
            from agent.reaction_commands import run_reaction_command
            try:
                reply = run_reaction_command(self.game_state, user_text)
            except ValueError as exc:
                reply = f"Reaction command: {exc}"
            self.append_story_widget(Static(reply))
            self.refresh_hud()
            return

        if cmd == "/debug":
            self.action_toggle_debug()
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
            # Interpret inline key=value roll declarations without changing
            # game state. The DM still selects mechanics and relevant tools.
            model_text = self.agent.prepare_player_action(user_text)
        except ValueError as exc:
            self.append_story_widget(Static(f"[bold red]Inline roll:[/bold red] {exc}"))
            return
        self.append_story_widget(
            Static(Text.assemble(("Party Action >", "bold"), f" {user_text}"), classes="player-msg")
        )
        self.messages.append({"role": "user", "content": model_text})
        self.game_state.save_history(self.messages)
        # Inline draw/stow declarations are applied synchronously by the
        # orchestrator before the model worker runs. Reflect those inventory
        # changes immediately; tool-driven changes refresh via on_tool below.
        self.refresh_hud()

        event.input.disabled = True
        event.input.placeholder = "Dungeon Master is thinking..."
        self.process_dm_turn()

    # The worker delegates model/tool flow to AgentOrchestrator; only UI
    # callbacks enter the Textual event loop via call_from_thread().
    @work(exclusive=True, thread=True)
    def process_dm_turn(self) -> None:
        """Run one orchestrated model turn off the Textual UI thread."""
        input_box = self.query_one("#action-input", Input)

        def on_tool(name: str, args: dict, result: str) -> None:
            if self.debug_mode:
                debug_text = (
                    f"[bold yellow]TOOL CALL:[/bold yellow] {name}({json.dumps(args)})\n"
                    f"[bold cyan]RESULT:[/bold cyan]    {result}"
                )

                def render_debug() -> None:
                    panel = Static(debug_text, classes="debug-box")
                    panel.border_title = "Debug"
                    self.append_story_widget(panel)

                self.call_from_thread(render_debug)
            self.call_from_thread(self.refresh_hud)

        try:
            reply = self.agent.run_turn(self.messages, on_tool=on_tool)
            clean_reply = sanitize_narration(reply, self.game_state)

            def render_reply() -> None:
                panel = Static(RichMarkdown(clean_reply), classes="dm-box")
                panel.border_title = "Dungeon Master"
                self.append_story_widget(panel)
                self.refresh_hud()

            self.call_from_thread(render_reply)
        except Exception as exc:
            self.call_from_thread(
                self.append_story_widget,
                Static(Text.assemble(("Error: ", "bold red"), str(exc))),
            )
        finally:
            def reenable_input() -> None:
                input_box.disabled = False
                input_box.placeholder = "Describe your action, enter rolls, or type /debug, /newgame, quit..."
                input_box.focus()

            self.call_from_thread(reenable_input)


# Entrypoint exposes --debug; game paths and model remain configurable in
# the underlying state/orchestrator modules, not via command-line options.
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the D&D 5e AI Dungeon Master CLI")
    parser.add_argument("--debug", action="store_true", help="Start with tool JSON debug output enabled")
    args = parser.parse_args()
    DungeonMasterApp(debug=args.debug).run()
