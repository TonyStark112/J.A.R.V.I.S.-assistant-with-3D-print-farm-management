"""
Patch script: adds a `check_print_farm_status` tool to Jarvis's tools.py.

Usage (run from inside your Jarvis checkout, with its venv active):
    python3 /path/to/add_check_print_farm_status.py

Safe by design: verifies the exact text it's replacing exists exactly once
before writing anything. If your tools.py has diverged from the version this
was written against, it will raise an AssertionError and leave the file
untouched rather than guessing where to insert code.

Requires: pip install requests
"""

TOOLS_PY_PATH = "tools.py"


def main():
    with open(TOOLS_PY_PATH, "r") as f:
        content = f.read()

    # --- Insert the new function after toggle_sarcasm ---
    old_function_anchor = '''def toggle_sarcasm(enabled: bool) -> str:
    """Turn sarcasm mode on or off. Returns confirmation."""
    settings.SARCASM_ENABLED = bool(enabled)
    return "Sarcasm protocols engaged, sir. I shall endeavour to be even more delightful." if enabled else "Sarcasm protocols disengaged, sir. Returning to standard pleasantries."'''

    new_function = old_function_anchor + '''


def check_print_farm_status() -> str:
    """Check whether Print Farm Manager is reachable and report basic status."""
    import os
    import requests

    base_url = os.environ.get("PRINT_FARM_URL", "http://192.168.137.49:3000")
    try:
        resp = requests.get(f"{base_url}/api/health", timeout=5)
        resp.raise_for_status()
        return "The print farm manager is online and responding normally, sir."
    except requests.exceptions.ConnectionError:
        return "I'm unable to reach the print farm manager, sir. It may be offline or unreachable on the network."
    except requests.exceptions.Timeout:
        return "The print farm manager did not respond in time, sir."
    except Exception as e:
        return f"I encountered an error checking the print farm, sir: {e}"'''

    assert content.count(old_function_anchor) == 1, (
        "Function anchor not found or not unique in tools.py - aborting, no changes made. "
        "Your tools.py may have diverged from the expected version."
    )
    content = content.replace(old_function_anchor, new_function)

    # --- Register the schema + registry entry ---
    old_registry_anchor = '''        },
    },
]

TOOL_REGISTRY = {
    "vision_analyze": vision_analyze,'''

    new_registry = '''        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_print_farm_status",
            "description": "Check whether the print farm manager server is online and reachable.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

TOOL_REGISTRY = {
    "check_print_farm_status": check_print_farm_status,
    "vision_analyze": vision_analyze,'''

    assert content.count(old_registry_anchor) == 1, (
        "Registry anchor not found or not unique in tools.py - aborting, no changes made. "
        "Your tools.py may have diverged from the expected version."
    )
    content = content.replace(old_registry_anchor, new_registry)

    with open(TOOLS_PY_PATH, "w") as f:
        f.write(content)

    print("Patch applied successfully to", TOOLS_PY_PATH)
    print("Set PRINT_FARM_URL env var to override the default IP if needed.")


if __name__ == "__main__":
    main()
