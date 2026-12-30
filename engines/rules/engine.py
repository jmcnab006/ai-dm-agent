"""Generic checks, effects, items, and character mechanics.

These engines expose explicit execution boundaries for the orchestrator;
models do not call handlers directly and only the shared state is mutated.
"""
from .tool_handlers import execute_tool
