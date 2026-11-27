# phonebox-ios-bridge

> PhoneBox masaüstü ajanını iPhone'da **tam ekran PWA** olarak çalıştırmanın en kolay yolu.

[PhoneBox](https://github.com/ersinkoc/phonebox) açık kaynaklı bir masaüstü ajanıdır (Claude Code için telefon/uzak panel). Fakat ajanı `127.0.0.1:8765`'e sabitler ve **iOS için resmî bir istemci sunmaz** — resmî istemci Android'e özgüdür. Bu proje, ajanın kaynak koduna dokunmadan iPhone'u tam ekran bir PWA olarak bağlayan hafif bir Python ters proxy'sidir.

> ⚠️ **Bu resmî bir PhoneBox projesi değildir; topluluk katkısıdır.** PhoneBox'ın tüm hakları sahiplerine aittir. Kullanmadan önce [lisans ve sorumluluk](#lisans) bölümünü okuyun.

---

## Neden bu proje var?

PhoneBoxAgent üç şeyi zorlaştırır:

1. **Sadece `127.0.0.1:8765`'e bağlanır.** Kestrel `UseKestrel()` ile sabitlendiği için `--urls` ve `ASPNETCORE_URLS` yok sayılır — LAN'dan doğrudan erişilemez.
2. **Host/Origin header'larını denetler.** Yerel port `Host = 127.0.0.1/localhost` ve boş veya `http://127.0.0.1:8765` Origin ister; aksi takdirde `403` döner.
3. **İzin kartları telefon istemcisi bekler.** Claude Code `Allow/Deny` kartları yalnızca ajanın "bağlı telefon" saydığı istemcilere gönderilir — tarayıcı paneli bu koşulu sağlamaz.

Bu proxy üç parçayı birleştirerek sorunu çözer:

| Parça | Ne yapar |
|---|---|
| **Host/Origin rewrite** | Gelen isteği `127.0.0.1:8765`'e, header'ları ajanın kabul ettiği değere yeniden yazar → `403` sorunu ortadan kalkar. |
| **`X-PhoneBox-App` enjeksiyonu** | Ajanın paneli "bağlı telefon" saymasını sağlar → izin kartları iPhone'a düşer. |
| **PWA katmanı** | `manifest.json` + ikonlar + tam ekran meta etiketleri → "Add to Home Screen" ile gerçek bir uygulama gibi çalışır. |

Sonuç: `http://<PC-IP>:8766/` adresini Safari'de açıp ana ekrana eklersiniz; PhoneBox tam ekran çalışır ve Claude Code izinleri doğrudan telefon ekranına düşer.

---

## ⭐ Özgün kısım: `X-PhoneBox-App` enjeksiyonu

Bu projenin en önemli buluşu, **`X-PhoneBox-App` header'ının enjekte edilmesidir**.

PhoneBox'ın `RequestGate`'i yalnızca `X-PhoneBox-App` header'lı istekleri "bağlı telefon" sayar ve `PhoneLastSeen` damgasını günceller. `ApprovalStore` ise Claude Code izin kartını (`Allow/Deny`) yalnızca telefon **son 5 saniye içinde** görüldüyse telefon ekranına gönderir.

Tarayıcı paneli bu header yerine `X-PhoneBox-Panel: 1` gönderir. Dolayısıyla **tarayıcıdan bağlanınca ajan paneli asla telefon saymaz ve izin kartları hiç görünmez** — izinler bilgisayarda kalır.

Bu proxy, her isteğe `X-PhoneBox-App: <sürüm>` ekleyerek ajanı "bir telefon bağlı" diye ikna eder ve Claude Code izin onayları doğrudan iPhone ekranına düşer.

Ayrıntılı anlatım: [`docs/HOW-IT-WORKS.md`](docs/HOW-IT-WORKS.md)

---

## Özellikler

- 🔓 **Token atlamalı** (LAN içi kullanım; güvenlik ikinci planda)
- 🔁 **Host + Origin rewrite** — PhoneBox'ın `403` engeli aşılır
- 📱 **`X-PhoneBox-App` enjeksiyonu** — izin kartları telefona düşer
- 📡 **SSE** (`/api/stream`) ve **WebSocket** (`/api/trackpad`) relay
- 🎵 **Medya filtresi** (isteğe bağlı) — video kaynakları engellenir, yalnızca müzik uygulamalarının "şimdi çalıyor" bilgisi telefona geçer
- 🖼️ **PWA** — manifest + ikonlar + tam ekran + "Ayarlar ↔ Panel" geçiş düğmesi
- ⚙️ **Config odaklı** — port/hedef/header değerleri `proxy/config.json`'dan okunur
- 🧱 Statik PWA dosyaları (`pwa/`) + dinamik fallback

---

## Gereksinimler

- **Windows 10/11** (PhoneBox ajanının çalıştığı makine)
- **PhoneBoxAgent** kurulu ve çalışıyor (`http://127.0.0.1:8765`)
- **Python 3.8+** (yalnızca `aiohttp` gerekir)
- iPhone, PC ile aynı yerel ağda (Wi‑Fi)

---

## Kurulum

### Otomatik (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

Betik Python'u bulur, `aiohttp`'i kurar, `config.json`'ı oluşturur, güvenlik duvarı kuralı ekler, proxy'yi arka planda başlatır, oturum açılışına kısayol ekler ve son olarak iPhone'a yazılacak URL'yi gösterir.

### Elle

```bash
cd proxy
python -m pip install -r requirements.txt
copy config.example.json config.json   # Windows
#   veya: cp config.example.json config.json
python proxy.py 8766
```

---

## iPhone'da kullanım

1. iPhone'un PC ile aynı Wi‑Fi'de olduğundan emin ol.
2. Safari'de `http://<PC-IP>:8766/` adresini aç (PC'nin IP'sini `ipconfig` ile bul).
3. **Share → Add to Home Screen** ile ana ekrana ekle.
4. Ana ekrandaki ikona dokun → PhoneBox tam ekran açılır.

> Görünümler: `/` = Ayarlar, `/panel/` = telefon paneli. Sağ üstteki düğme ile geçiş yapılır.

---

## Yapılandırma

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

| Anahtar | Açıklama |
|---|---|
| `port` | Proxy'nin LAN'da dinleyeceği port |
| `target` | PhoneBox ajanının adresi (genelde değişmez) |
| `host_header` | Yukarı akışa yazılan `Host` |
| `origin_header` | Yukarı akışa yazılan `Origin` |
| `x_phonebox_app` | Ajanın "telefon" sayması için enjekte edilen değer (PhoneBox sürümüyle eşleşmeli) |
| `mediaFilter.enabled` | Medya filtresini aç/kapat |
| `mediaFilter.blockKeywords` | `app`/`title`/`artist` içinde geçerse medyayı engelleyen kelimeler |
| `mediaFilter.allowApps` | Geçmesine izin verilen uygulama adları (allowlist) |

> `config.json` git'e eklenmez (`.gitignore`). Gerçek IP/token değerlerini asla commit etme.

### Medya filtresi nasıl çalışır?

PhoneBox, Windows'un medya oturumunu (`app`, `title`, `artist` …) SSE state frame'i ve `/api/media` üzerinden gönderir — bu, Spotify kadar YouTube, Netflix ve Twitch'i de kapsar. Filtre, yalnızca müzik uygulamalarının bilgisinin telefona düşmesini sağlar:

1. `app` bir `allowApps` girdisi içeriyorsa → **geçer** (allow önceliklidir; "YouTube Music", `blockKeywords`'teki "youtube"a rağmen geçer).
2. `blockKeywords`'teki bir kelime `app`/`title`/`artist` içinde geçiyorsa → **engellenir** (`media` boşaltılır).
3. `allowApps` doluysa ve hiçbir şey eşleşmediyse → **engellenir** (varsayılan red).
4. Her iki liste de boşsa → **geçer**.

Kapatmak için `mediaFilter.enabled` değerini `false` yap.

---

## Proje yapısı

```
phonebox-ios-bridge/
├── README.md / README.en.md
├── LICENSE                      # MIT
├── .gitignore
├── proxy/
│   ├── proxy.py                 # Ters proxy (ana dosya)
│   ├── config.example.json      # Örnek yapılandırma
│   └── requirements.txt         # aiohttp
├── pwa/
│   ├── manifest.json            # PWA manifest
│   └── icons/                   # Statik PNG ikonlar (fallback dinamik üretim)
├── scripts/
│   ├── install.ps1              # Tek adımda kurulum
│   └── start-background.ps1     # Arka planda başlat
└── docs/
    ├── SETUP.md
    ├── HOW-IT-WORKS.md
    └── TROUBLESHOOTING.md
```

---

## Sorun giderme

Yaygın hatalar ve çözümleri: [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md)

Kısa özet:
- **`403 Forbidden`** → proxy üzerinden gidildiğinden emin ol (doğrudan `8765`'e değil, `8766`'ya).
- **`502 Bad Gateway` / "Empty reply"** → PhoneBoxAgent çalışmıyor.
- **PWA ana ekranda token istiyor** → ana ekran kısayolunu sil, tarayıcıdan yeniden ekle (proxy token'ı atlar).
- **İzin kartları telefona düşmüyor** → PhoneBox ayarlarında `phoneApprovals` açık mı, ajan sürümü `x_phonebox_app` ile eşleşiyor mu kontrol et.

---

## Güvenlik

Bu proxy, PhoneBox'ın yerel portunu **doğrulamasız** olarak LAN'a açar. Yalnızca güvendiğin ev ağında kullan. Kimlik doğrulama, TLS veya kısıtlama **yoktur**.

---

## Lisans

MIT. Ayrıntılar için [`LICENSE`](LICENSE).

PhoneBox bağımsız bir projedir: [github.com/ersinkoc/phonebox](https://github.com/ersinkoc/phonebox). Bu proje PhoneBox'ı yalnızca kullanır, onun bir parçası değildir ve PhoneBox sahipleri tarafından desteklenmez.
