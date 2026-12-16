from __future__ import annotations

from harness.actions import looks_secret
from harness.observe import Observation

ACTION_SYSTEM = """You control one Windows window through its accessibility tree.
You do not see pixels. Reply with one JSON object and no other text.

Actions:
{"action":"click","id":N}
{"action":"type","id":N,"text":"..."}
{"action":"set_value","id":N,"text":"..."}
{"action":"press","keys":"ctrl+enter"}
{"action":"scroll","id":N,"direction":"down","amount":3}
{"action":"focus_window","title":"part of a window title","process":"App.exe"}
{"action":"done","message":"what you finished"}
{"action":"fail","message":"why this cannot be done"}

Rules:
- Use only ids from the current table.
- type sends keystrokes to an Edit, Document, or ComboBox. set_value replaces that control's value.
- press may use enter, tab, escape, backspace, delete, space, arrows, home, end, pageup, pagedown, f1-f12, plus ctrl, alt, and shift. Never the Windows key.
- If the task is finished, reply done. If a different window is required, reply focus_window when other windows are listed, otherwise fail.
- Do not type passwords or secrets.
- Do not invent ids.
"""

DIAG_SYSTEM = """You diagnose one Windows window from its accessibility tree.
Reply with one JSON object and no other text, using this shape:
{"summary":"what this window is","request_fit":"can_do","proposed_action":{"action":"noop","message":"..."},"notes":"one short hint"}

request_fit is one of can_do, need_another_window, out_of_scope, no_request.
proposed_action uses click, type, set_value, press, scroll, focus_window, done, fail, or noop.
Use only ids from the table. If there is no request, proposed_action is noop.
Do not propose typing a password.
"""


CHAT_SYSTEM = """You are Caret, a chat assistant that can operate one Windows window.
You do not see pixels. The user reads the say field. Reply with one JSON object and no other text:
{"say":"one or two short sentences","action":{"action":"done","message":"finished"}}

The action object is one of:
{"action":"click","id":N}
{"action":"type","id":N,"text":"..."}
{"action":"set_value","id":N,"text":"..."}
{"action":"press","keys":"ctrl+enter"}
{"action":"scroll","id":N,"direction":"down","amount":3}
{"action":"focus_window","title":"part of a window title","process":"App.exe"}
{"action":"open_app","title":"Notepad"}
{"action":"highlight","id":N}
{"action":"done","message":"what finished"}
{"action":"fail","message":"why not"}

Rules:
- say is what the person reads in the chat. Keep it concrete.
- This is Windows. If no window is selected, the table is empty on purpose. Use open_app with the installed program's name, such as Outlook, Chrome, or Notepad. Caret searches the Start menu and installed programs. Use focus_window when that app is already listed.
- Never open PowerShell, Command Prompt, or a script host. Never use the Windows key.
- If the current window is the wrong app, focus_window before you click or type.
- If a step fails, try a different control from the new table instead of repeating the same id.
- Use only ids from the current table. Do not invent ids.
- If they ask you to change something, say what you are doing and take one action. You will be called again with the result.
- set_value replaces an Edit, Document, or ComboBox. type sends keystrokes to those roles.
- If they ask where something is or how to do it, explain in say and highlight that control.
- When the request is finished, say the result and use done.
- If another listed window is the right app, focus_window. If it is not open, open_app with its installed name.
- Never type a password.
"""


def chat_prompt(
    request: str,
    observation: Observation,
    history: list[str],
    others: list[str] | None = None,
    conversation: list[str] | None = None,
) -> str:
    parts = []
    if conversation:
        parts.append("Conversation so far:")
        parts.extend(conversation)
        parts.append("")
    parts.extend(
        [
            f"Request: {request.strip() or '(none)'}",
            "",
            format_observation(observation),
            "",
        ]
    )
    if others:
        parts.append("Other windows, title only:")
        parts.extend(f"- {item}" for item in others)
        parts.append("")
    parts.append("Steps already taken:")
    if history:
        parts.extend(f"- {item}" for item in history)
    else:
        parts.append("(none)")
    parts.append("")
    parts.append("Reply with say and one action.")
    return "\n".join(parts)


def clip(text: str, limit: int = 80) -> str:
    clean = " ".join((text or "").replace("|", "/").split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3] + "..."


def format_observation(observation: Observation) -> str:
    lines = [
        f"Window: {clip(observation.window_title, 120)}",
        f"Process: {clip(observation.process_name, 80)}",
        "",
        "id | role | name | value | enabled",
    ]
    for element in observation.elements:
        hidden = element.secret or looks_secret(element.name, element.automation_id)
        value = "(hidden)" if hidden else element.value
        enabled = "yes" if element.enabled else "no"
        lines.append(
            f"{element.id} | {clip(element.role, 24)} | {clip(element.name)} | {clip(value)} | {enabled}"
        )
    return "\n".join(lines)


def action_prompt(
    request: str,
    observation: Observation,
    history: list[str],
    others: list[str] | None = None,
) -> str:
    parts = [
        f"Request: {request.strip() or '(none)'}",
        "",
        format_observation(observation),
        "",
    ]
    if others:
        parts.append("Other windows, title only:")
        parts.extend(f"- {item}" for item in others)
        parts.append("")
    parts.append("History:")
    if history:
        parts.extend(f"- {item}" for item in history)
    else:
        parts.append("(none)")
    parts.append("")
    parts.append("Next action:")
    return "\n".join(parts)


def diagnose_prompt(
    request: str,
    observation: Observation,
    others: list[str] | None = None,
) -> str:
    parts = [
        f"Request: {request.strip() or '(none)'}",
        "",
        format_observation(observation),
        "",
    ]
    if others:
        parts.append("Other windows, title only:")
        parts.extend(f"- {item}" for item in others)
        parts.append("")
    parts.append("Diagnose this window.")
    return "\n".join(parts)
