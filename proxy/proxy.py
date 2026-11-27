#!/usr/bin/env python3
"""
phonebox-ios-bridge — PhoneBox ajanını iPhone'da tam ekran PWA olarak çalıştıran proxy.

PhoneBoxAgent 127.0.0.1:8765'e sabitlenmiştir (Kestrel UseKestrel() yüzünden --urls ve
ASPNETCORE_URLS yok sayılır). Yerel port TOKEN İSTEMEZ; yalnızca şunları denetler:

  - Host header'ı  -> "127.0.0.1" veya "localhost" olmalı
  - Origin header'ı -> boş veya "http://127.0.0.1:8765" / "http://localhost:8765" olmalı

Bu proxy LAN üzerinden (0.0.0.0) dinler, gelen isteği 127.0.0.1:8765'e iletir ve
Host + Origin header'larını ajanın kabul ettiği değere yeniden yazar. TOKEN DOĞRULAMASI YAPMAZ.

Ayrıca "X-PhoneBox-App" header'ını enjekte eder. Bu header, ajanın istemciyi "bağlı telefon"
saymasını sağlar; böylece Claude Code izin kartları (Allow/Deny) tarayıcı panelinde görünür.
Projenin en özgün kısmı budur — ayrıntı için docs/HOW-IT-WORKS.md'ye bakın.

Desteklenenler:
  - HTTP       (normal istekler)
  - SSE        (text/event-stream -> /api/stream)  -> akış olarak iletilir
  - WebSocket  (Upgrade -> /api/trackpad)          -> çift yönlü relay

PWA: HTML yanıtlarına manifest + apple meta etiketleri ve "Ayarlar <-> Panel" geçiş düğmesi
enjekte edilir. /manifest.json (pwa/manifest.json dosyasından) ve /icon-*.png uçları sunulur.
İkonlar önce pwa/icons/ altındaki statik dosyalardan okunur; dosya yoksa saf Python ile üretilir.

Medya filtresi (isteğe bağlı): `mediaFilter.enabled` açıksa, SSE state frame'indeki ve /api/media
yanıtlarındaki `media` alanı filtrelenir; yalnızca müzik uygulamalarının "şimdi çalıyor" bilgisi
telefona geçer, video kaynakları (YouTube/Netflix/Twitch vb.) engellenir.

Görünümler:
    /           -> Ayarlar sayfası (settings.html)
    /panel/     -> Panel / telefon görünümü (www/index.html)

GÜVENLİK UYARISI: Bu proxy, yerel portun (komut çalıştırma, kilit, kısayol vb. dahil) tüm
erişimini LAN'a DOĞRULAMASIZ açar. Yalnızca güvenilen ev ağında kullanın.

Kullanım:
    python proxy.py [port]      # port belirtilmezse proxy/config.json veya varsayılan 8766
"""

import asyncio
import json
import struct
import sys
import zlib
from pathlib import Path

from aiohttp import (
    ClientConnectorError,
    ClientSession,
    ClientTimeout,
    ServerDisconnectedError,
    WSMsgType,
    web,
)

# ---------------------------------------------------------------- yollar & varsayılanlar
BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
PWA_DIR = PROJECT_DIR / "pwa"
ICONS_DIR = PWA_DIR / "icons"
CONFIG_FILE = BASE_DIR / "config.json"

DEFAULTS = {
    "port": 8766,
    "target": "http://127.0.0.1:8765",
    "host_header": "127.0.0.1:8765",
    "origin_header": "http://127.0.0.1:8765",
    "x_phonebox_app": "0.9.32",
    # Medya filtresi: yalnızca müzik uygulamalarının "şimdi çalıyor" bilgisi telefona geçer.
    # Ayrıntılar için MediaFilter sınıfına ve docs/HOW-IT-WORKS.md'ye bakın.
    "mediaFilter": {
        "enabled": False,
        "blockKeywords": ["youtube", "video", "netflix", "twitch"],
        "allowApps": ["spotify", "youtube music", "apple music"],
    },
}

ACCENT = "#0f9d8a"  # PhoneBox tema rengi (theme-color + ikon fallback)

HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailer", "transfer-encoding", "upgrade",
}


# ---------------------------------------------------------------- yapılandırma
def load_config() -> dict:
    cfg = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            cfg.update({k: v for k, v in data.items() if k in DEFAULTS})
        except Exception as exc:  # bozuk config -> varsayılanlarla devam
            print(f"[PhoneBox proxy] uyarı: config.json okunamadı ({exc}); varsayılanlar kullanılıyor", flush=True)
    return cfg


CONFIG = load_config()
TARGET = CONFIG["target"]
HOST_HDR = CONFIG["host_header"]
ORIGIN_HDR = CONFIG["origin_header"]
# Ajan yalnızca "X-PhoneBox-App" header'lı istemcileri "bağlı telefon" sayar ve izin kartlarını
# (Allow/Deny) sadece onlara gösterir. Tarayıcı paneli bu header yerine "X-PhoneBox-Panel"
# gönderdiği için izin kartları hiç çıkmıyordu. Proxy bunu ekleyince ajan paneli telefon sayar.
APP_HDR = CONFIG["x_phonebox_app"]


# ---------------------------------------------------------------- PWA ikonları
def _solid_png(size: int, rgb: tuple[int, int, int]) -> bytes:
    """Tek renk kare PNG üretir (statik ikon yoksa fallback olarak kullanılır)."""
    r, g, b = rgb
    row = b"\x00" + bytes((r, g, b)) * size
    raw = row * size

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def _accent_rgb() -> tuple[int, int, int]:
    h = ACCENT.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _load_icon(size: int, filename: str) -> bytes:
    """Önce pwa/icons/<filename> statik dosyasını döndürür; yoksa dinamik üretir."""
    path = ICONS_DIR / filename
    if path.is_file():
        return path.read_bytes()
    return _solid_png(size, _accent_rgb())


ICON_192 = _load_icon(192, "icon-192.png")
ICON_512 = _load_icon(512, "icon-512.png")
ICON_180 = _load_icon(180, "apple-touch-icon.png")


def load_manifest() -> dict:
    """pwa/manifest.json dosyasını okur; yoksa gömülü fallback'i kullanır."""
    path = PWA_DIR / "manifest.json"
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[PhoneBox proxy] uyarı: manifest.json okunamadı ({exc}); fallback kullanılıyor", flush=True)
    return {
        "name": "PhoneBox",
        "short_name": "PhoneBox",
        "description": "PhoneBox masaüstü ajanı",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "any",
        "background_color": "#0f172a",
        "theme_color": ACCENT,
        "icons": [
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }


MANIFEST = load_manifest()


# ---------------------------------------------------------------- HTML enjeksiyonu
INJECT = r"""
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="PhoneBox">
<meta name="theme-color" content="__ACCENT__">
<link rel="manifest" href="/manifest.json">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<style>
html,body{min-height:100dvh;}
#pb-switch{
  position:fixed;top:calc(env(safe-area-inset-top,0px) + 10px);right:12px;z-index:2147483647;
  display:flex;align-items:center;gap:7px;padding:0 14px;min-height:44px;border-radius:22px;
  background:rgba(15,23,42,.82);color:#fff;border:1px solid rgba(255,255,255,.22);
  font:600 13px/1 system-ui,-apple-system,sans-serif;cursor:pointer;
  -webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);
  box-shadow:0 2px 12px rgba(0,0,0,.35);touch-action:manipulation;-webkit-tap-highlight-color:transparent;
}
#pb-switch:active{transform:scale(.96);}
#pb-switch svg{width:16px;height:16px;flex:none;}
</style>
<script>
(function(){
  if(window.__pbSwitch)return;window.__pbSwitch=true;
  var gear='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z"/></svg>';
  var phone='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="14" rx="2"/><path d="M12 17v4M8 21h8"/></svg>';
  function mount(){
    var isPanel=location.pathname.indexOf('/panel')===0;
    var b=document.createElement('button');
    b.id='pb-switch';b.type='button';
    b.innerHTML=(isPanel?gear:phone)+(isPanel?'Ayarlar':'Panel');
    b.setAttribute('aria-label',isPanel?'Ayarlar görünümüne geç':'Panel görünümüne geç');
    b.addEventListener('click',function(){location.href=isPanel?'/':'/panel/';});
    (document.body||document.documentElement).appendChild(b);
  }
  if(document.body)mount();else document.addEventListener('DOMContentLoaded',mount);
})();
</script>
""".replace("__ACCENT__", ACCENT)


def inject_html(body: bytes) -> bytes:
    text = body.decode("utf-8", "replace")
    if "</head>" in text:
        text = text.replace("</head>", INJECT + "</head>", 1)
    elif "<body" in text:
        text = text.replace("<body", INJECT + "<body", 1)
    else:
        text = INJECT + text
    return text.encode("utf-8")


def strip_token_query(request: web.Request) -> str:
    from urllib.parse import urlencode
    params = [(k, v) for k, v in request.query.items() if k != "token"]
    qs = urlencode(params)
    return request.path + (("?" + qs) if qs else "")


class MediaFilter:
    """Medya bilgisini filtreler: yalnızca müzik uygulamalarının "şimdi çalıyor" bilgisi telefona geçer.

    PhoneBox, SSE state frame'indeki `media` alanında (ve /api/media yanıtlarında) Windows medya
    oturumunu (MediaSnapshot) gönderir. Bu oturum Spotify kadar YouTube/Netflix/Twitch'i de içerir.
    Filtre, `app`/`title`/`artist` alanlarına bakarak video kaynaklarını engeller.

    Kural (yalnızca `enabled` ve media bir nesne iken):
      1. `app` bir allowApps girdisi içeriyorsa -> KORU (allow önceliklidir; bu sayede
         "YouTube Music", blockKeywords'teki "youtube"a rağmen geçer).
      2. blockKeywords'teki bir kelime app/title/artist içinde geçiyorsa -> ENGELLE (media = null).
      3. allowApps doluysa ve hiçbir şey eşleşmediyse -> ENGELLE (varsayılan red).
      4. İkisi de boşsa -> KORU.
    """

    def __init__(self, cfg: dict):
        mf = cfg.get("mediaFilter") or {}
        self.enabled = bool(mf.get("enabled", False))
        self.block_keywords = [str(k).strip().lower() for k in (mf.get("blockKeywords") or []) if str(k).strip()]
        self.allow_apps = [str(a).strip().lower() for a in (mf.get("allowApps") or []) if str(a).strip()]

    def active(self) -> bool:
        return self.enabled and bool(self.block_keywords or self.allow_apps)

    def _blocked(self, app: str, title: str, artist: str) -> bool:
        app = (app or "").lower()
        title = (title or "").lower()
        artist = (artist or "").lower()
        if self.allow_apps and any(a in app for a in self.allow_apps):
            return False  # allowlist eşleşmesi önceliklidir
        if any(k in app or k in title or k in artist for k in self.block_keywords):
            return True
        if self.allow_apps:
            return True  # allowlist varken eşleşmeyen her şey engellenir
        return False

    def apply(self, media):
        """MediaSnapshot nesnesini (dict) döndürür; engellenecekse None."""
        if not isinstance(media, dict):
            return media
        if self._blocked(media.get("app", ""), media.get("title", ""), media.get("artist", "")):
            return None
        return media

    def filter_json_bytes(self, body: bytes) -> bytes:
        """`media` alanı içeren bir JSON gövdesini (ör. GET /api/media) filtreler."""
        if not body:
            return body
        try:
            obj = json.loads(body)
        except Exception:
            return body
        if not (isinstance(obj, dict) and "media" in obj):
            return body
        filtered = self.apply(obj["media"])
        if filtered is obj["media"]:
            return body  # değişmedi -> orijinali döndür
        obj["media"] = filtered
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    def transform_event(self, raw: bytes) -> bytes:
        """SSE `event: state` bloğunu (media içeren) filtreler; diğer olaylara dokunmaz."""
        if not self.active():
            return raw
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw
        lines = text.split("\n")
        if not any(line.strip() == "event: state" for line in lines):
            return raw
        out = []
        for line in lines:
            if line.startswith("data:"):
                out.append("data: " + self._filter_json_str(line[5:].lstrip()))
            else:
                out.append(line)
        return "\n".join(out).encode("utf-8")

    def _filter_json_str(self, text: str) -> str:
        try:
            obj = json.loads(text)
        except Exception:
            return text
        if not (isinstance(obj, dict) and "media" in obj):
            return text
        filtered = self.apply(obj["media"])
        if filtered is obj["media"]:
            return text
        obj["media"] = filtered
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


class Proxy:
    def __init__(self):
        self.session: ClientSession | None = None
        self.media_filter = MediaFilter(CONFIG)

    async def start(self):
        self.session = ClientSession(
            auto_decompress=False,
            timeout=ClientTimeout(total=None, sock_read=None),
        )

    async def close(self):
        if self.session:
            await self.session.close()

    def _upstream_headers(self, request: web.Request) -> dict:
        headers = {
            k: v for k, v in request.headers.items()
            if k.lower() not in HOP_BY_HOP
               and k.lower() not in ("host", "origin", "content-length", "accept-encoding")
        }
        headers["Host"] = HOST_HDR
        headers["Origin"] = ORIGIN_HDR
        headers["Accept-Encoding"] = "identity"
        headers["X-PhoneBox-App"] = APP_HDR
        return headers

    def _gateway_error(self, reason: str) -> web.Response:
        return web.Response(
            text=f"502 Bad Gateway — PhoneBox ajanına ulaşılamadı.\n{reason}\n"
                 f"Hedef: {TARGET}\nAjan çalışıyor mu? (PhoneBoxAgent.exe)",
            status=502,
            content_type="text/plain; charset=utf-8",
        )

    async def forward_http(self, request: web.Request) -> web.StreamResponse:
        url = TARGET + strip_token_query(request)
        headers = self._upstream_headers(request)
        data = await request.read() if request.method in ("POST", "PUT", "PATCH", "DELETE") else None

        try:
            upstream = await self.session.request(request.method, url, headers=headers, data=data)
        except (ClientConnectorError, ServerDisconnectedError, asyncio.TimeoutError, OSError) as exc:
            return self._gateway_error(str(exc) or exc.__class__.__name__)

        try:
            ctype = upstream.headers.get("Content-Type", "")
            mime = ctype.split(";")[0].strip().lower()
            is_html = mime == "text/html"
            is_sse = mime == "text/event-stream"
            is_media_json = self.media_filter.active() and (
                request.path == "/api/media" or request.path.startswith("/api/media/")
            )

            if is_html:
                body = await upstream.read()
                body = inject_html(body)
                response = web.Response(body=body, status=upstream.status)
                response.headers["Content-Type"] = "text/html; charset=utf-8"
                response.headers["Cache-Control"] = "no-store"
                return response

            # Küçük JSON medya yanıtları (GET /api/media, POST /api/media/{action}): tamponla + filtrele.
            if is_media_json:
                body = await upstream.read()
                body = self.media_filter.filter_json_bytes(body)
                response = web.Response(body=body, status=upstream.status)
                for k, v in upstream.headers.items():
                    lk = k.lower()
                    if lk in HOP_BY_HOP or lk in ("content-length", "content-encoding"):
                        continue
                    response.headers[k] = v
                return response

            response = web.StreamResponse(status=upstream.status, reason=upstream.reason)
            for k, v in upstream.headers.items():
                lk = k.lower()
                if lk in HOP_BY_HOP or lk in ("content-length", "content-encoding"):
                    continue
                response.headers[k] = v
            await response.prepare(request)

            if is_sse and self.media_filter.active():
                # SSE'yi olay olay ayrıştırıp yalnızca `event: state` çerçevelerindeki media alanını filtrele.
                buf = bytearray()
                async for chunk in upstream.content.iter_any():
                    buf.extend(chunk)
                    while True:
                        idx = buf.find(b"\n\n")
                        if idx < 0:
                            break
                        raw = bytes(buf[:idx + 2])
                        del buf[:idx + 2]
                        await response.write(self.media_filter.transform_event(raw))
                if buf:
                    await response.write(self.media_filter.transform_event(bytes(buf)))
            else:
                async for chunk in upstream.content.iter_any():
                    await response.write(chunk)

            await response.write_eof()
            return response
        finally:
            upstream.release()

    async def forward_ws(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        headers = {"Host": HOST_HDR, "Origin": ORIGIN_HDR, "X-PhoneBox-App": APP_HDR}
        try:
            async with self.session.ws_connect(TARGET + request.path, headers=headers) as client_ws:
                async def upstream_to_client():
                    async for msg in client_ws:
                        if msg.type == WSMsgType.TEXT:
                            await ws.send_str(msg.data)
                        elif msg.type == WSMsgType.BINARY:
                            await ws.send_bytes(msg.data)
                        elif msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.ERROR):
                            break

                async def client_to_upstream():
                    async for msg in ws:
                        if msg.type == WSMsgType.TEXT:
                            await client_ws.send_str(msg.data)
                        elif msg.type == WSMsgType.BINARY:
                            await client_ws.send_bytes(msg.data)
                        elif msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.ERROR):
                            break

                await asyncio.gather(upstream_to_client(), client_to_upstream())
        except (ClientConnectorError, ServerDisconnectedError, asyncio.TimeoutError, OSError):
            await ws.close(code=1011, message=b"upstream unreachable")
        except Exception:
            pass
        return ws

    async def handle(self, request: web.Request) -> web.StreamResponse:
        if request.headers.get("Upgrade", "").lower() == "websocket":
            return await self.forward_ws(request)
        return await self.forward_http(request)


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else CONFIG["port"]
    proxy = Proxy()

    app = web.Application()
    app.router.add_get("/manifest.json",
                       lambda req: web.json_response(MANIFEST, headers={"Cache-Control": "no-cache"}))
    app.router.add_get("/icon-192.png", lambda req: web.Response(body=ICON_192, content_type="image/png"))
    app.router.add_get("/icon-512.png", lambda req: web.Response(body=ICON_512, content_type="image/png"))
    app.router.add_get("/apple-touch-icon.png", lambda req: web.Response(body=ICON_180, content_type="image/png"))
    app.router.add_route("*", "/{tail:.*}", proxy.handle)
    app.on_startup.append(lambda _app: proxy.start())
    app.on_cleanup.append(lambda _app: proxy.close())

    print(f"[PhoneBox proxy] dinleniyor: 0.0.0.0:{port} -> {TARGET}  (TOKEN KONTROLÜ YOK)", flush=True)
    print(f"[PhoneBox proxy] Ayarlar: http://<PC-IP>:{port}/", flush=True)
    print(f"[PhoneBox proxy] Panel:   http://<PC-IP>:{port}/panel/", flush=True)
    web.run_app(app, host="0.0.0.0", port=port, print=None)


if __name__ == "__main__":
    main()
