# Jetson JARVIS + Print Farm Manager Integration

Voice-controlled 3D print farm monitoring: a [JARVIS voice assistant](https://github.com/steffenpharai/Jarvis)
running on a Jetson Orin Nano, talking to a headless
[Print Farm Manager](https://github.com/joeltelling/print-farm-manager) instance running on a
Raspberry Pi, over the local network.

This repo is **not a fork** of either project — it's the glue: patch scripts, a printer
smart-plug tool module, and the install steps that got the two talking to each other.

## What's actually working right now

- Ask Jarvis (by voice or by typing in its PWA chat panel), *"is the print farm online?"*
  — it checks Print Farm Manager's `/api/health` endpoint over the network and reports back.
- Print Farm Manager runs permanently on a Raspberry Pi 4 (2GB), managed by PM2, survives reboots.
- Jarvis runs permanently on a Jetson Orin Nano with full CUDA/cuDNN/TensorRT support.
- **Clear Chat button** in the PWA chat panel resets both the visible conversation *and*
  the backend's actual session memory (summary + short-term turn history) — confirmed
  working end-to-end on real hardware.
- **Reminder notifications** — the Reminders panel requests browser notification
  permission and fires a real notification once a reminder's clock time (`HH:MM` format)
  has passed. Confirmed working end-to-end on real hardware.

## What's built but not yet wired in

- **`tools_extended.py`** — a module of additional tools (TP-Link Tapo smart plug on/off,
  web search, notes, music, email, calendar, browser actions) written against Jarvis's
  tool-calling pattern. Not yet integrated into the live `tools.py`/`orchestrator.py` the
  way the print-farm-status tool is — see `docs/tools_extended_integration.md` for the plan.
- **Tapo smart plug control** — the plug is paired to a phone hotspot; it and the Jetson
  need to share a stable network before this can be tested end-to-end. See the
  "Known limitations" section below.
- **Native phone/tablet app** — planned via Capacitor, wrapping the existing PWA rather
  than rebuilding the UI from scratch. Not started yet; was sequenced to come after the
  web-based notification system (above) was confirmed working, since the native version
  reuses the same due-reminder logic, just swapping the browser Notification API for
  Capacitor's native notifications plugin.

## Architecture

```
┌─────────────────────────┐         LAN          ┌──────────────────────────┐
│   Jetson Orin Nano       │ ────────────────────▶│   Raspberry Pi 4 (2GB)   │
│   - JARVIS orchestrator  │   http://<pi-ip>:3000│   - Print Farm Manager   │
│   - Ollama (qwen3:1.7b)  │   /api/health         │   - PM2-managed          │
│   - Voice (STT/TTS)      │                       │   - SQLite + Express     │
│   - PWA on :8000         │                       └──────────────────────────┘
└─────────────────────────┘
```

## Repo layout

```
README.md                                  — this file
INSTALL.md                                  — full step-by-step setup for both boards
PARTS_LIST.md                               — hardware used, what's required vs. optional
TROUBLESHOOTING.md                          — every real issue hit during the build, and the fix
patches/add_check_print_farm_status.py      — adds the print-farm-status tool to Jarvis's tools.py
patches/add_print_farm_intent_routing.py    — teaches Jarvis's keyword router to trigger it
patches/add_clear_chat_feature.py           — adds the Clear Chat button + backend session reset
patches/add_reminder_notifications.py       — wires due-reminder notifications into the Reminders panel
new_files/notifications.ts                  — new store file required by add_reminder_notifications.py
tools_extended.py                           — optional additional tools (not yet wired in)
docs/tools_extended_integration.md          — how to wire tools_extended.py in when ready
docs/print_farm_api_notes.md                — what the real Print Farm Manager server code does
docs/chat_and_notifications.md              — how the clear-chat/notification patches work and how to apply them
```

## Quick start

See [`INSTALL.md`](./INSTALL.md) for the full walkthrough, [`PARTS_LIST.md`](./PARTS_LIST.md)
for hardware, and [`TROUBLESHOOTING.md`](./TROUBLESHOOTING.md) if something goes wrong.
Short version:

1. Flash and set up the Pi 4, install Print Farm Manager, run it under PM2.
2. Flash and set up the Jetson Orin Nano, install JARVIS, fix the CUDA/cuDNN/cuDSS
   version chain (JetPack 6.0 needs some manual package upgrades — see INSTALL.md, it's
   the trickiest part).
3. Run the patch scripts in `patches/` against your Jarvis checkout (print-farm status,
   clear chat, reminder notifications — see `docs/chat_and_notifications.md` for the
   latter two).
4. Set `PRINT_FARM_URL` to point at your Pi.
5. Ask Jarvis: *"is the print farm online?"*

## Known limitations

- **Print Farm Manager has no "start this specific job" API.** It auto-dispatches queued
  jobs to idle printers on its own (`scheduler.js` sweeps continuously). There's no
  endpoint to say "print job X now" by name — voice control here is currently
  status-checking only, not job triggering. See `docs/print_farm_api_notes.md`.
- **Print Farm Manager has no authentication.** Don't expose its port to the internet —
  LAN-only by design.
- **The upstream Jarvis depth-estimation export script is broken** (`scripts/export_depth_engine.sh`
  calls a `torch.hub` entry point that doesn't exist for DepthAnything V2). Not fixed here;
  depth estimation is simply disabled. YOLO object detection is unaffected.
- **The Tapo smart plug needs its own stable network.** Windows Mobile Hotspot proved
  unreliable for pairing it; a phone hotspot worked for pairing, but the plug and Jetson
  need to be on the *same* network to actually talk — a proper router is the real fix.

## Hardware

| Device | Role |
|---|---|
| Raspberry Pi 4 Model B (2GB) | Print Farm Manager |
| Jetson Orin Nano (8GB, Super) | JARVIS voice assistant |
| TP-Link Tapo Mini smart plug | Printer power control (not yet networked in) |


project video
https://drive.google.com/drive/folders/1-VxXPtXRhIVa9qmwxg50J19wen4kBEsv?usp=sharing
