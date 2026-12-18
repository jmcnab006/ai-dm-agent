import json
import os
from dotenv import load_dotenv
from openai import OpenAI
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from state_manager import GameState
from tools import TOOL_DEFINITIONS, execute_tool

load_dotenv()
console = Console()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def build_system_prompt(state: GameState) -> str:
    return f"""You are an expert D&D 5e Dungeon Master running a structured adventure.

CRITICAL RULES:
1. Never roll dice on behalf of the players. When an action requires an ability check, saving throw, or player attack roll, state the exact character, skill/roll type, and DC (e.g., "Valen, roll a DC 13 Perception check"), then STOP generating immediately and wait for the player's response.
2. Never reveal `dm_secrets` unless the players uncover them through successful checks or actions.
3. Always use your provided tools (`update_hp`, `modify_inventory`, `move_to_node`, `roll_monster_attack`) to change game state or resolve enemy attacks. Never track HP or items purely in text.
4. Keep narration atmospheric, concise, and focused on prompting the players' next choice.

CURRENT PARTY STATE:
{json.dumps(state.party.model_dump(), indent=2)}

ACTIVE ADVENTURE NODE ({state.party.current_node}):
{json.dumps(state.active_node.model_dump(), indent=2)}
"""


def render_party_hud(state: GameState) -> None:
    table = Table(title=f"Location: {state.active_node.name}", show_header=True)
    table.add_column("Character", style="cyan")
    table.add_column("Class", style="magenta")
    table.add_column("HP", style="green")
    table.add_column("AC", style="yellow")
    table.add_column("Inventory", style="white")

    for c in state.party.characters:
        table.add_row(c.name, c.char_class, f"{c.hp}/{c.max_hp}", str(c.ac), ", ".join(c.inventory))
    console.print(table)


def run_dm_turn(messages: list, state: GameState) -> str:
    # Always refresh system prompt with latest JSON state
    messages[0] = {"role": "system", "content": build_system_prompt(state)}

    while True:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            tools=TOOL_DEFINITIONS,
            temperature=0.7
        )
        msg = response.choices[0].message
        messages.append(msg)

        if msg.tool_calls:
            for call in msg.tool_calls:
                args = json.loads(call.function.arguments)
                result = execute_tool(call.function.name, args, state)
                console.print(f"[dim][Tool: {call.function.name} -> {result}][/dim]")
                messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": result
                })
        else:
            return msg.content or ""


def main():
    state = GameState()
    messages = [{"role": "system", "content": build_system_prompt(state)}]

    console.print(Panel.fit("[bold gold1]D&D 5e AI Dungeon Master[/bold gold1]\nType 'quit' to exit.", border_style="gold1"))
    render_party_hud(state)

    # Opening narration
    console.print(Panel(state.active_node.read_aloud, title="Dungeon Master", border_style="blue"))
    messages.append({"role": "assistant", "content": state.active_node.read_aloud})

    while True:
        user_input = console.input("\n[bold green]Party Action > [/bold green]").strip()
        if user_input.lower() in {"quit", "exit"}:
            break
        if not user_input:
            continue

        messages.append({"role": "user", "content": user_input})
        reply = run_dm_turn(messages, state)

        render_party_hud(state)
        console.print(Panel(reply, title="Dungeon Master", border_style="blue"))


if __name__ == "__main__":
    main()

