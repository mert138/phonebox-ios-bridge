# phonebox-ios-bridge

> The easiest way to run the PhoneBox desktop agent as a **full-screen PWA on your iPhone**.

[PhoneBox](https://github.com/ersinkoc/phonebox) is an open-source desktop agent (a phone/remote panel for Claude Code). But the agent is hard-wired to `127.0.0.1:8765` and ships **no iOS client** — the official client is Android-only. This project is a lightweight Python reverse proxy that connects an iPhone as a full-screen PWA, *without touching the agent's source code*.

> ⚠️ **This is not an official PhoneBox project — it is a community contribution.** All rights to PhoneBox belong to its owners. Read the [license and responsibility](#license) section before use.

---

## Why does this project exist?

PhoneBoxAgent makes three things hard:

1. **It only binds to `127.0.0.1:8765`.** Because Kestrel uses `UseKestrel()`, `--urls` and `ASPNETCORE_URLS` are ignored — you can't reach it directly from the LAN.
2. **It validates Host/Origin headers.** The local port requires `Host = 127.0.0.1/localhost` and an empty or `http://127.0.0.1:8765` Origin, otherwise it returns `403`.
3. **Approval cards expect a phone client.** Claude Code `Allow/Deny` cards are only sent to clients the agent treats as a "connected phone" — the browser panel does not qualify.

This proxy combines three pieces to solve it:

| Piece | What it does |
|---|---|
| **Host/Origin rewrite** | Rewrites the request target to `127.0.0.1:8765` and the headers to values the agent accepts → the `403` problem disappears. |
| **`X-PhoneBox-App` injection** | Makes the agent treat the panel as a "connected phone" → approval cards reach the iPhone. |
| **PWA layer** | `manifest.json` + icons + full-screen meta tags → works like a real app via "Add to Home Screen". |

Result: open `http://<PC-IP>:8766/` in Safari, add it to your home screen, and PhoneBox runs full-screen — with Claude Code permissions landing directly on your phone.

---

## ⭐ The original part: `X-PhoneBox-App` injection

The project's most important discovery is injecting the **`X-PhoneBox-App`** header.

PhoneBox's `RequestGate` only marks requests carrying `X-PhoneBox-App` as a "connected phone" and updates the `PhoneLastSeen` timestamp. `ApprovalStore` only forwards a Claude Code approval card (`Allow/Deny`) to the phone if the phone was seen **within the last 5 seconds**.

The browser panel sends `X-PhoneBox-Panel: 1` instead. As a result, **connecting via a browser never counts as a phone, and approval cards never appear** — permissions stay on the computer.

This proxy adds `X-PhoneBox-App: <version>` to every request, convincing the agent that "a phone is connected", so Claude Code approval prompts drop straight onto your iPhone screen.

Full explanation: [`docs/HOW-IT-WORKS.md`](docs/HOW-IT-WORKS.md)

---

## Features

- 🔓 **Token bypass** (LAN use; security is secondary)
- 🔁 **Host + Origin rewrite** — defeats PhoneBox's `403` gate
- 📱 **`X-PhoneBox-App` injection** — approval cards reach the phone
- 📡 **SSE** (`/api/stream`) and **WebSocket** (`/api/trackpad`) relay
- 🎵 **Media filter** (optional) — video sources are blocked, only music apps' "now playing" reaches the phone
- 🖼️ **PWA** — manifest + icons + full screen + "Settings ↔ Panel" toggle
- ⚙️ **Config-driven** — port/target/header values read from `proxy/config.json`
- 🧱 Static PWA assets (`pwa/`) + dynamic fallback

---

## Requirements

- **Windows 10/11** (the machine running PhoneBoxAgent)
- **PhoneBoxAgent** installed and running (`http://127.0.0.1:8765`)
- **Python 3.8+** (only `aiohttp` is required)
- iPhone on the same local network (Wi‑Fi) as the PC

---

## Installation

### Automatic (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

The script finds Python, installs `aiohttp`, creates `config.json`, adds a firewall rule, starts the proxy in the background, adds a startup shortcut, and finally prints the URL to type on the iPhone.

### Manual

```bash
cd proxy
python -m pip install -r requirements.txt
cp config.example.json config.json
python proxy.py 8766
```

---

## Using it on iPhone

1. Make sure the iPhone is on the same Wi‑Fi as the PC.
2. In Safari, open `http://<PC-IP>:8766/` (find the PC's IP with `ipconfig`).
3. **Share → Add to Home Screen** to add it to your home screen.
4. Tap the icon → PhoneBox opens full-screen.

> Views: `/` = Settings, `/panel/` = phone panel. The button in the top-right toggles between them.

---

## Configuration

`proxy/config.json`:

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

| Key | Description |
|---|---|
| `port` | Port the proxy listens on for the LAN |
| `target` | The PhoneBox agent address (usually unchanged) |
| `host_header` | `Host` written upstream |
| `origin_header` | `Origin` written upstream |
| `x_phonebox_app` | Injected value so the agent treats the client as a "phone" (must match the PhoneBox version) |
| `mediaFilter.enabled` | Toggle the media filter |
| `mediaFilter.blockKeywords` | Words that block media if found in `app`/`title`/`artist` |
| `mediaFilter.allowApps` | App names allowed through (allowlist) |

> `config.json` is git-ignored (`.gitignore`). Never commit real IPs/tokens.

### How the media filter works

PhoneBox sends the Windows media session (`app`, `title`, `artist`, …) via the SSE state frame and `/api/media` — this covers YouTube, Netflix and Twitch as much as Spotify. The filter lets only music apps reach the phone:

1. `app` contains an `allowApps` entry → **passes** (allow wins; "YouTube Music" passes despite "youtube" in `blockKeywords`).
2. A `blockKeywords` word appears in `app`/`title`/`artist` → **blocked** (`media` is emptied).
3. `allowApps` is set and nothing matched → **blocked** (default deny).
4. Both lists empty → **passes**.

Set `mediaFilter.enabled` to `false` to turn it off.

---

## Project layout

```
phonebox-ios-bridge/
├── README.md / README.en.md
├── LICENSE                      # MIT
├── .gitignore
├── proxy/
│   ├── proxy.py                 # Reverse proxy (main file)
│   ├── config.example.json      # Example config
│   └── requirements.txt         # aiohttp
├── pwa/
│   ├── manifest.json            # PWA manifest
│   └── icons/                   # Static PNG icons (dynamic fallback)
├── scripts/
│   ├── install.ps1              # One-step install
│   └── start-background.ps1     # Start in background
└── docs/
    ├── SETUP.md
    ├── HOW-IT-WORKS.md
    └── TROUBLESHOOTING.md
```

---

## Troubleshooting

Common errors and fixes: [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md)

Quick summary:
- **`403 Forbidden`** → make sure you go through the proxy (`8766`, not `8765`).
- **`502 Bad Gateway` / "Empty reply"** → PhoneBoxAgent is not running.
- **PWA asks for a token from the home screen** → delete the home-screen shortcut and re-add it from the browser (the proxy bypasses the token).
- **Approval cards don't reach the phone** → check that `phoneApprovals` is on in PhoneBox settings and the agent version matches `x_phonebox_app`.

---

## Security

This proxy exposes PhoneBox's local port to the LAN **without authentication**. Use only on a trusted home network. There is **no** authentication, TLS, or restriction.

---

## License

MIT. See [`LICENSE`](LICENSE).

PhoneBox is an independent project: [github.com/ersinkoc/phonebox](https://github.com/ersinkoc/phonebox). This project only uses PhoneBox; it is not part of it and is not endorsed by the PhoneBox owners.
