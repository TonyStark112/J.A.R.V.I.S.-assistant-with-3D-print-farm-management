"""
Patch script: teaches Jarvis's orchestrator.py keyword-intent router to offer
the `check_print_farm_status` tool to the LLM when relevant.

IMPORTANT: run add_check_print_farm_status.py against tools.py FIRST — this
patch only adds the routing; the tool itself must already exist.

Why this is needed: orchestrator.py deliberately does keyword-based intent
routing *before* the LLM ever sees the tool list, to save the small local
model's limited "thinking" budget (see _TOOL_INTENT_PATTERNS in
orchestrator.py). A tool that exists in tools.py but has no entry in that
regex dict will NEVER be offered to the LLM, regardless of what the user
says — this bit multiple people during testing before the pattern was
understood.

Usage (run from inside your Jarvis checkout):
    python3 /path/to/add_print_farm_intent_routing.py

Safe by design: verifies the exact text it's replacing exists exactly once
before writing anything.
"""

ORCHESTRATOR_PY_PATH = "orchestrator.py"


def main():
    with open(ORCHESTRATOR_PY_PATH, "r") as f:
        content = f.read()

    old_anchor = '''    "hologram_render": _re.compile(
        r'\\b(hologram|3d|three.?d|render|point cloud|depth map|spatial)\\b',
        _re.IGNORECASE,
    ),
}'''

    new_block = '''    "hologram_render": _re.compile(
        r'\\b(hologram|3d|three.?d|render|point cloud|depth map|spatial)\\b',
        _re.IGNORECASE,
    ),
    "check_print_farm_status": _re.compile(
        r'\\b(print farm|printfarm|print.?manager|prints?\\s*(online|running|status)|farm\\s*(online|status))\\b',
        _re.IGNORECASE,
    ),
}'''

    assert content.count(old_anchor) == 1, (
        "Anchor not found or not unique in orchestrator.py - aborting, no changes made. "
        "Your orchestrator.py may have diverged from the expected version, or the patch "
        "was already applied."
    )
    content = content.replace(old_anchor, new_block)

    with open(ORCHESTRATOR_PY_PATH, "w") as f:
        f.write(content)

    print("Patch applied successfully to", ORCHESTRATOR_PY_PATH)
    print("Restart the server (main.py --serve) for this to take effect.")


if __name__ == "__main__":
    main()
