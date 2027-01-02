"""Single-model orchestrator coordinating narrative, rules, and combat engines.

The Textual frontend owns widgets and input; this module owns prompts, model
calls, tool execution, response history, and persistence. No engine is allowed
an independent authoritative game-state copy or separate conversation.
"""
from __future__ import annotations
from engines.rules.pending import PendingAction
from engines.rules.resolution import D20Request
from engines.rules.adjudication import AdjudicationRequest
import json
import re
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
        # A player-reported roll answering a persisted check is a local, fully
        # deterministic mechanical continuation, followed by DM narration.
        resolved_roll = False
        match = re.fullmatch(
            r"\s*(?:check|roll)\s*=\s*([+-]?\d+)"
            r"(?:\s+(?:natural|nat)\s*=\s*(\d+))?\s*", user_text, re.I
        )
        if match and self.state.party.pending_for(D20Request) is not None:
            from engines.rules.action_engine import submit_resolution
            try:
                response = submit_resolution(self.state, {"total": int(match.group(1)),
                    "natural": int(match.group(2)) if match.group(2) is not None else None,
                    "resolution_id": self.state.party.pending_for(D20Request).id}, operation="submit_check")
                if "error" in response:
                    raise ValueError(response["error"])
                result = response["result"]
            except ValueError as exc:
                # Keep the pending request on invalid input, and avoid a model
                # call simply to explain a malformed player roll.
                return f"Invalid reported check: {exc}"
            label = "success" if result["success"] else "failure"
            reply = (f"{result['actor']}: {result['kind'].replace('_', ' ')} "
                     f"{result['total']} vs DC {result['dc']} — {label}. "
                     "The result is recorded; any resulting discovery or effect "
                     "still requires adjudication.")
            if response.get("continuation"):
                reply += " Mechanical continuation: " + str(response["continuation"])
            messages.append({"role": "assistant", "content": reply})
            self.state.save_history(messages)
            resolved_roll = True
        pending = self.state.party.pending_for(PendingAction)
        if pending is not None and pending.requirements[0]["selected_by"] == "player":
            from engines.rules.action_engine import submit_resolution
            requirement = pending.requirements[0]
            choice = next((c for c in requirement["choices"] if str(c).casefold() == user_text.strip().casefold()), None)
            if choice is None:
                return "Choose one of: " + ", ".join(requirement["choices"])
            result = submit_resolution(self.state, {requirement["field"]: choice}, action_id=pending.id)
            messages.append({"role": "assistant", "content": json.dumps(result)})
            self.state.save_history(messages)
            resolved_roll = True
        # Explicit party rests update resources and the game clock before
        # any narration. Player-specific Hit Die choices use take_rest instead.
        from agent.rest_commands import run_rest_command
        rest_reply = (run_rest_command(self.state, user_text)
                      if self.state.party.pending_for(AdjudicationRequest) is None
                      and self.state.party.pending_for(D20Request) is None
                      and self.state.party.pending_for(PendingAction) is None
                      and not resolved_roll else None)
        if rest_reply is not None:
            messages.append({'role': 'assistant', 'content': rest_reply})
            self.state.save_history(messages)
            return rest_reply
        # Explicit player light-dismissal commands are deterministic game-state
        # operations. Handle them locally to avoid a model merely narrating a
        # successful dismissal while the world object and HUD status survive.
        dismissal = re.fullmatch(
            r"\s*(?P<actor>[\w'-]+)\s+"
            r"(?:dismiss(?:es)?|dispel(?:s)?|extinguish(?:es)?|end(?:s)?)\s+"
            r"(?:the\s+|my\s+)?(?P<spell>light|dancing lights|produce flame|daylight|darkness)"
            r"(?:\s+spell)?[.!]?\s*", user_text, re.I)
        if dismissal and self.state.party.pending_for(AdjudicationRequest) is None and self.state.party.pending_for(PendingAction) is None and self.state.party.pending_for(D20Request) is None:
            from engines.rules.object_effects import end_light_source
            spell = dismissal.group('spell').casefold()
            label = {'light': 'Light', 'dancing lights': 'Dancing Lights',
                     'produce flame': 'Produce Flame', 'daylight': 'Daylight',
                     'darkness': 'Darkness'}[spell]
            result = end_light_source(self.state, caster=dismissal.group('actor'), name=label)
            if result['status'] == 'ended':
                reply = (f"{dismissal.group('actor')} ends {label} on "
                         f"{result['object_name']}. The active status and local "
                         "illumination have been updated.")
            else:
                reply = f"No active {label} spell belongs to {dismissal.group('actor')}."
            messages.append({'role': 'assistant', 'content': reply})
            self.state.save_history(messages)
            return reply
        routing_text = user_text + (" ability check" if resolved_roll else "")
        pending = self.state.party.pending_for(PendingAction)
        if pending is not None:
            routing_text += " ability " + pending.action
        for round_number in range(self.max_tool_rounds + 1):
            intent = self.router.route(routing_text, self.state)
            prompt = self.composer.compose(self.state, intent)
            if self.state.party.pending_for(PendingAction) is not None:
                prompt += "\nPending action: " + self.state.party.pending_for(PendingAction).model_dump_json() + "\nUse submit_resolution with action_id and only the explicitly supplied choice. Never invent player choices."
            tool_defs = self.registry.select(intent)
            # Pending DM rulings cannot be skipped in favor of unsupported
            # narration. Resolve (or explicitly return "uncertain") first.
            awaiting_dm = self.state.party.pending_for(AdjudicationRequest) is not None or self.state.party.pending_for(PendingAction) is not None
            if awaiting_dm:
                tool_defs = [item for item in tool_defs
                             if item["function"]["name"] == "submit_resolution"]
                if not tool_defs:
                    raise RuntimeError("DM adjudication tool unavailable in this turn")
            kwargs = {"model": self.model,
                      "messages": [{"role": "system", "content": prompt}] + messages,
                      "temperature": 0.7}
            if tool_defs:
                kwargs["tools"] = tool_defs
                if awaiting_dm:
                    kwargs["tool_choice"] = {"type": "function", "function":
                                             {"name": "submit_resolution"}}
            response = self._client().chat.completions.create(**kwargs)
            answer = response.choices[0].message
            messages.append(answer.model_dump(exclude_none=True) if hasattr(answer, "model_dump") else answer)
            self.state.save_history(messages)
            calls = getattr(answer, "tool_calls", None)
            if calls is None and isinstance(answer, dict):
                calls = answer.get("tool_calls")
            if not calls:
                if awaiting_dm:
                    raise RuntimeError("DM returned narration without resolving pending adjudication")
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
            required_reply = None
            for call in calls:
                call_id = call.id if hasattr(call, "id") else call["id"]
                fn = call.function if hasattr(call, "function") else call["function"]
                name = fn.name if hasattr(fn, "name") else fn["name"]
                raw = fn.arguments if hasattr(fn, "arguments") else fn["arguments"]
                try:
                    if required_reply is not None:
                        raise ValueError("Deferred: waiting for player action input")
                    args = json.loads(raw)
                    if not isinstance(args, dict):
                        raise ValueError("Tool arguments must be a JSON object")
                    if (self.state.party.pending_for(PendingAction) is not None or self.state.party.pending_for(AdjudicationRequest) is not None) and name != "submit_resolution":
                        raise ValueError("Resolve the pending action before executing another tool")
                    result = self.registry.execute(name, args, self.state, intent)
                except (ValueError, TypeError, KeyError) as exc:
                    args = {}
                    result = json.dumps({"error": str(exc)})
                try:
                    payload = json.loads(result)
                except (TypeError, ValueError):
                    payload = None
                if isinstance(payload, dict) and payload.get("status") == "requires_input":
                    requirement = payload["required_inputs"][0]
                    if requirement["selected_by"] == "player":
                        original = payload["inputs"]
                        choices = ", ".join(requirement["choices"])
                        required_reply = (f"Which {requirement['kind']} does {original.get('actor', 'the character')} "
                                          f"choose for {original.get('id', 'this action').replace('_', ' ')}? "
                                          f"Options: {choices}.")
                if on_tool:
                    on_tool(name, args, result)
                messages.append({"role": "tool", "tool_call_id": call_id, "content": result})
                self.state.save_history(messages)
            if required_reply is not None:
                messages.append({"role": "assistant", "content": required_reply})
                self.state.save_history(messages)
                return required_reply
        raise RuntimeError("Unreachable orchestration state")
