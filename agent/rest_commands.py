"""Conservative local recognition of explicit party rest declarations.

Questions, proposals, and interrupted rests must go through DM adjudication.
"""
from __future__ import annotations
import re

REST_DECLARATION = re.compile(
    r"\s*(?:/rest\s+|"
    r"(?:(?:the\s+)?party|we)\s+(?:takes?|completes?)\s+(?:a\s+)?|"
    r"take\s+(?:a\s+)?)"
    r"(?P<kind>short|long)(?:\s+rest)?[.!]?\s*", re.I
)


def run_rest_command(state, text: str) -> str | None:
    match = REST_DECLARATION.fullmatch(text)
    if not match:
        return None
    from engines.rules.action_engine import resolve_action
    try:
        result = resolve_action(state, 'take_rest', {'kind': match.group('kind').lower()})
    except ValueError as exc:
        return f"Rest not completed: {exc}"
    hours = result['elapsed']['advanced_seconds'] // 3600
    description = ", ".join(f"{c['character']}: {c['before']} → {c['after']} HP"
                            for c in result['characters'])
    return (f"The party completes a {match.group('kind').lower()} rest "
            f"({hours} hour{'s' if hours != 1 else ''}). {description}. "
            "Tracked resources and timed effects have been updated.")
