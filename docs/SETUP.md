# Kurulum (Setup)

Bu belge, `phonebox-ios-bridge`'i sıfırdan kurup iPhone'da çalışır hale getirmenin adım adım yolunu anlatır.

## Ön koşullar

1. **PhoneBoxAgent kurulu ve çalışıyor** — `http://127.0.0.1:8765` adresine tarayıcıdan erişilebilir olmalı.
2. **Python 3.8+** — kurulu ve `PATH`'te (`python --version` çalışmalı).
3. **iPhone** — PC ile aynı Wi‑Fi ağında.

## 1. Dosyaları al

Projeyi bir klasöre klonla/kopyala (ör. `C:\phonebox-ios-bridge`).

## 2. Yapılandırma

```bash
cd proxy
cp config.example.json config.json    # Linux/macOS
#   Windows: copy config.example.json config.json
```

`config.json` içeriği:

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

> **`x_phonebox_app`** değeri, PhoneBox ajanının sürümüyle eşleşmeli. Farklıysa izin kartları telefona düşmeyebilir. Ajan sürümünü `http://127.0.0.1:8765/` adresinde veya `agent.log` dosyasında görürsün (`PhoneBox agent X.Y.Z ready`).
>
> **`mediaFilter`** (isteğe bağlı) video kaynaklarını (YouTube, Netflix, Twitch vb.) engelleyip yalnızca müzik uygulamalarının "şimdi çalıyor" bilgisini geçirir. Kapatmak için `enabled` değerini `false` yap. Ayrıntı: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md).

## 3. Bağımlılıkları kur

```bash
python -m pip install -r requirements.txt
```

Yalnızca `aiohttp` kurulur. Ayrıca `websockets` gerekmez.

## 4. Proxy'yi başlat

```bash
python proxy.py 8766
```

Başarılı başlangıçta şu satırlar görünür:

```
[PhoneBox proxy] dinleniyor: 0.0.0.0:8766 -> http://127.0.0.1:8765  (TOKEN KONTROLÜ YOK)
[PhoneBox proxy] Ayarlar: http://<PC-IP>:8766/
[PhoneBox proxy] Panel:   http://<PC-IP>:8766/panel/
```

## 5. PC'nin IP adresini öğren

```powershell
ipconfig
```

`IPv4 Address` değerini not et (ör. `192.168.1.42`).

## 6. Güvenlik duvarı kuralı (gerekirse)

Proxy'ye LAN'dan erişilemiyorsa Windows güvenlik duvarı engelliyor olabilir. **Yönetici** PowerShell'de:

```powershell
New-NetFirewallRule -DisplayName "phonebox-ios-bridge" -Direction Inbound -Protocol TCP -LocalPort 8766 -Action Allow
```

## 7. iPhone'da bağlan

1. Safari'yi aç.
2. `http://192.168.1.42:8766/` adresine git.
3. **Share (Paylaş) → Add to Home Screen (Ana Ekrana Ekle)**.
4. Ana ekrandaki ikona dokun.

> `/` ayarlar görünümü, `/panel/` telefon paneli. Sağ üstteki düğme ile geçiş yap.

## 8. Claude Code izinleri (isteğe bağlı ama önerilir)

PhoneBox ajanının Claude Code izinlerini telefona yönlendirmesi için ajanın kendi "hook kurulumu" özelliğini kullanın (PhoneBox'ın resmî rehberindeki adımlar). Bu proje, hook'un kendisini değil; hook'un ürettiği izin isteklerinin **telefon ekranında** gösterilmesini sağlayan proxy katmanını sunar.

Özetle akış:
1. PhoneBox hook'u, Claude Code `PermissionRequest`'ini `POST /api/hooks/claude/permission`'a gönderir.
2. Ajan, `X-PhoneBox-App` header'ı sayesinde tarayıcı panelini "bağlı telefon" sayar.
3. `Allow/Deny` kartı iPhone ekranına düşer.

## Otomatik kurulum

Windows'ta her şeyi tek komutla yapmak için:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

Bu betik Python kontrolü, bağımlılık kurulumu, config üretimi, güvenlik duvarı kuralı, arka planda başlatma ve oturum açılışı kısayolu işlemlerini sırayla yapar ve sonunda URL'yi gösterir.
