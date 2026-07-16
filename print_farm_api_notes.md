# Print Farm Manager API notes

Findings from reading the actual `server/index.js` and `server/routes/printers.js` source
(not guessed from the README — read directly).

## There is no "start this specific job" endpoint

Print Farm Manager is designed around **continuous automatic dispatch**, not manual job
triggering. On server startup:
```js
scheduler.start();
poller.start();
```
The scheduler and printer-status poller run indefinitely in the background, sweeping for
idle printers and feeding them the next queued job automatically. There's no concept of
"operator picks job X to print now."

## The closest existing endpoints

| Endpoint | What it actually does |
|---|---|
| `POST /api/scheduler/dispatch` | Forces an immediate dispatch sweep (`scheduler.sweepIdlePrinters()`) instead of waiting for the next automatic poll. Doesn't target a specific job. |
| `POST /api/printers/:id/set-ready` | Releases a hold on **one specific printer** and dispatches whatever's next in queue for that printer's model (`scheduler.scheduleForPrinter(printer)`). Targets a printer, not a job. |
| `POST /api/printers/:id/recommission` | Brings a decommissioned printer back online and immediately dispatches to it. |
| `POST /api/printers/set-ready-batch` | Same as `set-ready` but for multiple printer IDs at once. |

None of these let you say "print part/work-order X" by name. Which job gets dispatched to
a newly-freed printer is decided by the scheduler's internal queue-priority logic (in
`scheduler.js`, not reviewed in detail here — that's where you'd look next if you want to
build true "print X now" voice control).

## If you want real "print this specific job" voice control later

You'd need to either:
1. Read `scheduler.js` to understand queue ordering, and find/add a way to bump a specific
   part/project to the front of the queue, then trigger `/api/scheduler/dispatch`, or
2. Add a genuinely new route to Print Farm Manager itself — something like
   `POST /api/printers/:id/dispatch-specific` that bypasses the normal queue logic and
   force-assigns a named job to a named printer. This would be a real code change to the
   upstream project, not just a client-side integration.

Neither was attempted here — current integration is status-checking only
(`GET /api/health`).

## Other useful read-only endpoints (not yet used, but available)

- `GET /api/printers` — list active printers with live status
- `GET /api/dashboard` — farm-wide summary stats
- `GET /api/printers/:id` — single printer detail
- `GET /api/notifications` — surfaced notifications/warnings

These would be reasonable next additions for status-reporting tools beyond a simple
online/offline check (e.g. "how many printers are currently running?").
