# Clear Chat + Reminder Notifications

**Status: confirmed working end-to-end on real hardware** (Jetson Orin Nano running
JARVIS). Both features are live via the `patches/add_clear_chat_feature.py` and
`patches/add_reminder_notifications.py` scripts in this repo.

## A note on the patch scripts themselves

If you're applying these fresh, be aware: this codebase's Python files are
space-indented, but its `.ts`/`.svelte` frontend files are **tab-indented**. The patch
scripts here already account for this (their `.ts`/`.svelte` anchors use explicit `\t`
escapes), but if you ever see one of them abort with "anchor found 0 times" against a
frontend file, that mismatch is the most likely cause — see the dedicated section in
`TROUBLESHOOTING.md` ("Writing patch scripts against frontend files") for how to
diagnose and fix it properly, rather than guessing at whitespace by eye.

## Clear Chat

Adds a "Clear Chat" button to the top-right of the chat panel. Clicking it:
- Wipes the visible message history and localStorage cache immediately
- Sends a `clear_session` WebSocket message to the backend
- The backend pushes a sentinel (`"__clear_session__"`) onto the same query
  queue the orchestrator already reads real user queries from — reusing the
  exact mechanism this codebase already uses for ambient vision events,
  rather than inventing a new cross-thread signaling path
- The orchestrator's main loop resets `memory["summary"]` and `short_term`,
  persists the empty session, and replies "Memory cleared, sir."

If there's existing chat history, a confirm dialog appears first (no undo
once cleared).

### Apply it
```bash
cd ~/Jarvis
python3 patches/add_clear_chat_feature.py
cd pwa && npm run build && cd ..
```
Restart the server (`python main.py --serve`) afterward.

## Reminder Notifications

Adds browser-native notifications when a reminder's time has passed.

**Known limitation, by design:** the reminders backend stores `time` as free
text (e.g. `"14:00"` or `"tomorrow"`) — there's no structured datetime
field. Only strict `HH:MM` (24-hour) entries can be reliably matched
against the clock. Freeform entries like `"tomorrow"` won't trigger a
notification; fixing that properly would mean adding real date parsing and
likely changing `utils/reminders.py`'s data model, which is out of scope
here.

A reminder is considered due once the current time has reached or passed
its `HH:MM` value — not an exact-minute match — so an already-overdue
reminder will still notify once per browser session the first time it's
checked.

### Apply it

**1. Copy the new store file into place:**
```bash
cp new_files/notifications.ts ~/Jarvis/pwa/src/lib/stores/notifications.ts
```

**2. Run the patch script:**
```bash
cd ~/Jarvis
python3 patches/add_reminder_notifications.py
cd pwa && npm run build && cd ..
```

**3. Restart the server**, open the PWA, and click "Enable reminder
notifications" in the Reminders panel — browsers require this explicit
user action, it can't be requested silently on page load.

### Testing it

Add a reminder with a time a minute or two in the future (e.g. if it's
14:32, add one for `14:33`), leave the Reminders panel open, and wait —
the panel polls every 30 seconds, so it should notify within that window
once the time passes. This exact test was run and confirmed working on
real hardware.

## What's next for this feature area

A native phone/tablet app (via Capacitor, wrapping this same PWA rather than
rebuilding the UI) was planned as the next step once web notifications were
confirmed solid — that's now the case, so this is unblocked. The native
version would swap the browser Notification API in `notifications.ts` for
Capacitor's native notifications plugin, but reuse the same due-checking
logic (`checkDueReminders`) unchanged.

