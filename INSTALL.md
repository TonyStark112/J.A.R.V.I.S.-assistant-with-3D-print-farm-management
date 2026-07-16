# Full Install Guide

Two boards. Do them in either order — they don't depend on each other until the final
wiring step.

---

## Part 1: Raspberry Pi 4 (2GB) — Print Farm Manager

### 1.1 Flash the OS

Raspberry Pi Imager → **Raspberry Pi OS Lite (64-bit)** (64-bit is required for Node 22).
In the advanced settings (gear icon) before writing:
- Set hostname (e.g. `printfarm`)
- Enable SSH, set username/password
- Configure WiFi

Write the image, boot the Pi, then:
```bash
ssh <your-username>@<hostname>.local
```

### 1.2 Update the system
```bash
sudo apt update && sudo apt full-upgrade -y
sudo reboot
```

### 1.3 Add swap (2GB RAM needs this for the frontend build step)

Recent Raspberry Pi OS builds don't ship `dphys-swapfile` — use a manual swapfile instead:
```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
free -h   # confirm a Swap: line appears
```

### 1.4 Install Node.js 22 LTS
```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt install -y nodejs
node -v   # confirm v22.x.x
```

### 1.5 Install build tools (for the native SQLite module)
```bash
sudo apt install -y build-essential python3 git
```
(Recent Pi OS images often already include these — the installer will just say
"already the newest version," which is fine.)

### 1.6 Clone and install
```bash
cd ~
git clone https://github.com/joeltelling/print-farm-manager.git
cd print-farm-manager
npm install
```

### 1.7 Install the client's own dependencies

**Important:** the frontend lives in its own subfolder with its own `package.json` — the
root `npm install` does *not* cascade into it. This must be run separately:
```bash
cd client
npm install
cd ..
```

### 1.8 Build the frontend
```bash
npm run build
```

### 1.9 Test run
```bash
npm start
```
From another device on the same network, open `http://<pi-hostname>.local:3000` and
confirm the UI loads. Ctrl+C to stop once confirmed.

### 1.10 Run permanently under PM2
```bash
sudo npm install -g pm2
pm2 start npm --name print-farm-manager -- start
pm2 save
pm2 startup
```
`pm2 startup` only **prints** a command — it doesn't run it. Copy the exact
`sudo env PATH=...` line it outputs and run that separately.

**Common mistake:** make sure you're actually SSH'd into the Pi (not the Jetson, if
you have both terminals open) before running these — check your prompt.

### 1.11 Verify it survives a reboot
```bash
sudo reboot
```
Wait ~1 minute, then load `http://<pi-hostname>.local:3000` again from another device.
It should come back with no manual restart needed.

### 1.12 Give the Pi a static/reserved IP

In your router's admin panel, reserve a fixed IP for the Pi's MAC address, so the
Jetson's `PRINT_FARM_URL` setting (Part 3) doesn't break if the IP changes.

### 1.13 Security note

Print Farm Manager has **no built-in authentication**. Don't port-forward its port to
the internet — LAN-only.

---

## Part 2: Jetson Orin Nano — JARVIS voice assistant

### 2.1 Flash JetPack 6.x

Use NVIDIA SDK Manager on a separate host PC to flash JetPack 6.x. Complete the
first-boot Ubuntu setup wizard.

### 2.2 Base prep
```bash
sudo apt update && sudo apt upgrade -y
curl -fsSL https://ollama.com/install.sh | sh
```
Plug in a USB webcam and a mic/speaker (or pair Bluetooth audio) now.

### 2.3 Clone and set up JARVIS
```bash
cd ~
git clone https://github.com/steffenpharai/Jarvis.git
cd Jarvis
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 2.4 Models and Ollama
```bash
bash scripts/bootstrap_models.sh
ollama pull qwen3:1.7b
sudo bash scripts/configure-ollama-systemd.sh
sudo systemctl daemon-reload && sudo systemctl restart ollama
```

### 2.5 Build the PWA frontend
```bash
cd pwa
npm install && npm run build
cd ..
```
(Requires Node.js — if not already installed: `curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -` then `sudo apt install -y nodejs`.)

### 2.6 Fix the CUDA / cuDNN / cuDSS version chain

**This is the trickiest part of the whole setup.** JARVIS needs GPU-enabled PyTorch, but
getting there on a JetPack 6.0 board (L4T R36.3.0, CUDA 12.2 out of the box) took three
layered fixes. Do them in this exact order.

**Check your actual versions first:**
```bash
cat /etc/nv_tegra_release
cat /usr/local/cuda/version.json
```

**Step A — Upgrade cuDNN via the compute-stack channel (no reflash needed).**
JetPack 6.x lets you upgrade CUDA/cuDNN/TensorRT independently of the OS/bootloader.
```bash
sudo cp /etc/apt/sources.list.d/nvidia-l4t-apt-source.list /etc/apt/sources.list.d/nvidia-l4t-apt-source.list.bak
echo "deb https://repo.download.nvidia.com/jetson/common r36.4 main" | sudo tee -a /etc/apt/sources.list.d/nvidia-l4t-apt-source.list
echo "deb https://repo.download.nvidia.com/jetson/t234 r36.4 main" | sudo tee -a /etc/apt/sources.list.d/nvidia-l4t-apt-source.list
sudo apt update
sudo apt install nvidia-jetpack
```
Review the package list apt shows before confirming — you want to see `cuda-toolkit-12-6`
and `libcudnn9-cuda-12` in there, and **no** `nvidia-l4t-core`/kernel/bootloader packages.
Confirm, let it install (~3.7GB download).

Then revert the repo file so future updates don't touch anything else:
```bash
sudo cp /etc/apt/sources.list.d/nvidia-l4t-apt-source.list.bak /etc/apt/sources.list.d/nvidia-l4t-apt-source.list
sudo apt update
sudo reboot
```

**Step B — Install the Jetson-specific PyTorch build (not the generic PyPI one).**
```bash
source ~/Jarvis/venv/bin/activate
pip uninstall torch torchvision -y
pip install torch torchvision --index-url https://pypi.jetson-ai-lab.io/jp6/cu126
```
(The `jp6/cu122` index was found to be dead/empty as of this writing — `cu126` worked.
If both fail, try `cu128` then `cu129`.)

**Step C — Install cuDSS** (a separate NVIDIA sparse-solver library that newer PyTorch
builds need, but which isn't part of the CUDA/cuDNN bundle):
```bash
cd ~
wget https://developer.download.nvidia.com/compute/cudss/0.7.1/local_installers/cudss-local-tegra-repo-ubuntu2204-0.7.1_0.7.1-1_arm64.deb
sudo dpkg -i cudss-local-tegra-repo-ubuntu2204-0.7.1_0.7.1-1_arm64.deb
sudo cp /var/cudss-local-tegra-repo-ubuntu2204-0.7.1/cudss-*-keyring.gpg /usr/share/keyrings/
sudo apt-get update
sudo apt-get -y install cudss
```

**Verify:**
```bash
cd ~/Jarvis
python3 -c "import torch; print(torch.__version__); print(torch.cuda.is_available())"
```
Must print `True` before continuing.

### 2.7 Fix numpy (needed for the YOLO export, gets undone by requirements.txt)
```bash
pip install "numpy<2" --force-reinstall
```
Note: this conflicts with `opencv-python`'s stated `numpy>=2` requirement. It hasn't
caused a failure in testing, but if vision/camera features throw numpy/cv2 import
errors later, this is the first thing to revisit.

### 2.8 Export the YOLO detection engine
```bash
bash scripts/export_yolo_engine.sh
```

### 2.9 Depth estimation — skip it

`scripts/export_depth_engine.sh` calls `torch.hub.load('LiheYoung/depth-anything', 'DepthAnything_V2_Small', ...)`,
which doesn't work: that repo is the *original* V1 model with no such entry point, and
the real V2 model doesn't support `torch.hub` loading at all — every official example
uses a manual git-clone + checkpoint-download flow instead. This is a bug in the
upstream script, not a environment issue. Recommendation: skip it, depth estimation just
won't be available. (Fixing it properly means rewriting the export script's Python to do
the manual clone/checkpoint approach — out of scope here.)

### 2.10 Lock performance mode
```bash
sudo nvpmodel -m 0
sudo jetson_clocks
```

### 2.11 First run
```bash
cd ~/Jarvis
python main.py --serve
```
From another device, load `http://<jetson-ip>:8000` and confirm the PWA loads.

### 2.12 Confirm which user/machine you're in, always

Multiple times during this setup, commands got run on the wrong machine (Pi vs Jetson)
because two SSH sessions looked identical. Keep them in separate terminal
tabs/windows with distinct labels, and always check the shell prompt
(`user@hostname`) before running anything.

---

## Part 3: Wire the two together

### 3.1 Confirm network connectivity

From the Jetson:
```bash
curl http://<pi-hostname>.local:3000/api/health
```
Expect: `{"status":"ok","timestamp":...}`. If `.local` doesn't resolve, use the Pi's IP
directly.

### 3.2 Apply the two patches

From your `Jarvis` checkout on the Jetson:
```bash
cd ~/Jarvis
source venv/bin/activate
pip install requests
python3 /path/to/patches/add_check_print_farm_status.py
python3 /path/to/patches/add_print_farm_intent_routing.py
```
Each patch script verifies the exact code it's replacing exists before writing anything —
if either fails with an `AssertionError`, no changes were made, and it means your
`tools.py`/`orchestrator.py` has diverged from what these patches expect (open an issue /
adjust the anchor text manually).

### 3.3 Set the Print Farm Manager URL
```bash
export PRINT_FARM_URL="http://<pi-ip>:3000"
```
Add this to `~/.bashrc` or wherever JARVIS loads its config to make it permanent.

### 3.4 Restart and test
```bash
pkill -f "main.py --serve"
python main.py --serve
```
Ask (by voice, or typed into the PWA chat panel): *"is the print farm online?"*

Expected reply: *"The print farm manager is online and responding normally, sir."*

---

## Troubleshooting quick reference

| Symptom | Likely cause |
|---|---|
| `npm run build` hangs/killed on the Pi | Swap not set up — see 1.3 |
| `vite: not found` | Forgot `client/npm install` — see 1.7 |
| `better-sqlite3` fails to compile | Missing `build-essential`/`python3` |
| `torch.cuda.is_available()` returns `False`, mentions "driver too old" | Wrong PyTorch build for your CUDA version — see 2.6 Step B |
| `ImportError: libcudnn.so.9` | cuDNN 9 not installed — see 2.6 Step A |
| `ImportError: libcudss.so.0` | cuDSS not installed — see 2.6 Step C |
| YOLO export: `numpy.core.multiarray failed to import` | numpy 2.x installed — see 2.7 |
| Depth export: `hubconf.py` not found | Known upstream bug — see 2.9, skip it |
| Assistant gives a vague/generic reply instead of using a tool | Check `orchestrator.py`'s `_TOOL_INTENT_PATTERNS` — tools not in that regex dict are never offered to the LLM, regardless of what's in `tools.py` |
| `pip install`/`npm install` commands fail with "No such file" | You're likely on the wrong machine — check your shell prompt |
