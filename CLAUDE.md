# Asırların Sesi — otomatik Instagram Reels kanalı

Kullanıcı ile **her zaman Türkçe** konuş. Kanal tamamen Claude'a devredildi; kullanıcı sadece Telegram'dan video onaylar.
Para, şifre, doğrulama kodu, ödeme kullanıcıya aittir. Yeni ücretli servis önerme.

## Kanal
- Instagram: **@asirlarin.sesi** (IG user id değişmedi; eski ad @huzur.notlar). Görünen ad şu an BOŞ:
  IG 14 günde 2 ad değişikliği sınırı → **~19 Aralık 2026'da "Asırların Sesi" yap** (Accounts Center > Profiller > Ad).
- Bio (saat yazma, kullanıcı istemedi): "İslam tarihinin unutulmaz hikâyeleri / Fetihler • Sultanlar • Sahabe • Âlimler / Her olay, baştan sona bölüm bölüm".
- Facebook Sayfası "Asırların Sesi" adına değiştirme isteği verildi (Meta incelemesi ≤3 gün). Kategori: Eğitim · Dijital İçerik Üreticisi.
- Telegram onay botu: @huzurnotlar_onay_bot. Anahtarlar: `~/.config/huzur-notlar/*.env` (asla yazdırma).

## Akış
- Günde 2 Reels: 12:00 ve 20:00. 2–4 bölümlük seriler. Süre 35–65 sn (60–120 kelime); asla 5–10 sn video yok.
- Ekip (`prompts/*.md`, `claude -p` ile): stratejist (haftalık plan) → senarist → **akis_editoru** (akış + merak) → dogrulayici (web ile tarih kontrolü) → görseller (Gemini, gorsel_kontrol QA) → ses (ElevenLabs) → render (`media/render.py`) → Telegram onayı → yayın (Graph API, müzik IG kütüphanesinden).
- Anlatım (6 Ara 2026, rakip analizi `data/rakip_analizi.md`): **her video tek bir AN**: sahneye dal → gerilim → kaynakta geçen söz → vurucu son → izleyiciye tek cümle. Sohbet dili (şimdiki zaman, "diyor", "deyince"), kitap kelimesi yok, tarih en fazla 1, 35–65 sn (60–120 kelime). Uydurma söz/iç düşünce yok. Kullanıcı eski videoları "akademik ve sıkıcı" buldu.
- Maliyet: ~5–7 yeni resim + yarısı yakın çekim (`reuse`); canlı Omni sahnesi **sadece serinin 1. bölümünde**. Ortalama ~19 TL/video Google.

## Otomasyon
- launchd: `com.huzurnotlar.bot` (Telegram botu, sürekli) ve `com.huzurnotlar.tick` (açılışta + 10 dk'da bir `huzur.py tick`).
- Mac her gün 11:55'te uyanır (`pmset repeat wakeorpoweron`).
- tick: yayın → plan uzatma → yarının üretimi (`produce-due`, ayrı süreç) → yoksa **ses bankası** (`bank`, günde 5 bölüm önden senaryo+ses; ElevenLabs kredileri 5 Ocak 2027 sıfırlanmadan kullanılır) → analiz → sağlık kontrolü.
- Komutlar: `./run.sh plan-week|produce|produce-due DATE…|bank [N]|publish SLOT|analytics|health|redo ID`.
- Kayıtlar: `runs/huzur.log`, `runs/launchd.log`. Durum: `data/queue.json`, `data/plan.json`, `data/series.json`, `data/budget.json`.
- Telegram komutları: /durum /plan /saglik /uret /log /yardim.

## Müzik (data/music/library.json)
- 6 Ara 2026: Kullanıcı mehter ağırlığını ve sinematik parçaları beğenmedi; **ilk müzik listesini (ney, ud taksim, ilahi) beğendi ve hüzünlü müzik istedi**. Rakiplerin hepsi kendi "Orijinal ses"lerini kullanıyor; altında hüzünlü ney/ud/yaylı ya da sözsüz ilahi var.
- O listedeki 22 parça `fav: true`. `pick_music` önce favorilerden hüzünlü (huzur moodunda huzur) seçer; savaş hikâyelerinde %20 sinematik; marşlar yalnızca Osmanlı/Selçuklu.
- Telegram'da müzik seçilince/değişince 30 sn örnek gider; parça API kataloğunda yoksa Instagram dinleme bağlantısı gider.

## Instagram yükleme (publish/instagram.py) — 6 Ara 2026'da çözüldü
- **Asıl sebep:** Meta'nın yükleme sunucusu (rupload) dosyayı ~30 sn içinde işleyemezse düşürüyor. 400 ProcessingFailedError dönüyor, `video_status.uploading_phase` = error / 0 bayt / FILE_NOT_FOUND, container sonsuza kadar IN_PROGRESS kalıyor. 1080p 10 MB bile düştü; **720p ~1,2 Mbps** (88 sn → 9,6 MB) 22–28 sn'de geçti.
- `start_container`: 720p kopya (`*_ig0.mp4`) tek istekte yüklenir, sonra `video_status` ile gerçekten ulaştığı doğrulanır; ulaşmadıysa daha hafif kopyayla (`*_ig1.mp4`, 800k) bir kez daha denenir. `status()` ulaşmamış yüklemeyi hemen ERROR sayar.
- Parça parça yükleme ve localhost.run tüneli işe yaramadı; kullanılmıyor.
- `_publish_slot`: `pending_container` tutulur, aynı video iki kez yüklenmez; IN_PROGRESS ise 10 dk sonra tekrar bakılır. Yayın `data/.publish.lock` ile kilitli.
- Durum sorgularını seyrek tut; çok sorgu "(#4) Application request limit reached" verir.

## Bütçe
- Gemini ön ödemeli 1500 TL (~$29.5, 5 Ara 2026), otomatik yükleme yok; `media/budget.py` 5 Ocak'a kadar yayar.
- ElevenLabs Creator 129.817 kredi, yenilenme 5 Oca 2027.
- **Ocak başı:** Gemini bakiyesi bitecek; ses bankasındaki Ocak bölümlerinin resimleri için kullanıcıya Telegram'dan yükleme kararı sorulacak.
- Meta erişim anahtarı 5 Mart 2027'ye kadar yenilenmeli.

## Kuyruk kimlikleri
- Kimlik `TARİH-SLOT`; aynı kimlik başka tarih/slotta varsa sonuna `b` eklenir (6 Ara'da Kutuz 1 kaydı bu yüzden ezilmişti, geri kuruldu: `2026-12-05-1`).
