import argparse
import json
import sys
from collections import deque
from pathlib import Path
from typing import Dict, List, Set, Tuple

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, Field
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from state_manager import ADVENTURE_FILE, PARTY_FILE, AdventureModule, AdventureNode

load_dotenv()
console = Console()


class SuggestedConnection(BaseModel):
    from_node_id: str = Field(description="Existing reachable node ID (usually the central hub like ch1_02_dragons_rest)")
    exit_name: str = Field(description="Clean snake_case exit name, e.g., 'trail_to_seagrow_caves'")
    to_node_id: str = Field(description="The unreachable root node ID to connect")
    return_exit_name: str = Field(description="Clean snake_case return exit name, e.g., 'trail_to_dragons_rest'")


class GraphRepairPlan(BaseModel):
    connections: List[SuggestedConnection]


def load_module_and_start(
    adventure_path: Path, party_path: Path, override_start: str | None
) -> Tuple[AdventureModule, str]:
    if not adventure_path.exists():
        raise FileNotFoundError(f"Adventure file not found: {adventure_path}")

    with open(adventure_path, "r", encoding="utf-8") as f:
        raw_adv = json.load(f)

    if not raw_adv:
        raise ValueError("adventure.json is empty.")

    if "nodes" in raw_adv:
        module = AdventureModule(**raw_adv)
    else:
        module = AdventureModule(nodes={k: AdventureNode(**v) for k, v in raw_adv.items()})

    if not module.nodes:
        raise ValueError("adventure.json contains zero room nodes.")

    start_node = override_start
    if not start_node and party_path.exists():
        with open(party_path, "r", encoding="utf-8") as f:
            party_data = json.load(f)
            start_node = party_data.get("current_node")

    if not start_node or start_node not in module.nodes:
        fallback = next(iter(module.nodes.keys()))
        if start_node:
            console.print(
                f"[yellow]Warning: Start node '{start_node}' not found in adventure. Falling back to '{fallback}'.[/yellow]"
            )
        start_node = fallback

    return module, start_node


def get_reachable_set(nodes: Dict[str, AdventureNode], start_node: str) -> Set[str]:
    visited: Set[str] = {start_node}
    queue = deque([start_node])
    while queue:
        current = queue.popleft()
        for target_id in nodes[current].exits.values():
            if target_id in nodes and target_id not in visited:
                visited.add(target_id)
                queue.append(target_id)
    return visited


def find_disconnected_roots(nodes: Dict[str, AdventureNode], unreachable: List[str]) -> List[str]:
    """Finds the entry nodes of disconnected clusters (nodes with no inbound links from other unreachable nodes)."""
    unreachable_set = set(unreachable)
    inbound_counts = {nid: 0 for nid in unreachable}

    for nid in unreachable:
        for target in nodes[nid].exits.values():
            if target in unreachable_set and target != nid:
                inbound_counts[target] += 1

    roots = [nid for nid, count in inbound_counts.items() if count == 0]
    return roots if roots else unreachable[:1]


def auto_fix_module(module: AdventureModule, start_node: str, make_bidirectional: bool = True) -> List[str]:
    changes: List[str] = []
    nodes = module.nodes

    # 1. Prune broken links
    for nid, node in nodes.items():
        broken = [k for k, v in node.exits.items() if v not in nodes]
        for k in broken:
            target = node.exits.pop(k)
            changes.append(f"Removed broken exit '{k} -> {target}' from {nid}")

    # 2. Add missing return links so players cannot get trapped in one-way rooms
    if make_bidirectional:
        for nid, node in list(nodes.items()):
            for direction, target_id in list(node.exits.items()):
                target_node = nodes[target_id]
                if nid not in target_node.exits.values():
                    clean_slug = nid.split("_", 2)[-1] if "_" in nid else nid
                    return_key = f"return_to_{clean_slug}"
                    # Avoid overwriting an existing exit key
                    if return_key in target_node.exits:
                        return_key = f"back_to_{nid}"
                    target_node.exits[return_key] = nid
                    changes.append(f"Added return link '{return_key} -> {nid}' in {target_id}")

    # 3. Connect disconnected chapter/sub-area roots using GPT-4o
    reachable = get_reachable_set(nodes, start_node)
    unreachable = [nid for nid in nodes.keys() if nid not in reachable]

    while unreachable:
        roots = find_disconnected_roots(nodes, unreachable)
        client = OpenAI()

        reachable_summary = {
            nid: {"name": nodes[nid].name, "exits": nodes[nid].exits}
            for nid in reachable
        }
        roots_summary = {
            nid: {"name": nodes[nid].name, "read_aloud": nodes[nid].read_aloud[:200]}
            for nid in roots
        }

        prompt = f"""You are repairing a D&D 5e adventure graph. Connect each disconnected root node to the most logical reachable hub or parent room based on the Adventure Overview and room names.

ADVENTURE OVERVIEW:
{json.dumps(module.overview.model_dump(), indent=2)}

REACHABLE ROOMS:
{json.dumps(reachable_summary, indent=2)}

DISCONNECTED ENTRY ROOMS TO CONNECT:
{json.dumps(roots_summary, indent=2)}

Provide one SuggestedConnection per disconnected entry room.
"""
        with console.status("[bold cyan]Inferring missing chapter/area links with GPT-4o...[/bold cyan]"):
            completion = client.beta.chat.completions.parse(
                model="gpt-4o",
                messages=[{"role": "user", "content": prompt}],
                response_format=GraphRepairPlan,
                temperature=0.1,
            )

        plan: GraphRepairPlan = completion.choices[0].message.parsed
        made_progress = False

        for conn in plan.connections:
            if conn.from_node_id in reachable and conn.to_node_id in nodes:
                nodes[conn.from_node_id].exits[conn.exit_name] = conn.to_node_id
                changes.append(
                    f"Linked '{conn.from_node_id}' --({conn.exit_name})--> '{conn.to_node_id}'"
                )
                if make_bidirectional and conn.from_node_id not in nodes[conn.to_node_id].exits.values():
                    nodes[conn.to_node_id].exits[conn.return_exit_name] = conn.from_node_id
                    changes.append(
                        f"Linked '{conn.to_node_id}' --({conn.return_exit_name})--> '{conn.from_node_id}'"
                    )
                made_progress = True

        if not made_progress:
            # Fallback: link directly to start_node if LLM returned invalid IDs
            target = roots[0]
            nodes[start_node].exits[f"path_to_{target}"] = target
            nodes[target].exits[f"return_to_{start_node}"] = start_node
            changes.append(f"Fallback link '{start_node}' <-> '{target}'")

        reachable = get_reachable_set(nodes, start_node)
        unreachable = [nid for nid in nodes.keys() if nid not in reachable]

    return changes


def analyze_graph(module: AdventureModule, start_node: str) -> dict:
    nodes = module.nodes
    broken_links: List[Tuple[str, str, str]] = []
    dead_ends: List[str] = []
    one_way_exits: List[Tuple[str, str, str]] = []

    for nid, node in nodes.items():
        if not node.exits:
            dead_ends.append(nid)

        for direction, target_id in node.exits.items():
            if target_id not in nodes:
                broken_links.append((nid, direction, target_id))
            else:
                target_node = nodes[target_id]
                if nid not in target_node.exits.values():
                    one_way_exits.append((nid, direction, target_id))

    visited = get_reachable_set(nodes, start_node)
    unreachable = [nid for nid in nodes.keys() if nid not in visited]

    ov = module.overview
    missing_overview = []
    if not ov.title or ov.title == "Untitled Adventure":
        missing_overview.append("title")
    if not ov.backstory.strip():
        missing_overview.append("backstory")
    if not ov.player_hook.strip():
        missing_overview.append("player_hook")
    if not ov.main_antagonist_and_motives.strip():
        missing_overview.append("main_antagonist_and_motives")
    if not ov.campaign_goals:
        missing_overview.append("campaign_goals")

    return {
        "title": ov.title,
        "total_nodes": len(nodes),
        "reachable_count": len(visited),
        "start_node": start_node,
        "broken_links": broken_links,
        "unreachable": unreachable,
        "dead_ends": dead_ends,
        "one_way_exits": one_way_exits,
        "missing_overview": missing_overview,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Validate and auto-repair overview metadata, room connections, and reachability in adventure.json"
    )
    parser.add_argument("--adventure", type=Path, default=ADVENTURE_FILE, help="Path to adventure.json")
    parser.add_argument("--party", type=Path, default=PARTY_FILE, help="Path to party.json for starting node")
    parser.add_argument("--start", type=str, default=None, help="Explicit starting node_id to traverse from")
    parser.add_argument(
        "--fix",
        action="store_true",
        help="Automatically repair broken links, add missing return exits, and connect disconnected chapters",
    )
    parser.add_argument(
        "--no-bidirectional",
        action="store_true",
        help="When using --fix, only connect disconnected chapters without adding return links to one-way exits",
    )
    args = parser.parse_args()

    try:
        module, start_node = load_module_and_start(args.adventure, args.party, args.start)

        if args.fix:
            changes = auto_fix_module(
                module,
                start_node,
                make_bidirectional=not args.no_bidirectional,
            )
            if changes:
                with open(args.adventure, "w", encoding="utf-8") as f:
                    json.dump(module.model_dump(), f, indent=2)
                console.print(
                    Panel(
                        "\n".join(f"• {c}" for c in changes),
                        title=f"Applied {len(changes)} Graph Fixes to {args.adventure}",
                        border_style="cyan",
                    )
                )
            else:
                console.print("[green]No fixes needed — graph is already connected![/green]")

        report = analyze_graph(module, start_node)

        has_errors = bool(report["broken_links"] or report["unreachable"])
        status_color = "red" if has_errors else "green"
        status_label = "ISSUES FOUND" if has_errors else "GRAPH HEALTHY"

        overview_status = (
            f"[yellow]Missing overview fields: {', '.join(report['missing_overview'])}[/yellow]"
            if report["missing_overview"]
            else "[green]Complete[/green]"
        )

        console.print(
            Panel.fit(
                f"[bold {status_color}]{status_label}[/bold {status_color}] — [bold]{report['title']}[/bold]\n"
                f"Start Node: [cyan]{report['start_node']}[/cyan] | "
                f"Reachable: [green]{report['reachable_count']}/{report['total_nodes']}[/green] rooms\n"
                f"Adventure Overview: {overview_status}",
                title="Adventure Graph Validator",
                border_style=status_color,
            )
        )

        if report["broken_links"]:
            t_broken = Table(title="❌ Broken Exit Links (Target ID Missing)", border_style="red")
            t_broken.add_column("From Node", style="cyan")
            t_broken.add_column("Exit Name", style="yellow")
            t_broken.add_column("Missing Target ID", style="red")
            for src, direction, dst in report["broken_links"]:
                t_broken.add_row(src, direction, dst)
            console.print(t_broken)

        if report["unreachable"]:
            t_unreach = Table(title="⚠️ Unreachable Rooms (Disconnected from Start)", border_style="yellow")
            t_unreach.add_column("Node ID", style="cyan")
            t_unreach.add_column("Room Name", style="white")
            t_unreach.add_column("Available Exits", style="dim")
            for nid in report["unreachable"]:
                exits_str = ", ".join(f"{k} -> {v}" for k, v in module.nodes[nid].exits.items()) or "None"
                t_unreach.add_row(nid, module.nodes[nid].name, exits_str)
            console.print(t_unreach)

        if report["dead_ends"] or report["one_way_exits"]:
            t_warn = Table(title="ℹ️ Dead Ends & One-Way Transitions (Verify Intentional)", border_style="blue")
            t_warn.add_column("Type", style="magenta")
            t_warn.add_column("Node ID", style="cyan")
            t_warn.add_column("Details", style="white")
            for nid in report["dead_ends"]:
                t_warn.add_row("Dead End (0 exits)", nid, f"{module.nodes[nid].name} has no outbound exits.")
            for src, direction, dst in report["one_way_exits"]:
                t_warn.add_row("One-Way Exit", src, f"'{direction}' -> {dst} (no return link back to {src})")
            console.print(t_warn)

        if has_errors:
            sys.exit(1)

    except Exception as e:
        console.print(f"[bold red]Validation Failed:[/bold red] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
