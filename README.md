# GAZİPAŞA PEYZAJ — tam otomatik Instagram sistemi

*Doğadan ilham, tasarımla yaşam.*

Bilgisayarın kapalıyken de GitHub Actions üzerinde çalışır. Her gün:

```
06:23  içerik üretimi -> ücretsiz yapay zekâ (Groq, yedek Gemini) konu + metin + hashtag yazar
                         -> ikinci geçiş: "ziraat mühendisi editör" bilgileri denetler
                         -> Pixabay / Wikimedia lisanslı fotoğraflar -> kurumsal şablon
12:30  Kaydırmalı gönderi (carousel) + "Yeni gönderi" hikâyesi       (hafta sonu 11:00)
19:45  Reels videosu (yakınlaşma efekti, yazı, fon müziği) + aynı video hikâye  (hafta sonu 20:15)
Pzt    performans raporu (data/report.md) + Instagram token yenileme
       -> iyi giden içerik sütunları sonraki haftalarda otomatik olarak daha sık seçilir
```

Kurumsal kimlik `config.yaml > brand` içinde: orman yeşili #233D30, zeytin #879779, bej #E5DDCA,
kırık beyaz #F5F3EE, antrasit #282828; başlıklar Playfair Display, gövde Montserrat (SIL OFL lisanslı; ilk çalışmada Google Fonts deposundan otomatik indirilir).

## Kurulum (bir kerelik, ~30 dk)

1. GitHub'da **herkese açık** `gazipasapeyzaj` adında bir depo aç ve bu klasörün içeriğini yükle
   (görseller ücretsiz jsDelivr CDN'den sunulduğu için depo açık olmalı).
2. **Instagram** hesabı İşletme hesabı olmalı. developers.facebook.com → NewGo Globe için açtığın
   uygulamaya girip *Instagram API with Instagram Login* bölümünde **gazipasapeyzaj hesabını da ekle**
   (aynı uygulama birden fazla hesabı yönetebilir). `instagram_business_basic` ve
   `instagram_business_content_publish` izinleri gerekli. Bu hesap için token üret, kullanıcı ID'sini al.
3. Depo → Settings → Secrets and variables → Actions → şu sırları ekle:

| Secret | Nereden |
|---|---|
| GROQ_API_KEY | console.groq.com (ücretsiz) — NewGo Globe'dakini kullanabilirsin |
| GEMINI_API_KEY | aistudio.google.com (ücretsiz, yedek) |
| PIXABAY_API_KEY | pixabay.com/api/docs (ücretsiz) |
| IG_ACCESS_TOKEN, IG_USER_ID | **gazipasapeyzaj** hesabının token'ı ve ID'si |
| GH_PAT | GitHub fine-grained token, bu depoda "Secrets: read and write" (token'ı otomatik yenilemek için) |

4. `config.yaml > brand.phone` alanına telefon numaranı yaz (istersen; boşsa yalnızca DM yazılır).
5. Actions → "Gazipaşa Peyzaj otomasyonu" → **Run workflow** → `generate`. `queue/<tarih>/` altında
   gönderi karelerini ve `reel.mp4`'ü kontrol et. Sonra `test-instagram` ile bir yayın dene.
6. **Zamanlama güvencesi:** GitHub'ın saatlik zamanlayıcısı bazen gecikir. NewGo Globe'da yaptığın gibi
   cron-job.org'da her saat :23'te şu isteği atan bir görev aç:
   `POST https://api.github.com/repos/ozerozgoru/gazipasapeyzaj/actions/workflows/automation.yml/dispatches`
   gövde `{"ref":"main","inputs":{"task":"auto"}}`, başlık `Authorization: Bearer <Actions: write yetkili token>`.

## Günlük kullanım

- Hiçbir şey yapman gerekmez. Onaylı moda geçmek istersen `require_approval: true` yap:
  her içerik için GitHub'da bir kayıt açılır, 👍 bırakırsan paylaşılır.
- **Müzik:** `music/` klasörüne telifsiz mp3 koyarsan Reels'lerde rastgele biri kullanılır
  (ör. YouTube Ses Kitaplığı, Pixabay Music). Boşsa sakin, sentezlenmiş bir fon sesi çalar.
  Not: API ile Instagram'ın kendi müzik kütüphanesi eklenemez.
- **Kendi proje fotoğrafların:** Şimdilik stok görsel kullanılıyor ve açıklamaya "Görseller temsilidir"
  yazılıyor. Kendi işlerini paylaşmak istersen bu özellik eklenebilir.
- **Saat/biçim değiştirmek:** `config.yaml > schedule`. İçerik konuları: `config.yaml > pillars`.
- **Önizleme (API'siz):** `python src/main.py preview ornek.json gorsel_klasoru --out onizleme [--reel]`

## Kurallar (sistem içinde)

- Firma hakkında uydurma yok: fiyat, kampanya, müşteri yorumu, "yaptığımız proje" yazılmaz;
  stok görseller firmanın işi gibi sunulmaz.
- Emin olunmayan dozaj/ölçü/tarih yazılmaz; ikinci yapay zekâ geçişi bunları ayıklar.
- Fotoğrafçı/kaynak açıklamada belirtilir.
- Instagram API anket, müzik, konum etiketi eklemeye izin vermez; bunlar istenirse elle eklenir.

## Maliyet

Tamamı ücretsiz katmanlarla çalışır: Groq/Gemini ücretsiz kota, Pixabay ücretsiz, açık depoda
GitHub Actions ücretsiz, jsDelivr ücretsiz.
