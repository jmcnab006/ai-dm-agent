# Offline adventure importer: source prose/PDF -> structured D&D encounter graph.
# This script uses the OpenAI API to interpret source material and Pydantic
# Structured Outputs to constrain responses. It prepares data for main.py but
# does not itself run a game. Review generated lore, stats and topology before
# relying on them; model-extracted content can omit or invent details.
import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from dotenv import load_dotenv
from pypdf import PdfReader
from pydantic import BaseModel, Field
from rich.console import Console
from rich.panel import Panel

from state_manager import ADVENTURE_FILE, AdventureOverview, Check, Monster, AdventureItemPlacement, AdventureModule
from adventure_items import audit_adventure_items

load_dotenv()
console = Console()


# Strict Structured-Output models (OpenAI response_format forbids Dict[str, Any])
# Temporary structured-output edge representation; direction labels and target IDs become the runtime exits dictionary after cross-reference filtering.
class ExitEntry(BaseModel):
    direction: str = Field(
        description="Direction or door name, e.g., 'north_door', 'stairs_down', 'mountain_trail'"
    )
    target_node_id: str = Field(description="The target node_id this exit leads to")


# Intermediate LLM response model for one scene. An exits list is used because the structured-output response requires explicit field models.
class ParsedAdventureNode(BaseModel):
    name: str
    read_aloud: str
    dm_secrets: str
    checks: List[Check]
    monsters: List[Monster]
    # Include carried, found, awarded, hidden and container-held items when described.
    items: List[AdventureItemPlacement]
    exits: List[ExitEntry]


# Pairs a durable, prefixed node_id with its parsed scene, avoiding ambiguous scene names as graph identifiers.
class ParsedNodeEntry(BaseModel):
    node_id: str = Field(
        description="Clean snake_case identifier prefixed with chapter/area, e.g., 'ch1_01_dragons_rest', 'ch2_01_fungal_grotto'"
    )
    node: ParsedAdventureNode


# Structured response root, combining campaign overview and all generated scenes for the current input batch.
class ParsedAdventure(BaseModel):
    overview: AdventureOverview
    nodes: List[ParsedNodeEntry]


# Read one supported source document into plain text for the model.
# PDF page arguments are one-based and end-inclusive from a caller perspective;
# pypdf uses zero-based indices internally. Markdown/text are decoded as UTF-8,
# and PDF page options are ignored for those formats. Scanned/image-only PDFs
# may yield empty text because OCR is not performed by this function.
# Args: file_path is .pdf/.md/.txt; start_page/end_page optionally constrain PDF.
# Returns: concatenated text, with blank lines separating PDF pages.
# Raises: FileNotFoundError/ValueError for invalid source or page range.
def extract_text(
    file_path: Path,
    start_page: Optional[int] = None,
    end_page: Optional[int] = None,
) -> str:
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(file_path))
        total_pages = len(reader.pages)

        start_idx = max(0, (start_page - 1) if start_page is not None else 0)
        end_idx = min(total_pages, end_page if end_page is not None else total_pages)

        if start_idx >= end_idx:
            raise ValueError(
                f"Invalid page range: start-page ({start_page}) must be <= end-page ({end_page}) within {total_pages} total pages."
            )

        console.print(f"[dim]Reading PDF pages {start_idx + 1} to {end_idx} of {total_pages}...[/dim]")
        pages = [reader.pages[i].extract_text() or "" for i in range(start_idx, end_idx)]
        return "\n\n".join(pages)

    elif suffix in {".md", ".txt"}:
        if start_page is not None or end_page is not None:
            console.print("[yellow]Note: --start-page and --end-page are ignored for Markdown/text files.[/yellow]")
        return file_path.read_text(encoding="utf-8")
    else:
        raise ValueError(f"Unsupported file format '{suffix}'. Use .pdf, .md, or .txt")


# Ask GPT-4o to transform text into a typed overview and room graph.
# The instructions separate player-visible descriptions from DM-only clues,
# extract DC outcomes/creatures, and require prefixed node IDs. Previously
# imported node IDs are supplied as potential destinations when appending.
# Every generated exit is checked against generated OR existing IDs; broken
# references are pruned with a warning instead of entering the output graph.
# Args: raw_text is source material; existing_node_ids supports inter-chapter
# links; prefix disambiguates IDs between repeated import batches.
# Returns: (overview dictionary, {node_id: room_dictionary}).
# Side effects: remote API usage/cost and Rich progress/warning output.
def convert_to_adventure_module(
    raw_text: str,
    existing_node_ids: Optional[Set[str]] = None,
    prefix: str = "",
) -> Tuple[dict, Dict[str, dict]]:
    prefix_instruction = (
        f"Prefix every `node_id` with '{prefix}_' (e.g., '{prefix}_01_entrance')."
        if prefix
        else "Use a descriptive chapter/area prefix on every `node_id` (e.g., 'ch1_01_entrance') so IDs never collide across chapters."
    )

    existing_context = (
        f"\nEXISTING NODE IDS ALREADY IN ADVENTURE (you may link exits to these):\n{sorted(existing_node_ids)}\n"
        if existing_node_ids
        else ""
    )

    system_prompt = f"""You are an expert D&D 5e module architect. Convert the provided adventure text into a structured Adventure Overview and a graph of rooms/scenes.

EXTRACTION RULES:
1. Adventure Overview (`overview`):
   - Extract the adventure's `title`, historical `backstory`, `player_hook` (why the party is here), `main_antagonist_and_motives`, `key_npcs_and_factions`, and `campaign_goals` (major objectives required to complete the adventure).
   - If the provided text slice is a middle/later chapter without background lore, leave overview fields empty or list only newly introduced major NPCs/goals.
2. Room Splitting (`nodes`):
   - Create one `ParsedNodeEntry` per distinct room, numbered area, or major encounter scene. {prefix_instruction}
3. Read-Aloud Text (`read_aloud`):
   - Extract boxed/quoted descriptive text meant for players. If none exists, write a concise 2-3 sentence sensory description without spoilers.
4. DM Secrets (`dm_secrets`):
   - Put all hidden traps, secret doors, NPC motives, treasure locations, and conditional triggers here.
5. Skill Checks (`checks`):
   - Extract every skill check or saving throw mentioned in the room (e.g., "DC 14 Wisdom (Perception)" -> skill="Perception", dc=14) along with clear `success` and `failure` outcomes.
6. Monsters (`monsters`):
   - Extract all hostile creatures present in the room. If exact 5e stats aren't written in the text, populate standard D&D 5e SRD stats for that creature (AC, HP, dex_mod, attack_bonus, damage_dice). List multiple identical monsters as separate entries.
7. Scene items (`items`):
   - Extract ALL explicitly mentioned equipment, ammunition, consumables, loot,
     treasures, containers, and NPC-carried items where relevant to play.
   - Store exact names, optional descriptions and placement/location, quantity,
     and whether hidden from players. Use [] when none are described.
   - Standard SRD items resolve by name; non-SRD items are registered in the
     adventure-local items registry after extraction, never in base SRD rules.
   - Do not hallucinate loot or item properties not supported by the source.
8. Exits (`exits`):
   - Map directional or named exits strictly using the `node_id` values defined in your output list or existing adventure IDs.
{existing_context}"""

    # Structured parsing constrains response shape but does not prove that
    # synthesized stats, hidden clues or locations match the original module.
    with console.status("[bold cyan]Parsing adventure with GPT-4o Structured Outputs...[/bold cyan]"):
        from openai import OpenAI
        client = OpenAI()
        completion = client.beta.chat.completions.parse(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Convert this D&D 5e adventure text:\n\n{raw_text}"},
            ],
            response_format=ParsedAdventure,
            temperature=0.2,
        )

    parsed: ParsedAdventure = completion.choices[0].message.parsed
    valid_ids = {entry.node_id for entry in parsed.nodes} | (existing_node_ids or set())
    nodes_dict: Dict[str, dict] = {}

    for entry in parsed.nodes:
        clean_exits = {}
        for ex in entry.node.exits:
            if ex.target_node_id in valid_ids:
                clean_exits[ex.direction] = ex.target_node_id
            else:
                console.print(
                    f"[yellow]Warning: Pruned broken exit '{ex.direction} -> {ex.target_node_id}' in {entry.node_id}[/yellow]"
                )

        node_data = entry.node.model_dump(exclude={"exits"})
        node_data["exits"] = clean_exits
        nodes_dict[entry.node_id] = node_data

    return parsed.overview.model_dump(), nodes_dict


# Combine chapter-level metadata without losing earlier campaign context.
# Preserve already-populated scalar fields (except default title), but merge
# list fields by insertion order with duplicates removed. Consequently later
# chapters cannot intentionally replace an earlier nonempty storyline string.
# Returns: a new overview dictionary; existing is not modified in place.
def merge_overviews(existing: dict, incoming: dict) -> dict:
    """Preserves rich overview fields from earlier chapters while appending new NPCs/goals."""
    merged = dict(existing)
    for key, val in incoming.items():
        if isinstance(val, list):
            combined = list(dict.fromkeys((existing.get(key) or []) + val))
            merged[key] = combined
        elif isinstance(val, str) and val.strip():
            if not existing.get(key) or existing.get(key) == "Untitled Adventure":
                merged[key] = val
    return merged


# Command-line import orchestration and failure reporting.
# --append reads any existing destination first and preserves old nodes, while
# newly generated nodes with the same ID overwrite old definitions during merge.
# --output only controls the converter's destination; main.py still loads the
# fixed data/adventure.json unless code is changed or files are copied there.
# Parsing is one API request per invocation, so large chapters may exceed model
# context/output limits; use page ranges and separate batches where practical.
def main():
    parser = argparse.ArgumentParser(
        description="Convert a D&D 5e Markdown or PDF adventure into data/adventure.json"
    )
    parser.add_argument("input_file", type=Path, help="Path to .md, .txt, or .pdf adventure file")
    parser.add_argument("--start-page", type=int, default=None, help="First PDF page to parse (1-based)")
    parser.add_argument("--end-page", type=int, default=None, help="Last PDF page to parse (1-based, inclusive)")
    parser.add_argument(
        "--prefix",
        type=str,
        default="",
        help="Optional node_id prefix for this batch (e.g., 'ch1', 'ch2') to prevent ID collisions",
    )
    parser.add_argument(
        "--append",
        action="store_true",
        help="Merge parsed overview and nodes into the existing output JSON instead of overwriting it",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ADVENTURE_FILE,
        help="Output JSON path (defaults to data/adventure.json)",
    )
    args = parser.parse_args()

    try:
        existing_overview = AdventureOverview().model_dump()
        existing_nodes: Dict[str, dict] = {}
        existing_items: Dict[str, dict] = {}

        # Reuse existing nodes and lore only in explicit append mode. Flat
        # legacy node dictionaries are accepted and upgraded on next write.
        if args.append and args.output.exists():
            with open(args.output, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if "nodes" in loaded:
                    existing_overview = loaded.get("overview", existing_overview)
                    existing_nodes = loaded.get("nodes", {})
                    existing_items = loaded.get("items", {})
                else:
                    existing_nodes = loaded
            console.print(f"[dim]Loaded {len(existing_nodes)} existing nodes from {args.output}[/dim]")

        raw_text = extract_text(args.input_file, start_page=args.start_page, end_page=args.end_page)
        new_overview, new_nodes = convert_to_adventure_module(
            raw_text,
            existing_node_ids=set(existing_nodes.keys()),
            prefix=args.prefix,
        )

        final_overview = merge_overviews(existing_overview, new_overview) if args.append else new_overview
        final_nodes = {**existing_nodes, **new_nodes}

        # Validate the entire output (including append mode) and keep all
        # newly discovered custom loot in the adventure's own registry.
        module = AdventureModule.model_validate({
            "overview": final_overview, "nodes": final_nodes,
            "items": existing_items,
        })
        audit = audit_adventure_items(module, register=True)
        if audit["missing"]:
            raise ValueError(f"Unresolved adventure items: {audit['missing']}")
        # Keep authored template references and original room fields intact;
        # only the custom item registry is updated from the typed model.
        final_module = {"overview": final_overview, "nodes": final_nodes,
                        "items": {key: value.model_dump()
                                  for key, value in module.items.items()}}
        if audit["registered"]:
            console.print(f"[cyan]Registered {len(audit['registered'])} adventure-local items[/cyan]")

        args.output.parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(final_module, f, indent=2)

        first_new = next(iter(new_nodes.keys()), "none")
        console.print(
            Panel.fit(
                f"[bold green]Success![/bold green] Title: [bold]{final_overview.get('title')}[/bold]\n"
                f"Added [cyan]{len(new_nodes)}[/cyan] rooms (Total in file: [cyan]{len(final_nodes)}[/cyan]) to [bold]{args.output}[/bold].\n"
                f"First node in this batch: [yellow]{first_new}[/yellow]",
                border_style="green",
            )
        )
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}")
        sys.exit(1)


# Guard command-line execution so importers can reuse the helper functions.
if __name__ == "__main__":
    main()
