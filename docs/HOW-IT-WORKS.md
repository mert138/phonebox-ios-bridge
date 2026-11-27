# How it works

This document explains **why** the proxy works — that is, which mechanisms inside PhoneBox it targets. It describes the agent-side reality that makes the code correct, not what the code does line by line.

## Problem 1: Kestrel pins the address

PhoneBoxAgent is pinned to `127.0.0.1:8765` via `UseKestrel()` in `Program.cs`. Because of this:

- the `ASPNETCORE_URLS` environment variable, and
- the `--urls` command-line argument

**are both ignored.** `agent.log` shows this warning:

```
warn Kestrel: Overriding address(es) 'http://0.0.0.0:8765'. Binding to endpoints defined via IConfiguration and/or UseKestrel() instead.
```

So even if you try to bind the agent to `0.0.0.0`, it falls back to loopback. There is no way to reach it directly from the LAN.

**Solution:** Leave the agent where it is; put a reverse proxy in front of it that listens on the LAN (`0.0.0.0`) and forwards requests to loopback.

## Problem 2: RequestGate — Host/Origin validation

The local port (8765) does not require a token, but `RequestGate` validates:

- the **`Host`** header must be `127.0.0.1` or `localhost`.
- the **`Origin`** header must be empty or in `http://127.0.0.1:8765` / `http://localhost:8765`.

A request from the iPhone has `Host = 192.168.1.42:8766` and `Origin = http://192.168.1.42:8766` → the agent returns `403`.

`BrowserGuard` also inspects `Sec-Fetch-Site`.

**Solution:** The proxy rewrites `Host` and `Origin` on the upstream request to the values the agent expects, sets `Accept-Encoding` to `identity`, and carries the response on its own connection. The agent then believes the request is "coming from local".

## Problem 3: SSE and WebSocket

The agent uses two live transports:

- **SSE** (`/api/stream`, `text/event-stream`) — screen stream / state updates.
- **WebSocket** (`/api/trackpad`) — trackpad/touch commands.

A simple HTTP proxy closes these streams (open-ended responses with no content-length). This proxy:

- forwards the SSE response chunk-by-chunk with `iter_any()`,
- establishes a bidirectional relay for WebSocket via `ws_connect`.

## ⭐ Problem 4 (the main discovery): Approval cards — `X-PhoneBox-App`

In PhoneBox, Claude Code permissions go through this chain:

1. Claude Code's `PermissionRequest` hook → `POST /api/hooks/claude/permission`.
2. `RequestGate` updates `ApprovalStore.PhoneLastSeen` if the request carries an **`X-PhoneBox-App`** header.
3. `ApprovalStore.AskAsync` returns **null** (permission stays on the computer) unless `PhoneConnected` — i.e. `PhoneLastSeen` updated within the last **5000 ms**.
4. If `PhoneConnected`, the `Allow/Deny` card is sent to the phone.

The critical detail: **the browser panel does not send `X-PhoneBox-App`.** The Android/panel client sends `X-PhoneBox-Panel: 1` (see `www/main.js`). So when connecting from a browser:

```
info ApprovalStore: Claude Code permission prompt left to the computer:
      the phone has not been seen since the agent started
```

…and the approval card **never** appears. This is the root cause of "the popup doesn't show on the phone screen".

**Solution:** The proxy adds `X-PhoneBox-App: <version>` to every request. The agent treats the panel as a "connected phone", `PhoneLastSeen` is updated, and the approval card drops onto the screen:

```
info ApprovalStore: approval <id>: Run a command in <host> sent to the phone
info ApprovalStore: approval <id>: allow from the phone
```

The header value (`0.9.32`) must match the PhoneBox version; if the agent version changes, update `x_phonebox_app` in `config.json`.

## Why no token?

LAN mode (8766) uses HTTPS with a pinned self-signed certificate, which Safari rejects. So LAN mode is disabled (`"lan": {"enabled": false}`) and the proxy targets the local port (8765). The local port does not require a token — it only validates Host/Origin. The proxy defeats that validation by rewriting them. The token is **deliberately skipped** for security-simplicity (LAN-only use assumption).

## Media filter (optional)

PhoneBox sends the Windows media session (`MediaSnapshot`) in the SSE state frame's `media` field and in the `GET /api/media` response. `MediaSnapshot` carries:

```
app, title, artist, album, playing, posMs, durMs, artId, canSeek, playbackRate
```

This session covers **Spotify as much as YouTube, Netflix, Twitch and VLC** — because the Windows media session also sees video played in a browser. That's why the "Now playing" widget on the iPhone updates when you open a video.

The filter looks at the `app`/`title`/`artist` fields of the `media` object:

1. `app` contains an `allowApps` entry → **kept** (allow wins; "YouTube Music" passes despite "youtube" in `blockKeywords`).
2. A `blockKeywords` word appears → **blocked** (`media = null`).
3. `allowApps` is set and nothing matched → **blocked** (default deny).
4. Both lists empty → **untouched**.

The proxy applies it in two places:

- **SSE state frame** (`/api/stream`): the event stream is split on `\n\n`, only the `data:` line of `event: state` frames is parsed and the `media` field emptied; other events (`event`, `work`, `spectrum`) are untouched.
- **Media JSON responses** (`/api/media`, `/api/media/{action}`): the body is buffered, the `media` field filtered, and re-serialized only if something changed.

`/api/art` (album artwork) is not filtered; the phone does not request it when `media` is empty.

## All together

```
iPhone Safari ──HTTP──▶ proxy (0.0.0.0:8766) ──HTTP(rewrite)──▶ PhoneBoxAgent (127.0.0.1:8765)
                          │  Host = 127.0.0.1:8765
                          │  Origin = http://127.0.0.1:8765
                          │  X-PhoneBox-App = 0.9.32   ← triggers approval cards
                          └  (SSE + WS relayed the same way)
```

Three layers — **Host/Origin rewrite**, **`X-PhoneBox-App` injection**, **PWA** — together make the iPhone a fully functional PhoneBox client.
