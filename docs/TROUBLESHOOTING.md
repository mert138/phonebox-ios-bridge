# Sorun giderme (Troubleshooting)

Yaygın hatalar ve çözümleri.

---

## `403 Forbidden`

**Neden:** Doğrudan `8765` portuna (ajan) gidiyorsun ya da proxy üzerinden gitmene rağmen Host/Origin rewrite çalışmıyor.

**Çözüm:**
- iPhone'da `http://<PC-IP>:8766/` adresini kullan (8766, 8765 değil).
- `proxy/config.json` içindeki `host_header` ve `origin_header` değerlerinin doğru olduğunu kontrol et.
- Proxy'yi yeniden başlat.

---

## `502 Bad Gateway` / "Empty reply from server"

**Neden:** Proxy çalışıyor ama PhoneBox ajanına ulaşamıyor — yani `PhoneBoxAgent.exe` çalışmıyor.

**Çözüm:**
- PhoneBox ajanını başlat.
- PC'de `http://127.0.0.1:8765/` adresine tarayıcıdan bak; açılıyorsa ajan çalışıyor demektir.
- `target` değerinin doğru olduğunu kontrol et (varsayılan `http://127.0.0.1:8765`).

---

## PWA ana ekrandan açılınca token istiyor

**Neden:** Ana ekran kısayolu eski, token'lı LAN URL'sine (8766 HTTPS) işaret ediyor olabilir. iOS PWA, Safari'nin çerez havuzunu paylaşmaz ve eski kısayol token bekler.

**Çözüm:**
- Ana ekrandaki kısayolu **sil**.
- Safari'de `http://<PC-IP>:8766/` adresini yeniden aç (token'sız).
- Tekrar **Add to Home Screen** yap.

> Bu proxy token'ı atladığı için token girilmesi gerekmez.

---

## İzin kartları (Allow/Deny) telefona düşmüyor

**Nedenler (sırayla kontrol et):**

1. **`x_phonebox_app` sürüm uyuşmazlığı.** Proxy'nin enjekte ettiği sürüm ajan sürümüyle aynı olmalı. Ajan sürümünü `agent.log`'daki `PhoneBox agent X.Y.Z ready` satırından öğren ve `config.json`'daki `x_phonebox_app`'i buna eşitle.

2. **`phoneApprovals` kapalı.** PhoneBox ayarlarında Claude Code onaylarının telefonda sorulması (`phoneApprovals`) açık olmalı.

3. **Claude Code hook'u kurulu değil.** PhoneBox'ın kendi hook kurulum adımını (izin isteğini `POST /api/hooks/claude/permission`'a yönlendiren kanca) tamamladığından emin ol.

4. **Claude Code `bypassPermissions` modunda.** Bu mod tüm izinleri otomatik onaylar, hiç soru sormaz. `/permissions` ile `default` moda geç.

5. **`agent.log` kontrolü.** Şu satırları ara:
   - `permission prompt left to the computer: the phone has not been seen` → header enjekte edilmiyor (1. maddeye bak).
   - `sent to the phone` → kart gönderiliyor, ekranı kontrol et.

---

## Proxy başlamıyor / "Address already in use"

**Neden:** 8766 portu zaten kullanılıyor (eski bir proxy örneği çalışıyor olabilir).

**Çözüm:**
```powershell
netstat -ano | findstr :8766
taskkill /PID <PID> /F
```
veya `config.json`'daki `port` değerini değiştir.

---

## iPhone bağlanamıyor / sayfa açılmıyor

**Nedenler:**
- iPhone, PC ile aynı Wi‑Fi'de değil.
- Windows güvenlik duvarı 8766'yı engelliyor.
- Yanlış IP yazıldı.

**Çözüm:**
- `ipconfig` ile PC'nin `IPv4 Address`'ini öğren ve doğru yazdığından emin ol.
- Yönetici PowerShell'de güvenlik duvarı kuralı ekle:
  ```powershell
  New-NetFirewallRule -DisplayName "phonebox-ios-bridge" -Direction Inbound -Protocol TCP -LocalPort 8766 -Action Allow
  ```

---

## "ModuleNotFoundError: No module named 'aiohttp'"

**Çözüm:**
```bash
python -m pip install -r requirements.txt
```

---

## Ajan sürümü değişti, artık çalışmıyor

PhoneBox güncellendikten sonra `x_phonebox_app` değeri eski kalabilir. `config.json`'daki değeri yeni sürümle eşle, proxy'yi yeniden başlat.

---

## Medya bilgisi telefonda görünmüyor

**Neden:** Medya filtresi bir müzik uygulamasını yanlışlıkla engelliyor olabilir.

**Çözüm:**
- `config.json` içindeki `mediaFilter.allowApps` listesine uygulamanın adını ekle (ör. `"deezer"`, `"tidal"`).
- Uygulama adını `agent.log` veya PhoneBox panelindeki "Now playing" alanından öğren.
- Filtreyi tamamen kapatmak için `mediaFilter.enabled` değerini `false` yap ve proxy'yi yeniden başlat.
