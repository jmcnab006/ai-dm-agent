"""Single-model orchestrator coordinating narrative, rules, and combat engines.

The Textual frontend owns widgets and input; this module owns prompts, model
calls, tool execution, response history, and persistence. No engine is allowed
an independent authoritative game-state copy or separate conversation.
"""
from __future__ import annotations
import json
from typing import Callable
from agent.intent_router import IntentRouter
from agent.prompt_composer import PromptComposer
from agent.tool_registry import ToolRegistry
from combat_shorthand import expand_inline_combat
from inline_equipment import apply_inline_equipment


class AgentOrchestrator:
    def __init__(self, state, *, client=None, router=None, composer=None,
                 registry=None, model="gpt-4o", max_tool_rounds=12):
        self.state = state
        self.client = client
        self.router = router or IntentRouter()
        self.composer = composer or PromptComposer()
        self.registry = registry or ToolRegistry()
        self.model = model
        self.max_tool_rounds = max_tool_rounds

    def prepare_player_action(self, text: str) -> str:
        """Parse inline rolls and update deterministic draw/stow state once."""
        expanded = expand_inline_combat(text, self.state)
        equipment_note = apply_inline_equipment(text, self.state)
        if equipment_note:
            expanded = expand_inline_combat(text, self.state)
            expanded += "\n" + equipment_note
        return expanded

    def _client(self):
        if self.client is None:
            import os
            from dotenv import load_dotenv
            from openai import OpenAI
            load_dotenv()
            self.client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        return self.client

    def run_turn(self, messages: list, *, on_tool: Callable | None = None) -> str:
        """Execute tool-call rounds, refreshing context after every state change.

        Saved history excludes the synthesized system prompt. Full assistant
        tool calls and results are preserved for the next model request. Tool
        messages stay paired with their assistant call IDs; malformed tool args
        produce a tool error rather than crashing the session.
        """
        if not messages or messages[-1].get("role") != "user":
            raise ValueError("run_turn requires a most-recent user message")
        user_text = str(messages[-1].get("content") or "")
        for round_number in range(self.max_tool_rounds + 1):
            intent = self.router.route(user_text, self.state)
            prompt = self.composer.compose(self.state, intent)
            tool_defs = self.registry.select(intent)
            kwargs = {"model": self.model,
                      "messages": [{"role": "system", "content": prompt}] + messages,
                      "temperature": 0.7}
            if tool_defs:
                kwargs["tools"] = tool_defs
            response = self._client().chat.completions.create(**kwargs)
            answer = response.choices[0].message
            messages.append(answer.model_dump(exclude_none=True) if hasattr(answer, "model_dump") else answer)
            self.state.save_history(messages)
            calls = getattr(answer, "tool_calls", None)
            if calls is None and isinstance(answer, dict):
                calls = answer.get("tool_calls")
            if not calls:
                return (getattr(answer, "content", None) if not isinstance(answer, dict)
                        else answer.get("content")) or ""
            if round_number == self.max_tool_rounds:
                # Never leave an unanswered assistant tool call in history.
                for call in calls:
                    call_id = call.id if hasattr(call, "id") else call["id"]
                    messages.append({"role": "tool", "tool_call_id": call_id,
                                     "content": json.dumps({"error": "Tool-call budget exceeded"})})
                self.state.save_history(messages)
                raise RuntimeError("DM exceeded the tool-call round budget")
            for call in calls:
                call_id = call.id if hasattr(call, "id") else call["id"]
                fn = call.function if hasattr(call, "function") else call["function"]
                name = fn.name if hasattr(fn, "name") else fn["name"]
                raw = fn.arguments if hasattr(fn, "arguments") else fn["arguments"]
                try:
                    args = json.loads(raw)
                    if not isinstance(args, dict):
                        raise ValueError("Tool arguments must be a JSON object")
                    result = self.registry.execute(name, args, self.state, intent)
                except (ValueError, TypeError, KeyError) as exc:
                    args = {}
                    result = json.dumps({"error": str(exc)})
                if on_tool:
                    on_tool(name, args, result)
                messages.append({"role": "tool", "tool_call_id": call_id, "content": result})
                self.state.save_history(messages)
        raise RuntimeError("Unreachable orchestration state")
