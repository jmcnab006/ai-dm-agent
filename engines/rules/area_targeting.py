"""DM-confirmed theater-of-the-mind areas, or deterministic known-position areas.

Grid coordinates are optional and never inferred. A positionless participant
makes automatic inclusion unsafe: the caller must use explicit confirmed names.
All distances are feet; planar circle/square shapes have no cover/LOS logic.
"""
from __future__ import annotations
from math import hypot, isfinite
from combat_events import find_unit


def resolve_area_membership(combat, areas, *, expected_count: int, allow_empty: bool = False):
    """Return ordered target names from explicitly confirmed area lists.

    Each list is a distinct area. Overlaps are deduplicated for effects that
    apply only once. The DM confirms geometry, range and sight separately.
    """
    if not isinstance(areas, list) or len(areas) != expected_count:
        raise ValueError(f"Exactly {expected_count} DM-confirmed areas required")
    result = []
    seen = set()
    for area in areas:
        if not isinstance(area, list) or len(area) > 30 or any(not isinstance(n, str) or not n.strip() for n in area):
            raise ValueError("Each area must contain 0-30 named combatants")
        local = set()
        for name in area:
            unit = find_unit(combat, name)
            key = unit.name.casefold()
            if key in local:
                raise ValueError("Duplicate combatant within one area")
            local.add(key)
            if key not in seen:
                seen.add(key)
                result.append(unit.name)
    if not result and not allow_empty:
        raise ValueError("Area plan must include at least one combatant")
    return result


def positioned_area_membership(combat, *, center: tuple[float, float], radius: float,
                               shape: str = "circle") -> list[str]:
    """Opt-in area membership only if every combatant has a known coordinate.

    Unknown positions produce a hard error, not a guessed exclusion. Squares
    are axis-aligned; unusual shapes require explicit DM-confirmed lists.
    """
    if shape not in {"circle", "square"} or type(radius) not in {int, float} or not isfinite(radius) or radius < 0:
        raise ValueError("Unsupported positioned area")
    if not isinstance(center, (tuple, list)) or len(center) != 2 or any(type(v) not in (int, float) or not isfinite(v) for v in center):
        raise ValueError("center must contain two numeric coordinates")
    names = []
    for unit in combat.order:
        position = unit.position
        if position is None:
            raise ValueError(f"Unknown position for {unit.name}; use DM-confirmed area lists")
        x, y = position
        dx, dy = abs(x - center[0]), abs(y - center[1])
        if (hypot(dx, dy) <= radius if shape == "circle" else max(dx, dy) <= radius):
            names.append(unit.name)
    return names
