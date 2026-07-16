# Troubleshooting Guide

Every issue actually hit while building this, organized by where it showed up. Each entry
has the symptom, what it actually meant, and the fix.

---

## Raspberry Pi / Print Farm Manager

### `sudo: dphys-swapfile: command not found`
**Meaning:** Recent Raspberry Pi OS builds dropped this package from the default image.
**Fix:** Use a manual swapfile instead of the package:
```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### `npm run build` hangs, gets killed, or the SSH session drops during it
**Meaning:** Out-of-memory during the Vite frontend build — common on a 2GB Pi.
**Fix:** Confirm swap is active (`free -h` should show a non-zero `Swap:` line) before
building. If it still fails, build on another machine and copy `client/dist` over instead.

### `sh: 1: vite: not found`
**Meaning:** The frontend lives in its own `client/` subfolder with its own
`package.json`. The root `npm install` does **not** cascade into subfolders — this is not
an npm workspace setup.
**Fix:**
```bash
cd client && npm install && cd ..
npm run build
```

### `Permission denied (publickey,password)` on SSH
**Meaning:** Wrong username — likely trying a placeholder or guessed username instead of
whatever you actually set in Raspberry Pi Imager's advanced settings.
**Fix:** Use the exact username you configured at flash time. If you genuinely don't
remember it, re-flash rather than guessing repeatedly (repeated failed attempts can
trigger temporary lockouts on some configurations).

### PM2 shows the app "online" but nothing works / wrong processes listed
**Meaning:** Almost certainly ran the PM2 commands on the wrong machine. If you have both
the Pi and the Jetson SSH'd in across different terminal tabs, it's easy to type Pi
commands into the Jetson's terminal (or vice versa) without noticing.
**Fix:** Always check your shell prompt (`user@hostname`) before running anything. Clean
up a mistaken process with `pm2 delete <name>` on whichever machine it landed on, then
redo it on the correct one. Consider giving your terminal tabs distinct colors/labels per
machine.

### `pm2 startup` doesn't survive a reboot
**Meaning:** `pm2 startup` only **prints** a setup command — it doesn't apply it.
**Fix:** Copy the exact `sudo env PATH=...` line it outputs and run that separately, then
`pm2 save` again.

---

## Jetson / JARVIS — CUDA chain

This was the hardest part of the whole build. Symptoms below happened in this order —
fixing one commonly reveals the next.

### `CUDA required for vision: PyTorch not compiled with CUDA`
**Meaning:** The installed PyTorch is CPU-only.
**Fix:** Run the project's own install script first if you haven't:
```bash
bash scripts/install-pytorch-cuda-nvidia.sh
```

### That script installs a version, but `torch.cuda.is_available()` still returns `False`, with a warning like "NVIDIA driver on your system is too old"
**Meaning:** Misleading message — on Jetson, this usually means the installed wheel
targets a newer CUDA version than what's actually on the board (e.g. a generic PyPI
`linux_aarch64` wheel built for CUDA 13, meant for server-class ARM chips, not Jetson's
embedded GPU). "Update your driver" isn't actionable on Jetson the way it is on desktop.
**Fix:** Uninstall it and install from Jetson AI Lab's own package index instead of
generic PyPI:
```bash
pip uninstall torch torchvision -y
pip install torch torchvision --index-url https://pypi.jetson-ai-lab.io/jp6/cu126
```
If `jp6/cu122` gives "no matching distribution," that index has been unreliable/empty —
try `cu126`, then `cu128`, then `cu129` in that order.

### `ImportError: libcudnn.so.9: cannot open shared object file`
**Meaning:** The Jetson-specific wheel needs cuDNN 9, but JetPack 6.0 out of the box only
ships cuDNN 8.9.
**Fix:** Upgrade just the compute stack (not the whole OS) via JetPack's point-release
apt channel:
```bash
sudo cp /etc/apt/sources.list.d/nvidia-l4t-apt-source.list /etc/apt/sources.list.d/nvidia-l4t-apt-source.list.bak
echo "deb https://repo.download.nvidia.com/jetson/common r36.4 main" | sudo tee -a /etc/apt/sources.list.d/nvidia-l4t-apt-source.list
echo "deb https://repo.download.nvidia.com/jetson/t234 r36.4 main" | sudo tee -a /etc/apt/sources.list.d/nvidia-l4t-apt-source.list
sudo apt update
sudo apt install nvidia-jetpack
```
Before confirming, check the package list apt shows you — you want `libcudnn9-cuda-12`
and `cuda-toolkit-12-6` in there, and no `nvidia-l4t-core`/kernel/bootloader packages.
Then revert the repo file so future updates don't touch anything else:
```bash
sudo cp /etc/apt/sources.list.d/nvidia-l4t-apt-source.list.bak /etc/apt/sources.list.d/nvidia-l4t-apt-source.list
sudo apt update && sudo reboot
```

### `ImportError: libcudss.so.0: cannot open shared object file`
**Meaning:** Newer PyTorch builds also need NVIDIA's cuDSS (sparse solver) library,
which isn't part of the CUDA/cuDNN bundle at all — it's installed separately.
**Fix:**
```bash
cd ~
wget https://developer.download.nvidia.com/compute/cudss/0.7.1/local_installers/cudss-local-tegra-repo-ubuntu2204-0.7.1_0.7.1-1_arm64.deb
sudo dpkg -i cudss-local-tegra-repo-ubuntu2204-0.7.1_0.7.1-1_arm64.deb
sudo cp /var/cudss-local-tegra-repo-ubuntu2204-0.7.1/cudss-*-keyring.gpg /usr/share/keyrings/
sudo apt-get update && sudo apt-get -y install cudss
```

### `venv/bin/activate: No such file or directory` (but commands after it still seem to run)
**Meaning:** Two possibilities — either the venv is genuinely broken/missing, or (more
commonly here) `pip`/other commands ran against the system/user Python instead of the
venv, silently, because the `source` failed but the shell kept going.
**Fix:** Check `ls -la ~/Jarvis/venv/bin` first. If it's genuinely missing/incomplete,
recreate with `python3 -m venv venv --system-site-packages` so it can still see anything
installed at the system level (like the CUDA-enabled PyTorch).

### YOLO export fails: `numpy.core.multiarray failed to import` (matplotlib error)
**Meaning:** numpy 2.x is installed; some dependency (matplotlib, in this case) needs
numpy 1.x.
**Fix:** `pip install "numpy<2" --force-reinstall`. Note this will keep getting undone by
`pip install -r requirements.txt`, since the requirements file wants numpy 2.x — reapply
after any full dependency reinstall.

### Depth export fails: `hubconf.py` not found, even after clearing the cache
**Meaning:** This is a genuine bug in the upstream `export_depth_engine.sh` script, not
an environment problem. It calls
`torch.hub.load('LiheYoung/depth-anything', 'DepthAnything_V2_Small', ...)` — but that
repo is the *original V1* model with no such entry point, and the real V2 model doesn't
support `torch.hub` loading at all (every official example uses a manual git-clone +
checkpoint-download flow).
**Fix:** Skip it. Depth estimation just won't be available; nothing else depends on it.

---

## Tool-calling / voice control

### A new tool works when called directly in Python, but the assistant gives a vague, unrelated-sounding reply instead of using it
**Meaning:** This is the single biggest gotcha in this whole project.
`orchestrator.py` does keyword-based intent routing (`_TOOL_INTENT_PATTERNS`) **before**
the LLM ever sees the tool list, to save the small model's limited reasoning budget. A
tool registered in `tools.py`'s `TOOL_REGISTRY` but missing from that regex dict is
**never offered to the LLM at all**, regardless of what you say. The LLM isn't ignoring
the tool — it never knew it existed for that query.
**Fix:** Add a matching regex pattern to `_TOOL_INTENT_PATTERNS` in `orchestrator.py` for
every new tool (see `patches/add_print_farm_intent_routing.py` for a working example).

### `python main.py --one-shot "..."` never uses tools
**Meaning:** Not a bug — `--one-shot` is plain LLM chat by design, per
`VERIFICATION.md`'s own CLI table. Only `--orchestrator` and `--serve` run the full
pipeline with tool access.
**Fix:** Test tool-calling via `--serve` (using the PWA chat panel) or `--orchestrator`,
not `--one-shot`.

### A patch script raises `AssertionError: anchor not found`
**Meaning:** Good — this is the safety check working as intended. It means the exact
code block the patch expected to find doesn't exist (or isn't unique) in your file,
usually because the file has changed since the patch was written, or the patch was
already applied once.
**Fix:** Open the target file and check manually whether the change is already there. If
not, the patch's anchor text needs adjusting to match your actual file — don't force it
through.

---

## Networking

### Commands fail with "No such file or directory" that seem to contradict earlier successful commands
**Meaning:** Very likely you're not on the machine you think you are. If two SSH
sessions (Pi and Jetson) are open across terminal tabs that look identical, it's
extremely easy to type into the wrong one.
**Fix:** Always check the shell prompt (`user@hostname`) before running anything,
especially after switching tabs/windows.

### Tapo plug won't connect to a Windows laptop hotspot, even though it appears in the network list
**Meaning:** Several possible causes stack here: Tapo plugs are 2.4GHz-only (many
hotspots default to 5GHz or "auto"), some hotspots default to WPA3 (Tapo needs WPA2-PSK),
and Windows Mobile Hotspot has a documented history of flakiness with cheap embedded WiFi
devices specifically — separate from the band/security issues.
**Fix, in order:** force the hotspot to 2.4GHz explicitly; confirm WPA2-Personal
security; if it still won't pair, try a phone's hotspot instead — this isolates whether
Windows Mobile Hotspot itself is the problem (it usually is).

### `bash: !Something!: event not found`
**Meaning:** Bash's history-expansion feature treats `!` as special in interactive
shells — a password or string containing `!` gets misinterpreted as a request to rerun a
previous command.
**Fix:** `set +H` before running the command, or wrap the value in single quotes (though
quoting alone doesn't always suppress history expansion for `!` — `set +H` is the
reliable fix).

### `python -m kasa discover ...` → `No module named kasa.__main__`
**Meaning:** `python-kasa` installs its own CLI executable; it's not meant to be invoked
via `python -m`.
**Fix:** Use the `kasa` command directly: `kasa discover --username ... --password ...`.
If "command not found," add `~/.local/bin` to `PATH` (`export PATH="$HOME/.local/bin:$PATH"`).

### Plug pairs successfully, but the Jetson still can't discover/control it
**Meaning:** The plug and the Jetson are on two different networks (e.g. plug paired to
a phone hotspot, Jetson still on a laptop hotspot). `python-kasa` can only see devices on
the same local network it's running on.
**Fix:** Get the plug, the Jetson, and ideally the Pi onto one single stable network —
this is the point where a real router stops being optional. See `PARTS_LIST.md`.

---

## Writing patch scripts against frontend (Svelte/TypeScript) files

This whole category came up while wiring in the Clear Chat button and reminder
notifications, and is worth understanding generally — it'll apply to any future patch
against `.svelte`/`.ts` files in this project.

### A patch script that worked fine on Python files (`tools.py`, `orchestrator.py`) aborts immediately on a `.ts`/`.svelte` file, with the anchor "found 0 times"
**Meaning:** This codebase's Python files are space-indented (standard PEP 8), but its
SvelteKit frontend files (`.ts`, `.svelte`) are **tab-indented** — a common Prettier
default. A patch script anchor written by copying text out of a terminal-pasted view of
the file will contain spaces (however many columns a tab visually occupied in that
terminal), not the real tab characters the file actually contains on disk. Since spaces
and tabs are different bytes, the anchor never matches, even though the two look
visually identical in a terminal.
**Fix:** Confirm the real indentation before writing any anchor:
```bash
tail -15 path/to/file.ts | cat -A
```
`^I` in the output means a real tab character; plain spaces mean actual spaces. For an
even more unambiguous check (catches subtler issues `cat -A` can still hide, like
trailing whitespace):
```bash
python3 -c "
with open('path/to/file.ts') as f:
    content = f.read()
print(repr(content[-700:]))
"
```
This prints the file's raw tail as a Python string literal — every tab (`\t`), newline
(`\n`), and space is unambiguous. Build the patch script's anchor strings using explicit
`\t` escapes to match, rather than typing out visual whitespace by hand.

### A patch script's anchor still doesn't match, even after switching to `\t` escapes, in a way that seems to contradict a byte-for-byte comparison
**Meaning:** Before concluding the anchor itself is wrong, confirm the *file that
actually ran* is the corrected version. In this build, a file transferred via VS Code's
Remote-SSH drag-and-drop appeared to update, but the old (pre-fix) version was still the
one being executed — the drag-and-drop had silently failed to overwrite the existing
file instead of erroring out.
**Fix:** Don't assume a drag-and-drop overwrite succeeded. Verify directly:
```bash
grep -c "some-unique-string-only-in-the-new-version" path/to/patched_file.py
```
If a change to comment text (something that doesn't affect program behavior at all)
still fails to appear after a supposed re-transfer, delete the file outright first
(`rm path/to/file.py`) and confirm it's actually gone (`ls path/to/file.py` should error)
before transferring again — this removes any ambiguity about whether the new copy
actually landed.

### A patch script produces no output at all, not even an `ABORTED` message
**Meaning:** The script always prints something on every run (either success or an abort
message) unless it never really executed the code you think it did — most likely the
file didn't save with its full content (a paste got cut off partway, or an editor's save
silently truncated something).
**Fix:** Check the file actually contains everything expected before rerunning:
```bash
wc -l path/to/script.py
tail -5 path/to/script.py
```
Compare the line count to what's expected, and confirm the last few lines are actually
the script's real ending (e.g. its final `print(...)` calls), not something cut off
mid-block.

### The most reliable way to get a patch script onto the Jetson, if drag-and-drop keeps failing
Create the file directly in VS Code's own editor (right-click the target folder →
**New File** → paste the content → save) rather than transferring an already-created
file. Since VS Code writes directly over the same Remote-SSH connection used for
editing, this sidesteps the separate file-upload mechanism entirely — and was what
ultimately got both patch scripts onto the Jetson successfully in this build.


