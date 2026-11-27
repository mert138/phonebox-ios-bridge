# Troubleshooting

Common errors and their fixes.

---

## `403 Forbidden`

**Cause:** You're going directly to port `8765` (the agent), or the Host/Origin rewrite isn't working even though you're going through the proxy.

**Fix:**
- On the iPhone, use `http://<PC-IP>:8766/` (8766, not 8765).
- Check that `host_header` and `origin_header` in `proxy/config.json` are correct.
- Restart the proxy.

---

## `502 Bad Gateway` / "Empty reply from server"

**Cause:** The proxy is running but can't reach the PhoneBox agent — i.e. `PhoneBoxAgent.exe` isn't running.

**Fix:**
- Start the PhoneBox agent.
- On the PC, open `http://127.0.0.1:8765/` in a browser; if it opens, the agent is running.
- Check that `target` is correct (default `http://127.0.0.1:8765`).

---

## PWA asks for a token when opened from the home screen

**Cause:** The home-screen shortcut may point to an old, token-bearing LAN URL (8766 HTTPS). iOS PWA doesn't share Safari's cookie jar and the old shortcut expects a token.

**Fix:**
- **Delete** the home-screen shortcut.
- Re-open `http://<PC-IP>:8766/` in Safari (token-less).
- **Add to Home Screen** again.

> No token is needed because this proxy bypasses the token.

---

## Approval cards (Allow/Deny) don't reach the phone

**Causes (check in order):**

1. **`x_phonebox_app` version mismatch.** The version the proxy injects must match the agent version. Get the agent version from the `PhoneBox agent X.Y.Z ready` line in `agent.log` and set `x_phonebox_app` in `config.json` accordingly.

2. **`phoneApprovals` is off.** In PhoneBox settings, "ask Claude Code approvals on the phone" (`phoneApprovals`) must be on.

3. **The Claude Code hook isn't installed.** Make sure you completed PhoneBox's own hook-installation step (the hook that routes the permission request to `POST /api/hooks/claude/permission`).

4. **Claude Code is in `bypassPermissions` mode.** This mode auto-approves everything and never asks. Switch to `default` mode with `/permissions`.

5. **Check `agent.log`.** Look for these lines:
   - `permission prompt left to the computer: the phone has not been seen` → the header isn't being injected (see item 1).
   - `sent to the phone` → the card is being sent; check the screen.

---

## Proxy won't start / "Address already in use"

**Cause:** Port 8766 is already in use (an old proxy instance may be running).

**Fix:**
```powershell
netstat -ano | findstr :8766
taskkill /PID <PID> /F
```
or change `port` in `config.json`.

---

## iPhone can't connect / page doesn't load

**Causes:**
- The iPhone is not on the same Wi‑Fi as the PC.
- The Windows firewall blocks 8766.
- The wrong IP was entered.

**Fix:**
- Find the PC's `IPv4 Address` with `ipconfig` and make sure it's correct.
- In an administrator PowerShell, add the firewall rule:
  ```powershell
  New-NetFirewallRule -DisplayName "phonebox-ios-bridge" -Direction Inbound -Protocol TCP -LocalPort 8766 -Action Allow
  ```

---

## "ModuleNotFoundError: No module named 'aiohttp'"

**Fix:**
```bash
python -m pip install -r requirements.txt
```

---

## Agent version changed, it stopped working

After a PhoneBox update, `x_phonebox_app` may be stale. Match the value in `config.json` to the new version and restart the proxy.

---

## Media info doesn't show on the phone

**Cause:** The media filter may be accidentally blocking a music app.

**Fix:**
- Add the app's name to `mediaFilter.allowApps` in `config.json` (e.g. `"deezer"`, `"tidal"`).
- Get the app name from `agent.log` or the "Now playing" area in the PhoneBox panel.
- To turn the filter off entirely, set `mediaFilter.enabled` to `false` and restart the proxy.
