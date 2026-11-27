# Nasıl çalışır (How it works)

Bu belge, proxy'nin **neden** çalıştığını — yani PhoneBox'ın içindeki hangi mekanizmaları hedeflediğini — açıklar. Kodun ne yaptığını değil, o kodu doğru kılan ajan tarafındaki gerçeği anlatır.

## Sorun 1: Kestrel adresi sabitlemek

PhoneBoxAgent, `Program.cs` içinde `UseKestrel()` ile `127.0.0.1:8765` adresine sabitlenir. Bu yüzden:

- `ASPNETCORE_URLS` ortam değişkeni,
- `--urls` komut satırı parametresi

**ikisi de yok sayılır.** `agent.log` içinde şu uyarı görünür:

```
warn Kestrel: Overriding address(es) 'http://0.0.0.0:8765'. Binding to endpoints defined via IConfiguration and/or UseKestrel() instead.
```

Yani ajanı `0.0.0.0`'a bağlamaya çalışsanız bile loopback'e döner. LAN'dan doğrudan erişmenin yolu yoktur.

**Çözüm:** Ajanı olduğu yerde bırakırız; onun önüne, LAN'da (`0.0.0.0`) dinleyen ve istekleri loopback'e ileten bir ters proxy koyarız.

## Sorun 2: RequestGate — Host/Origin denetimi

Yerel port (8765) token istemez ama `RequestGate` şunları denetler:

- **`Host`** header'ı `127.0.0.1` veya `localhost` olmalı.
- **`Origin`** header'ı boş olmalı ya da `http://127.0.0.1:8765` / `http://localhost:8765` listesinde olmalı.

iPhone'dan gelen isteğin `Host`'u `192.168.1.42:8766`, `Origin`'i `http://192.168.1.42:8766` olur → ajan `403` döner.

Ayrıca `BrowserGuard`, `Sec-Fetch-Site` değerini de inceler.

**Çözüm:** Proxy, yukarı akışa giden istekte `Host` ve `Origin`'i ajanın beklediği değere yeniden yazar, `Accept-Encoding`'i `identity` yapıp yanıtı kendi bağlantısında taşır. Bu sayede ajan isteği "yerelden geliyor" sanır.

## Sorun 3: SSE ve WebSocket

Ajan iki canlı taşıma kullanır:

- **SSE** (`/api/stream`, `text/event-stream`) — ekran akışı / durum güncellemeleri.
- **WebSocket** (`/api/trackpad`) — dokunmatik/izleme dörtgeni komutları.

Basit bir HTTP proxy bu akışları kapatır (content-length'siz, ucu açık yanıtlar). Bu proxy:

- SSE yanıtını `iter_any()` ile parça parça iletir,
- WebSocket için `ws_connect` ile çift yönlü relay kurar.

## ⭐ Sorun 4 (ana buluş): İzin kartları — `X-PhoneBox-App`

PhoneBox'ta Claude Code izinleri şu zincirden geçer:

1. Claude Code `PermissionRequest` hook'u → `POST /api/hooks/claude/permission`.
2. `RequestGate`, gelen istekte **`X-PhoneBox-App`** header'ı varsa `ApprovalStore.PhoneLastSeen`'i günceller.
3. `ApprovalStore.AskAsync`, `PhoneConnected` (yani `PhoneLastSeen` son **5000 ms** içinde güncellenmiş) değilse **null** döner ve izin bilgisayarda kalır.
4. `PhoneConnected` ise `Allow/Deny` kartı telefona gönderilir.

Kritik detay: **tarayıcı paneli `X-PhoneBox-App` göndermez.** Android/panel istemcisi `X-PhoneBox-Panel: 1` gönderir (bkz. `www/main.js`). Dolayısıyla tarayıcıdan bağlanıldığında:

```
info ApprovalStore: Claude Code permission prompt left to the computer:
      the phone has not been seen since the agent started
```

…ve izin kartı **asla** ekrana gelmez. Bu, "telefon ekranına popup gelmiyor" sorununun kök nedenidir.

**Çözüm:** Proxy her isteğe `X-PhoneBox-App: <sürüm>` ekler. Ajan, paneli "bağlı telefon" sayar, `PhoneLastSeen` güncellenir ve izin kartı ekrana düşer:

```
info ApprovalStore: approval <id>: Run a command in <host> sent to the phone
info ApprovalStore: approval <id>: allow from the phone
```

Header değeri (`0.9.32`) PhoneBox sürümüyle eşleşmelidir; ajan sürümü değişirse `config.json`'daki `x_phonebox_app` güncellenir.

## Neden token'a gerek yok?

LAN modu (8766) HTTPS + sabitlenmiş self-signed sertifika kullanır ve Safari bu sertifikayı kabul etmez. Bu yüzden LAN modu devre dışı bırakılır (`"lan": {"enabled": false}`) ve proxy yerel portu (8765) hedefler. Yerel port token istemez — yalnızca Host/Origin denetler. Proxy bu denetimi yeniden yazarak aşar. Güvenlik amacıyla token **bilinçli olarak atlanır** (LAN içi kullanım varsayımı).

## Medya filtresi (isteğe bağlı)

PhoneBox, Windows'un medya oturumunu (`MediaSnapshot`) SSE state frame'inin `media` alanında ve `GET /api/media` yanıtında gönderir. `MediaSnapshot` şu alanları taşır:

```
app, title, artist, album, playing, posMs, durMs, artId, canSeek, playbackRate
```

Bu oturum **Spotify kadar YouTube, Netflix, Twitch ve VLC'yi de** kapsar — çünkü Windows medya oturumu tarayıcıda oynatılan videoyu da görür. iPhone'daki "Now playing" widget'ı bu yüzden bir video açtığınızda da güncellenir.

Filtre, `media` nesnesinin `app`/`title`/`artist` alanlarına bakar:

1. `app` bir `allowApps` girdisi içeriyorsa → **korunur** (allow önceliklidir; "YouTube Music" `blockKeywords`'teki "youtube"a rağmen geçer).
2. `blockKeywords`'teki bir kelime geçiyorsa → **engellenir** (`media = null`).
3. `allowApps` doluysa ve hiçbir şey eşleşmediyse → **engellenir** (varsayılan red).
4. İki liste de boşsa → **dokunulmaz**.

Proxy iki yerde uygular:

- **SSE state frame'i** (`/api/stream`): olay akışı `\n\n` ile ayrılır, yalnızca `event: state` çerçevelerindeki `data:` satırı ayrıştırılıp `media` alanı boşaltılır; diğer olaylara (`event`, `work`, `spectrum`) dokunulmaz.
- **Medya JSON yanıtları** (`/api/media`, `/api/media/{action}`): gövde tamponlanır, `media` alanı filtrelenir, yalnızca değişiklik olduysa yeniden serileştirilir.

`/api/art` (albüm kapağı) filtre edilmez; çünkü telefon, `media` boşsa kapağı zaten istemez.

## Bir arada

```
iPhone Safari ──HTTP──▶ proxy (0.0.0.0:8766) ──HTTP(rewrite)──▶ PhoneBoxAgent (127.0.0.1:8765)
                          │  Host = 127.0.0.1:8765
                          │  Origin = http://127.0.0.1:8765
                          │  X-PhoneBox-App = 0.9.32   ← izin kartlarını tetikler
                          └  (SSE + WS aynı yoldan relay)
```

Üç katman — **Host/Origin rewrite**, **`X-PhoneBox-App` enjeksiyonu**, **PWA** — birlikte iPhone'u tam işlevli bir PhoneBox istemcisi yapar.
