# Devir notu — yeni sohbet için (7 Aralık 2026 akşamı)

Bu dosya, uzayan önceki sohbetin özetidir. Kalıcı kurallar `CLAUDE.md` dosyasında. Burada güncel durum, bugün öğrenilenler ve açık işler var. Kullanıcıyla **her zaman Türkçe** konuş.

## Kullanıcının kesin istekleri (bugün söylendi)
- **Mevcut/yayınlanmış videolara dokunma.** Değişiklikler sadece bundan sonraki videolar için. İstisna: kullanıcı açıkça isterse (bugün Tarık 1/2'yi yeniden yazdırdı, Alparslan'ı yeniden kurdurdu).
- Onaylanan videolar **kendi saatinde** yayınlanır (12:00 / 20:00). Kullanıcı "şimdi yayınla" derse hemen.
- Günde **2 seri**: 12:00'de bir seri, 20:00'de bir seri; serinin bütün bölümleri birlikte, **1. bölümden başlayarak**.
- **Bütçe:** Gemini bakiyesi **31 Aralık'a kadar** yetmeli. 2K model pahalı bulundu, ucuz modele dönüldü. Yeni ücretli servis önerme.
- **Anlatım:** Ana soru, somut açılış, 2–3 cümle bağlam, neden→karar→karşılık→sonuç zinciri. "Geçen bölümde" yok, zorunlu nasihat yok, sonraki bölüm duyurulmaz. Araştırma: `data/arastirma_2026-12.md`.
- **Vurgu** (referans: @manayi_harfi Said Nursi Reels'i):
  - Ölçülü olmalı; "gereksiz vurgudan uzak dur".
  - Sahne başına 0–2 altın kelime, büyük manşet en fazla 3 sahnede (`prompts/manset.md`).
  - **Seste vurgu:** altın kelimeler BÜYÜK harfle seslendirilir, dönüm noktasında "..." durağı, ElevenLabs stability 0.0 (kullanıcının seçimi: "vurgulu + canlı").
- **Müzik:**
  - Kullanıcının kendi şarkıları; İngilizce sözlü ya da yabancı katalog müziği yok. Gülpembe kütüphaneden çıkarıldı.
  - Seride duyguya göre yükselen müzik istendi. Örnek Alparslan: 1. bölüm hüzünlü (Ercan Irmak – Demedim Mi), 2. gerilimli (Zahid Bizi Ta'n Eyleme, 63. sn), 3. zafer (Diriliş Ertuğrul Jenerik, 39. sn).
  - Bu "yükselen müzik" kuralı henüz otomatik değil; elle yapıldı → **yapılacak işler** listesinde.
- (r.a.) seste okunmaz; "Hz." → "Hazreti".

## Bugün yaşanan sorunlar ve dersler (tekrarlama!)
1. **Yanlış video yayınlandı:** Alparslan 1/3, Hz. Ömer'in eski dosyasıyla çıktı. Sebep: iki seri aynı `runs/<tarih>/slot2` klasörünü paylaştı.
   - Düzeltme: `local_video()` artık SADECE öğenin kendi asset'ini (`{id}__yayin.mp4`) kullanır.
2. **Yarım video yayınlandı** (69 sn ve 14 sn). Sebep: yükleme kopyası hazırlanırken işlem durduruldu ve yarım dosya yeniden kullanıldı.
   - Düzeltme: `_ig_copy` geçici dosyaya yazıp süreyi doğruluyor.
   - `_publish_item` yüklemeden önce süreyi `checks.duration` ile karşılaştırıyor.
   - **Yayın yapan bir işlemi yarıda öldürme.**
3. **Instagram yükleme sunucusu** (rupload) bu akşam çok dengesizdi. Sadece ~30 sn'den kısa süren yüklemeler geçti.
   - Kopyalar küçültüldü: hedef 6 / 4,5 / 3,5 MB, 3 kademe.
   - Gün içinde normale dönerse `publish/instagram.py` → `target_mb` tekrar büyütülebilir (kalite için).
4. **Eski kodlu bulut işi yeni kodu geri aldı** (iki kez).
   - Düzeltme: `tools/veri_esitle.py` artık `reset --soft` yapmıyor (`--autostash` rebase).
   - İş akışının kayıt adımı en güncel eşitleme aracını çekiyor.
   - Kod değiştirdikten sonra `git show origin/main:<dosya>` ile doğrula.
5. **Veri birleştirme "yayınlandı"yı her zaman üstün tutuyordu.** Silinen gönderiyi yeniden kuyruğa almak için öğeye `reset_at` yaz; bu artık birleştirmeyi geçiyor.
6. **Telegram botu** Mac uykusundan sonra takılıyordu.
   - Zaman aşımı 70 sn yapıldı.
   - Bekçi eklendi: 3 dk ulaşamazsa çıkar, launchd yeniden başlatır.
7. **GitHub zamanlayıcısı güvenilmez.** Yayın saatlerinde Mac'teki yedek tetikleyiciye (`com.huzurnotlar.bulutyedek`, saatte bir) güveniliyor. Kritik yayınlarda saatinde elle tetiklemek gerekebilir.
9. **Aynı video tekrar tekrar üretildi (8 Ara gece, Yavuz 3 kez, kullanıcı: "bir daha kesinlikle istemiyorum"):**
   - Sebep: bulut işi kayıt adımında "Committer identity unknown" hatasıyla kuyruğu kaydedemedi. Ayrıca kuyrukta bekleyen iş, tetiklendiği andaki eski kopyayı kullandı. Her saatlik çalışma videoyu "yok" sanıp yeniden üretti ve yeni önizleme gönderdi. Kullanıcının 23:52'deki onayı "bulunamadı" sayıldı.
   - Kalıcı koruma (`huzur.py` → `uretim_*`, `data/uretim.json`):
     - Her video kendiliğinden en fazla **2 kez** denenir. Sonra Telegram'a bir kez "elle bakılmalı" uyarısı gider ve durur.
     - `uretiliyor_at` kilidi (3 saat) bulut ve Mac'in aynı anda üretmesini engeller. Kilit hemen depoya gönderilir.
     - Video asset'i varsa yeniden üretilmez. Kayıt `{id}_kayit.json` asset'inden onarılır; onaylı/yayınlı kayıt "held" olarak geri gelir.
     - Bir öğeye ikinci önizleme sadece kullanıcı "yeniden yap" ya da "müziği değiştir" derse gider.
     - İş akışı `ref: main` ile en güncel kopyayı çeker. `veri_esitle` her git çağrısında kimlik verir.
   - Elle yeniden üretim (`redo`) sayaca takılmaz ama kilide uyar.
8. **Paralel yayın riski:** Bulut ve Mac aynı anda yayınlarsa çift gönderi olur. Mac'ten yayınlarken buluttaki işi o seri için bekletmek gerekir: `retry_after`.

## Şu anki durum (7 Ara ~20:00)
- **Alparslan ve Malazgirt:** üçü de yayında (7 Ara 19:55–20:1x): 1/3 https://www.instagram.com/reel/Dgp5285PNS8/ · 2/3 https://www.instagram.com/reel/Dgp8pbUBMKP/ · 3/3 https://www.instagram.com/reel/Dgp8y6rB66l/ (yükselen müzik: hüzün → gerilim → zafer).
- **8 Aralık:**
  - 12:00 Mus'ab bin Umeyr 1/2–2/2: onaylı (müzik: 1. bölüm الناس للناس, 2. bölüm Onbeşliler).
  - 20:00 Selahaddin 1/3–3/3: onaylı. Kullanıcı Selahaddin'i "pek sevmedi" ama yarın yayınlanmasını istedi.
- **9 Aralık:** Yavuz (2 bölüm, 12:00) ve Abdullah bin Huzâfe (2 bölüm, 20:00) bulutta üretiliyordu. Yeni vurgu/ses ayarlarıyla ilk videolar. Telegram onayı bekleniyor.
- **Bütçe:** Gemini ~17 $ kaldı (7 Ara akşamı). `budget.max_new_images()` video başı ~3 yeni resim veriyor.
- **ElevenLabs:** Creator, ~130 bin kredi/ay, yenilenme 5 Ocak.

## Açık işler
- [ ] Seride **duyguya göre yükselen müzik** otomatik olsun: 1. bölüm hüzün → son bölüm zafer. `media/mix.py` + `series_music`.
- [x] **Kodla çizilen sahneler** (7 Ara gece, kullanıcı onayladı): harita + sayı kartı akışa bağlandı (hyperframes). Ayrıntı `CLAUDE.md`. İlk bulut üretiminde Telegram önizlemesine ve loga bak ("kod sahnesi"): Node paketleri ve Chrome bulutta ilk kez kurulacak.
- [ ] Ölçülü **ses efektleri** (Openverse CC0: deniz, rüzgâr, vuş). Lisans kontrolü: sadece CC0 / CC BY.
- [ ] **YouTube Shorts:**
  - Kanal açık: @asirlarinsesitr.
  - Google Cloud 2 adımlı doğrulama istiyor; kullanıcı "şimdilik bekle" dedi.
  - Denetimsiz API ile yüklenen video kalıcı gizli kalır.
  - Ayrıntı `CLAUDE.md`'de.
- [ ] Instagram görünen adı **~19 Aralık'ta** "Asırların Sesi" yapılacak (kullanıcı yapar).
- [ ] **Ocak:** Gemini bakiyesi ve ElevenLabs yenilenmesi; kullanıcıya yükleme sorulacak.
- [ ] Kullanıcı sohbete yapıştırdığı Claude anahtarını iptal etmeli (claude.ai/settings/claude-code).

## Güvenlik ve sınırlar
- Anahtarları asla yazdırma: `~/.config/huzur-notlar/*.env` ve GitHub Secrets.
- Şifre, kod, ödeme ve token girişi kullanıcıya aittir.
- Videoları kullanıcı adına onaylama; onay Telegram'dan ya da sohbetten gelir.
- Telifli müziği YouTube'dan indirme: bağlantıları `~/Codex/mp3download/baglantilar.txt` dosyasına yaz, indirmeyi kullanıcı yapar.
- Gönderi silmeyi kullanıcı yapar.
