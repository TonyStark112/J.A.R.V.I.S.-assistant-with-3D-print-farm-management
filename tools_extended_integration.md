# Wiring in `tools_extended.py`

`tools_extended.py` (repo root) contains additional tools written against Jarvis's
tool-calling pattern: TP-Link Tapo smart plug control (`turn_on_printer`,
`turn_off_printer`, `printer_power_status`), web search, notes, music playback, email,
Google Calendar, and browser/YouTube/Maps actions.

**Status: written, not yet integrated.** Only `check_print_farm_status` (via the
`patches/` scripts) has actually been wired into a live `tools.py`/`orchestrator.py` and
tested end-to-end. This file documents the two things needed to bring any function from
`tools_extended.py` online, following the exact same pattern used for the print-farm tool.

## 1. Register it in `tools.py`

Add the import and merge it into the existing structures:
```python
from tools_extended import ALL_SCHEMAS, TOOL_FUNCTIONS

TOOL_SCHEMAS = TOOL_SCHEMAS + ALL_SCHEMAS
TOOL_REGISTRY = {**TOOL_REGISTRY, **TOOL_FUNCTIONS}
```

## 2. Add intent routing in `orchestrator.py` — do not skip this

This is the step that's easy to miss and caused a real debugging detour during initial
testing: `orchestrator.py` filters which tools the LLM even sees, via
`_TOOL_INTENT_PATTERNS`, *before* the LLM runs. A tool registered in `tools.py` but
missing from that dict will silently never be called, no matter what the user says.

For each new tool you want live, add a matching regex, e.g.:
```python
"turn_on_printer": _re.compile(
    r'\b(turn on|power on).*(printer)\b',
    _re.IGNORECASE,
),
"turn_off_printer": _re.compile(
    r'\b(turn off|power off|shut off).*(printer)\b',
    _re.IGNORECASE,
),
"printer_power_status": _re.compile(
    r'\b(is|check).*(printer).*(on|off|power)\b',
    _re.IGNORECASE,
),
```

## 3. Set required environment variables

Each tool in `tools_extended.py` documents its own required env vars at the top of its
section (e.g. `TAPO_EMAIL`, `TAPO_PASSWORD`, `JARVIS_PRINTER_PLUG_IP` for the smart plug).

## 4. Test standalone before wiring into voice

```bash
python3 -c "from tools_extended import turn_on_printer; print(turn_on_printer())"
```
This isolates whether a problem is in the tool itself vs. the intent-routing/dispatch
wiring — the same debugging shortcut that resolved the print-farm tool issue.

## Known blocker: the Tapo smart plug

The plug is currently paired to a phone hotspot, separate from whatever network the
Jetson is on. `python-kasa` (used by the plug tools) can only discover/control devices on
the same local network it's running on. Until the plug, the Jetson, and ideally the Pi
are all on one stable network (a real router, not a phone/laptop hotspot), these tools
can be wired in but won't reach the plug.
