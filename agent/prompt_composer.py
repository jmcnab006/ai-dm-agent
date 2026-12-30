"""Assemble a context-specific DM system message from engine-owned files."""
from pathlib import Path
from agent.context_builder import ContextBuilder

ROOT = Path(__file__).resolve().parents[1]
PROMPTS = {
    "core": "agent/prompts/core.md",
    "narrative": "engines/narrative/prompts/base.md",
    "rules": "engines/rules/prompts/base.md",
    "combat": "engines/combat/prompts/base.md",
    "initiative": "engines/combat/prompts/initiative.md",
    "player_turn": "engines/combat/prompts/player_turn.md",
    "monster_turn": "engines/combat/prompts/monster_turn.md",
    "dialogue": "engines/narrative/prompts/dialogue.md",
}


class PromptComposer:
    def __init__(self, root: Path = ROOT, context_builder=None):
        self.root = root
        self.context_builder = context_builder or ContextBuilder()

    def fragments(self, intent):
        names = ["core"] + [e for e in ("narrative", "rules", "combat") if e in intent.engines]
        if intent.phase in PROMPTS and intent.phase not in names:
            names.append(intent.phase)
        return names

    def compose(self, state, intent) -> str:
        parts = [(self.root / PROMPTS[name]).read_text(encoding="utf-8").strip()
                 for name in self.fragments(intent)]
        parts.append(self.context_builder.build(state, intent))
        return "\n\n".join(parts)
