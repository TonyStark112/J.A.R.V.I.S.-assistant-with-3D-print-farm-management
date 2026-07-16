# Parts List

Everything actually used to build this setup, plus notes on what's required vs. optional.

## Compute

| Part | Role | Notes |
|---|---|---|
| **Jetson Orin Nano Developer Kit (8GB, Super)** | Runs JARVIS — LLM (via Ollama), voice STT/TTS, vision (YOLO/CUDA) | The 8GB variant matters — the whole memory budget in `VERIFICATION.md` is tuned around it. A 4GB Orin Nano would be tight. |
| **Raspberry Pi 4 Model B, 2GB RAM** | Runs Print Farm Manager | Works, but 2GB is the *minimum* comfortable amount — see the swap-file workaround in `INSTALL.md`. If buying fresh for this specific purpose, a 4GB or 8GB Pi 4 (or a Pi 5) avoids that workaround entirely. |

## Storage

| Part | Role | Notes |
|---|---|---|
| microSD card, 64GB+, A2/U3 rated | Raspberry Pi OS boot + SQLite DB | Print Farm Manager writes to SQLite frequently — a cheap/slow card will bottleneck it over time. |
| microSD card or NVMe SSD, 64GB+ | JetPack OS + models + engines | JetPack itself plus YOLO/TensorRT engine files and Ollama's model cache add up quickly; NVMe (if your carrier board supports it) is noticeably faster for model loading. |

## Power

| Part | Role | Notes |
|---|---|---|
| Official Jetson Orin Nano power supply | Jetson power | Under-spec'd power supplies cause random throttling/instability under GPU load — don't substitute a generic USB-C charger. |
| 5V/3A USB-C supply | Raspberry Pi 4 power | The official Raspberry Pi USB-C supply is the safe choice; underpowered supplies cause the under-voltage warning icon and flaky USB/WiFi behavior. |

## Peripherals (Jetson)

| Part | Role | Notes |
|---|---|---|
| USB webcam | Vision pipeline (YOLO detection, scene description) | Used at `/dev/video0` in this setup. |
| Microphone + speaker, or Bluetooth earbuds | Voice input/output (wake word, STT, TTS) | Either works — JARVIS has a Bluetooth auto-reconnect daemon built in if you go that route. |
| HDMI cable + monitor + USB keyboard | Initial setup / fallback local access | Optional if you're comfortable doing the whole flash + first boot headless, but genuinely useful as a fallback when SSH/network access breaks (which happened more than once during this build). |

## Networking — the one category worth buying properly

| Part | Role | Notes |
|---|---|---|
| **A real WiFi router or access point** | Shared network for Jetson + Pi + smart plug | Not optional in practice, even though this build limped along on phone/laptop hotspots for a while. Windows Mobile Hotspot proved unreliable for pairing IoT devices, and hotspots in general don't provide the permanent, stable network this setup needs to run unattended. Even an inexpensive travel router solves this permanently. |
| Ethernet cables (optional) | Wired connection for the Pi and/or Jetson | If your router's in reach, wiring the Pi in particular avoids WiFi flakiness for a device that's meant to run 3D printers unattended. |

## Smart home

| Part | Role | Notes |
|---|---|---|
| TP-Link Tapo Mini smart plug (P100) | Printer power on/off via voice | 2.4GHz WiFi only — no 5GHz support. Needs a TP-Link/Tapo account (email + password) for local control via `python-kasa`. |

## Not yet in the build, but referenced

| Part | Role | Notes |
|---|---|---|
| Actual 3D printer(s) | The thing Print Farm Manager ultimately manages | None connected yet as of this writing — Print Farm Manager and JARVIS are both fully set up and talking to each other, but with zero printers registered. |

## Buying notes

- Prices and exact model availability weren't looked up as part of this guide — check current
  retailers (official Raspberry Pi/NVIDIA resellers, or general electronics retailers) for
  current pricing before buying.
- Don't substitute the Jetson's power supply casually — it's the most common source of
  mysterious instability on these boards.
