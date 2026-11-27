# Setup

This guide walks through installing `phonebox-ios-bridge` from scratch and getting it working on an iPhone.

## Prerequisites

1. **PhoneBoxAgent installed and running** — reachable at `http://127.0.0.1:8765` from a browser.
2. **Python 3.8+** — installed and on `PATH` (`python --version` works).
3. **iPhone** — on the same Wi‑Fi network as the PC.

## 1. Get the files

Clone/copy the project into a folder (e.g. `C:\phonebox-ios-bridge`).

## 2. Configuration

```bash
cd proxy
cp config.example.json config.json    # Linux/macOS
#   Windows: copy config.example.json config.json
```

`config.json` contents:

```json
{
  "port": 8766,
  "target": "http://127.0.0.1:8765",
  "host_header": "127.0.0.1:8765",
  "origin_header": "http://127.0.0.1:8765",
  "x_phonebox_app": "0.9.32",
  "mediaFilter": {
    "enabled": true,
    "blockKeywords": ["youtube", "video", "netflix", "twitch"],
    "allowApps": ["spotify", "youtube music", "apple music"]
  }
}
```

> **`x_phonebox_app`** must match the PhoneBox agent version. If it doesn't, approval cards may not reach the phone. Find the agent version at `http://127.0.0.1:8765/` or in `agent.log` (`PhoneBox agent X.Y.Z ready`).
>
> **`mediaFilter`** (optional) blocks video sources (YouTube, Netflix, Twitch, etc.) and lets through only music apps' "now playing" info. Set `enabled` to `false` to turn it off. Details: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md).

## 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

Only `aiohttp` is installed. `websockets` is not needed.

## 4. Start the proxy

```bash
python proxy.py 8766
```

On a successful start you'll see:

```
[PhoneBox proxy] listening on: 0.0.0.0:8766 -> http://127.0.0.1:8765  (NO TOKEN CHECK)
[PhoneBox proxy] Settings: http://<PC-IP>:8766/
[PhoneBox proxy] Panel:    http://<PC-IP>:8766/panel/
```

## 5. Find the PC's IP address

```powershell
ipconfig
```

Note the `IPv4 Address` value (e.g. `192.168.1.42`).

## 6. Firewall rule (if needed)

If the proxy is unreachable from the LAN, the Windows firewall may be blocking it. In an **administrator** PowerShell:

```powershell
New-NetFirewallRule -DisplayName "phonebox-ios-bridge" -Direction Inbound -Protocol TCP -LocalPort 8766 -Action Allow
```

## 7. Connect on iPhone

1. Open Safari.
2. Go to `http://192.168.1.42:8766/`.
3. **Share → Add to Home Screen**.
4. Tap the icon on the home screen.

> `/` is the settings view, `/panel/` is the phone panel. The button in the top-right toggles between them.

## 8. Claude Code permissions (optional but recommended)

For the PhoneBox agent to route Claude Code permissions to the phone, use the agent's own "hook installation" feature (the steps in PhoneBox's official guide). This project does not provide the hook itself; it provides the proxy layer that makes the hook's permission requests show up **on the phone screen**.

The flow in short:
1. The PhoneBox hook sends Claude Code's `PermissionRequest` to `POST /api/hooks/claude/permission`.
2. Thanks to the `X-PhoneBox-App` header, the agent treats the browser panel as a "connected phone".
3. The `Allow/Deny` card drops onto the iPhone screen.

## Automatic install

To do everything on Windows in one command:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

This script runs the Python check, dependency install, config generation, firewall rule, background start and login-shortcut steps in order, and finally prints the URL.
