"""Kasa AI agent: you say what you want done ("fill in this form with my name", "find the cheapest MTN bundle",
"summarise this WhatsApp group from today", "open Word and start a new document", "what can I do here?") and the
AI works through the screen with the same tools you have: it looks, presses, types and presses keys, and tells you
what it did.

Safety, decided here and never by the model:
* Anything that sends, pays, buys, submits, deletes or signs out is asked first ("Kasa AI wants to press Send.
  Allow?"). No answer is a no.
* Password boxes are never read, never typed into, and are shown to the model only as "password box".
* In WhatsApp the agent reads only: it may not type in the message box or press Send.
* A run stops after MAX_STEPS steps, or the moment you press a key yourself.

This module is pure logic (tested everywhere); the runtime supplies the screen and does the pressing."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

MAX_STEPS = 15
MAX_ELEMENTS = 160

SYSTEM = (
    "You are Kasa AI, the assistant inside Kasa Screen Reader, helping a blind or low-vision person do a task on "
    "their Windows computer. You work through tools: look at the screen, press items, type into boxes and press "
    "keys, then call finish with a short spoken answer. Rules: keep going until the task is done or you are stuck; "
    "use look again after every action that changes the screen; refer to items only by the id that look gave; "
    "never guess passwords, PINs or card numbers and never ask for them; if the task needs something only the "
    "person knows (their name, an amount, which option), call finish and ask them; for 'explain' or 'what can I "
    "do here' questions, look and answer without pressing anything; for summaries, read with look or read_chat "
    "and answer in a few plain sentences. Speak simply, in short sentences, as to a friend. Never use markdown. "
    "The person may follow up on an earlier task ('now do the same for my sister', 'tell me more about point "
    "two'): use what happened before. To fill in their own name, phone, email or address, use my_details; if "
    "they ask you to remember a detail, use remember_detail. For a long page or document, read_page gives all "
    "its text; summarise in a few short points they can ask about."
)

# Details Kasa may keep for you (in Windows Credential Manager, never in a file or the log). Never secrets.
DETAIL_FIELDS = ("name", "first name", "last name", "phone", "email", "address", "city", "region", "country",
                 "date of birth", "ghana card name", "school", "workplace", "job title", "momo name",
                 "next of kin", "next of kin phone")
_SECRET_FIELD = re.compile(r"pass|pin\b|card number|cvv|cvc|otp|code|secret|token|account number|security",
                           re.IGNORECASE)


def clean_field(field: str) -> str:
    return " ".join((field or "").lower().replace("_", " ").split())[:40]


def detail_allowed(field: str) -> bool:
    """Ordinary details only: passwords, PINs, card numbers and one-time codes are never kept."""
    f = clean_field(field)
    return bool(f) and not _SECRET_FIELD.search(f)

TOOLS: List[Dict[str, Any]] = [
    {"name": "look", "description": "What is on the screen now: the window, what has focus, and a numbered list "
     "of items (buttons, links, boxes, text). Call it first and after every action.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "picture", "description": "A picture of the window, when the list from look is not enough (images, "
     "charts, layout). Never available while a password box has focus.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "press", "description": "Press, select or toggle the item with this id from look.",
     "input_schema": {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]}},
    {"name": "type_text", "description": "Put text into the box with this id from look (replaces what is there).",
     "input_schema": {"type": "object", "properties": {"id": {"type": "integer"}, "text": {"type": "string"}},
                      "required": ["id", "text"]}},
    {"name": "key", "description": "Press one key: tab, shift+tab, enter, escape, space, up, down, left, right, "
     "home, end, pageup, pagedown, backspace, f6.",
     "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "open", "description": "Open an app, folder, file or website by name, as the person would say it "
     "(\"Word\", \"Downloads\", \"youtube.com\").",
     "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "read_chat", "description": "The WhatsApp messages on screen in the open chat, oldest first "
     "(reading only).", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "read_page", "description": "All the text of the web page or document in front of the person, "
     "for summaries and questions about it (long pages are cut at about 40,000 letters).",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "my_details", "description": "The person's saved details (name, phone, email, address...), for "
     "filling in forms. Never passwords or PINs.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "remember_detail", "description": "Save one of the person's details for later forms, when they ask "
     "you to (\"remember my phone is ...\"). Never passwords, PINs, card numbers or codes.",
     "input_schema": {"type": "object", "properties": {"field": {"type": "string"}, "value": {"type": "string"}},
                      "required": ["field", "value"]}},
    {"name": "forget_details", "description": "Delete all the person's saved details, when they ask.",
     "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "finish", "description": "End the task with what to tell the person (done, the answer, or the "
     "question you need them to answer).",
     "input_schema": {"type": "object", "properties": {"say": {"type": "string"}}, "required": ["say"]}},
]

KEYS = {"tab": (0x09,), "shift+tab": (0x10, 0x09), "enter": (0x0D,), "escape": (0x1B,), "space": (0x20,),
        "up": (0x26,), "down": (0x28,), "left": (0x25,), "right": (0x27,), "home": (0x24,), "end": (0x23,),
        "pageup": (0x21,), "pagedown": (0x22,), "backspace": (0x08,), "f6": (0x75,)}

# Words on an item that mean it does something you cannot take back, or that costs money.
_RISKY = re.compile(
    r"\b(send|submit|pay|payment|buy|purchase|order|checkout|check out|confirm|complete|place|transfer|"
    r"withdraw|deposit|donate|subscribe|delete|remove|erase|discard|clear all|sign out|log ?out|publish|post|"
    r"share|forward|accept|agree|approve|install|uninstall|format|reset|block|report|leave|exit group|"
    r"call|video call|top ?up|recharge|cash ?out|send money|proceed)\b", re.IGNORECASE)


def is_risky(name: str) -> bool:
    return bool(_RISKY.search(name or ""))


@dataclass
class Element:
    id: int
    role: str
    name: str = ""
    value: str = ""
    protected: bool = False
    handle: Any = None
    states: List[str] = field(default_factory=list)

    def line(self) -> str:
        if self.protected:
            return f"[{self.id}] password box"
        text = f"[{self.id}] {self.role}"
        if self.name:
            text += f" \"{self.name[:160]}\""
        if self.value:
            text += f" value \"{self.value[:120]}\""
        if self.states:
            text += " (" + ", ".join(self.states) + ")"
        return text


@dataclass
class Screen:
    app: str
    window: str
    focus: str
    elements: List[Element]
    whatsapp: bool = False

    def describe(self) -> str:
        lines = [f"App: {self.app}", f"Window: {self.window}", f"Focus: {self.focus}",
                 "Items:" if self.elements else "Items: none found"]
        lines += [e.line() for e in self.elements[:MAX_ELEMENTS]]
        if len(self.elements) > MAX_ELEMENTS:
            lines.append(f"(and {len(self.elements) - MAX_ELEMENTS} more not listed)")
        if self.whatsapp:
            lines.append("Note: this is WhatsApp. You may read, but never type a message or press Send.")
        return "\n".join(lines)


class Refused(Exception):
    """An action the agent may not do; the text goes back to the model."""


class Agent:
    """Runs one task. ``model(system, messages, tools)`` returns the assistant's content blocks (Anthropic
    format). ``host`` does the real work: look() -> Screen, picture() -> png bytes or None, press(Element),
    type_text(Element, text), key(vks), open(name) -> str, read_chat() -> str, confirm(question) -> bool,
    cancelled() -> bool, progress(text)."""

    def __init__(self, model: Callable[[str, list, list], list], host: Any, max_steps: int = MAX_STEPS) -> None:
        self.model, self.host, self.max_steps = model, host, max_steps
        self.screen: Optional[Screen] = None
        self.actions: List[str] = []
        self.messages: List[Dict[str, Any]] = []  # kept for follow-ups ("now do the same for...")

    MAX_HISTORY_CHARS = 60000

    def _trim(self) -> None:
        """Keep follow-ups affordable: old screen lists and page texts are shortened, the conversation kept."""
        total = len(json.dumps(self.messages))
        if total <= self.MAX_HISTORY_CHARS:
            return
        for msg in self.messages[:-4]:
            content = msg.get("content")
            if isinstance(content, list):
                for block in content:
                    if block.get("type") == "tool_result" and isinstance(block.get("content"), str) \
                            and len(block["content"]) > 400:
                        block["content"] = block["content"][:400] + " (older reading shortened)"
                    elif block.get("type") == "tool_result" and isinstance(block.get("content"), list):
                        block["content"] = "(an older picture)"

    def run(self, task: str) -> str:
        last = self.messages[-1] if self.messages else None
        if last is not None and last.get("role") == "assistant" and isinstance(last.get("content"), list):
            open_calls = [b for b in last["content"] if b.get("type") == "tool_use"]
            if open_calls:  # the last run was stopped in the middle: close its calls
                self.messages.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": b.get("id", ""), "content": "stopped by the person"}
                    for b in open_calls]})
        if self.messages and self.messages[-1].get("role") == "user":
            # A follow-up after the previous run ended on a tool result: say so, then the new request.
            self.messages.append({"role": "assistant", "content": [{"type": "text", "text": "(That task ended.)"}]})
        self.messages.append({"role": "user", "content": f"The person asks: {task}"})
        self.actions = []
        self._trim()
        messages = self.messages
        for _ in range(self.max_steps):
            if self.host.cancelled():
                return "Stopped. " + self._done_so_far()
            blocks = self.model(SYSTEM, messages, TOOLS)
            messages.append({"role": "assistant", "content": blocks})
            calls = [b for b in blocks if b.get("type") == "tool_use"]
            if not calls:
                text = " ".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
                return text or "Done."
            results = []
            for call in calls:
                if call.get("name") == "finish":
                    say = str((call.get("input") or {}).get("say") or "Done.").strip()
                    # Answer every tool call so the conversation stays valid for a follow-up.
                    results = [r for r in results] + [{"type": "tool_result", "tool_use_id": c.get("id", ""),
                                                       "content": "finished"} for c in calls[len(results):]]
                    messages.append({"role": "user", "content": results})
                    messages.append({"role": "assistant", "content": [{"type": "text", "text": say}]})
                    return say
                if self.host.cancelled():
                    return "Stopped. " + self._done_so_far()
                results.append(self._tool_result(call))
            messages.append({"role": "user", "content": results})
        return "I stopped after " + str(self.max_steps) + " steps. " + self._done_so_far()

    def _done_so_far(self) -> str:
        if not self.actions:
            return "Nothing was changed."
        return "What I did: " + "; ".join(self.actions[-5:]) + "."

    def _tool_result(self, call: dict) -> dict:
        name, args = call.get("name", ""), call.get("input") or {}
        out: Dict[str, Any] = {"type": "tool_result", "tool_use_id": call.get("id", "")}
        try:
            content = self._do(name, args)
        except Refused as exc:
            out.update(content=str(exc), is_error=True)
            return out
        except Exception as exc:  # the model hears what went wrong and can try another way
            out.update(content=f"That did not work: {exc}", is_error=True)
            return out
        out["content"] = content
        return out

    def _element(self, args: dict) -> Element:
        if self.screen is None:
            raise Refused("Call look first.")
        try:
            wanted = int(args.get("id"))
        except (TypeError, ValueError):
            raise Refused("Give the id of an item from look.")
        for e in self.screen.elements:
            if e.id == wanted:
                return e
        raise Refused(f"There is no item {wanted}. Call look again.")

    def _do(self, name: str, args: dict):
        host = self.host
        if name == "look":
            self.screen = host.look()
            return self.screen.describe()
        if name == "picture":
            png = host.picture()
            if not png:
                return "No picture is available here."
            import base64
            return [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                 "data": base64.b64encode(png).decode("ascii")}}]
        if name == "read_chat":
            return host.read_chat() or "No messages are on screen."
        if name == "read_page":
            text = host.read_page() or ""
            return text[:40000] or "There is no page text here."
        if name == "my_details":
            details = host.details() or {}
            if not details:
                return "No details are saved yet. Ask the person, and offer to remember them."
            return "\n".join(f"{k}: {v}" for k, v in details.items())
        if name == "remember_detail":
            field_name = clean_field(str(args.get("field", "")))
            value = " ".join(str(args.get("value", "")).split())[:200]
            if not detail_allowed(field_name) or not value:
                raise Refused("That detail cannot be kept. Passwords, PINs, card numbers and codes are never saved.")
            if not host.confirm(f"Save your {field_name} as {value}?"):
                raise Refused("The person said no; it was not saved.")
            host.remember(field_name, value)
            return f"Saved {field_name}."
        if name == "forget_details":
            if not host.confirm("Delete all the details Kasa AI keeps for you?"):
                raise Refused("The person said no; nothing was deleted.")
            host.forget()
            return "All saved details are deleted."
        if name == "open":
            target = " ".join(str(args.get("name", "")).split())[:120]
            if not target:
                raise Refused("Say what to open.")
            result = host.open(target)
            self.actions.append(f"opened {target}")
            return result or f"Opened {target}."
        if name == "press":
            e = self._element(args)
            if e.protected:
                raise Refused("That is a password box; the person must fill it in themselves.")
            if self.screen.whatsapp and re.search(r"\bsend\b", e.name or "", re.IGNORECASE):
                raise Refused("In WhatsApp you may only read. The person sends messages themselves.")
            if is_risky(e.name) and not host.confirm(f"Kasa AI wants to press {e.name}. Allow it?"):
                raise Refused(f"The person said no to pressing {e.name}. Do not try it another way; finish and "
                              "tell them what is left.")
            host.press(e)
            self.actions.append(f"pressed {e.name or e.role}")
            return f"Pressed {e.name or e.role}. Call look to see what changed."
        if name == "type_text":
            e = self._element(args)
            text = str(args.get("text", ""))
            if e.protected:
                raise Refused("That is a password box; the person must type it themselves.")
            if self.screen.whatsapp:
                raise Refused("In WhatsApp you may only read. The person writes their own messages.")
            if len(text) > 2000:
                raise Refused("That text is too long.")
            host.type_text(e, text)
            self.actions.append(f"typed into {e.name or e.role}")
            return f"Typed into {e.name or e.role}."
        if name == "key":
            key = " ".join(str(args.get("name", "")).lower().split()).replace(" ", "")
            if key not in KEYS:
                raise Refused("That key is not allowed. Use one of: " + ", ".join(KEYS))
            if key == "enter":
                focus = self.screen.focus if self.screen is not None else ""
                if self.screen is not None and self.screen.whatsapp:
                    raise Refused("In WhatsApp Enter can send a message; you may only read.")
                if is_risky(focus) and not host.confirm(f"Kasa AI wants to press Enter on {focus}. Allow it?"):
                    raise Refused("The person said no. Finish and tell them what is left.")
            host.key(KEYS[key])
            self.actions.append(f"pressed {key}")
            return f"Pressed {key}. Call look to see what changed."
        raise Refused(f"There is no tool called {name}.")


def claude_model_call(api_key: str, model: str, http: Callable) -> Callable[[str, list, list], list]:
    """The model as a function for Agent, through the Anthropic Messages API with tools."""
    def call(system: str, messages: list, tools: list) -> list:
        body = json.dumps({"model": model, "max_tokens": 1500, "system": system, "tools": tools,
                           "messages": messages}).encode("utf-8")
        data = http("https://api.anthropic.com/v1/messages", body,
                    {"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                    60.0)
        return list(data.get("content") or [])
    return call
