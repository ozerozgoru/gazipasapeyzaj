# GAZİPAŞA PEYZAJ — tam otomatik Instagram sistemi

*Doğadan ilham, tasarımla yaşam.*

Bilgisayar kapalıyken de GitHub Actions üzerinde çalışır. Her gün:

```
06:05  içerik üretimi: content_plan.yaml takvimindeki günün konusu (takvim bitince havuzdan otomatik)
       -> ücretsiz yapay zekâ (Groq, yedek Gemini) başlık, alt başlık, sayfa/sahne metinleri,
          İngilizce görsel promptları, açıklama, hashtag, etkileşim çağrısı ve 3 hikâye yazar
       -> ikinci geçiş ("ziraat mühendisi editör") bilgileri ve kuralları denetler
       -> görseller: tasarım/hizmet = yapay zekâ konsept görseli (anahtar varsa), bitki/eğitici = stok fotoğraf
09:00  hikâye: bilgi (günün bitkisi, bakım tavsiyesi)
13:00  hikâye: tasarım / A-B / soru
18:30  tek görsel  |  19:00 kaydırmalı (5-8 sayfa)  |  20:30 Reels (17-27 sn)   <- günün ana paylaşımı
21:00  hikâye: günün paylaşımını öne çıkarma + iletişim
Pzt    performans raporu (data/report.md) + Instagram token yenileme + takvim (data/plan.md)
```

- **İçerik planı:** `content_plan.yaml` — 30 günlük takvim, konu havuzu, kategori dağılımı
  (%40 eğitici, %30 tasarım, %20 bitki, %10 hizmet), aylık mevsim temaları, hashtag havuzu.
  Takvim bitince sistem ayın gün sayısı kadar yeni ve tekrarsız bir takvim yazar (`data/calendar_auto.json`).
  Tarih/saatli görünüm: `data/plan.md`.
- **Öğrenme:** Haftalık rapordaki erişim + kaydetme + paylaşım verisine göre iyi giden kategoriler havuzdan
  biraz daha sık seçilir; en başarılı konular yeni takvime "devam" fikri olarak verilir.
- **Hashtag:** Instagram sınırı gereği en fazla 5: `#GazipaşaPeyzaj` + konuya özel 4 etiket.
- **Kurumsal kimlik:** `config.yaml > brand` — orman yeşili #233D30, zeytin #879779, bej #E5DDCA,
  kırık beyaz #F5F3EE, antrasit #282828; başlıklar Playfair Display, gövde Montserrat (SIL OFL,
  ilk çalışmada otomatik indirilir).

## Sırlar (Settings → Secrets and variables → Actions)

| Secret | Gerekli mi | Nereden |
|---|---|---|
| GROQ_API_KEY, GEMINI_API_KEY | evet | console.groq.com, aistudio.google.com |
| PIXABAY_API_KEY | evet | pixabay.com/api/docs |
| IG_ACCESS_TOKEN, IG_USER_ID | evet | Meta geliştirici paneli (gazipasapeyzaj hesabı) |
| CF_ACCOUNT_ID, CF_API_TOKEN | önerilir | Cloudflare → Workers AI (ücretsiz günlük kota) — yapay zekâ konsept görselleri |
| POLLINATIONS_API_KEY | isteğe bağlı | enter.pollinations.ai — Cloudflare yoksa yedek |
| GH_PAT | önerilir | GitHub fine-grained token, bu depoda "Secrets: read and write" (token yenileme) |

Yapay zekâ anahtarı yoksa tasarım içerikleri de stok fotoğrafla hazırlanır ("Görseller temsilidir").
Yapay zekâ görsellerinde açıklamaya "konsept tasarım, gerçek uygulama değildir" notu ve Instagram'ın
yapay zekâ etiketi eklenir.

## Gerçek proje fotoğrafları

`projects/` klasörüne kendi uygulama fotoğraflarını (jpg/png) yüklersen hizmet içeriklerinde önce onlar
kullanılır; bu fotoğraflar için "temsilidir" notu yazılmaz.

## Günlük kullanım

- Hiçbir şey yapman gerekmez. Onaylı moda geçmek için `config.yaml > require_approval: true`.
- Bir içeriği durdurmak: `queue/<tarih>/<saat>/post.json` içinde `"approved": false`.
- Takvimi değiştirmek: `content_plan.yaml > calendar`. Saatler: `config.yaml > post_times / story_times`.
- Müzik: `music/` klasörüne telifsiz mp3 koyarsan Reels'te kullanılır; yoksa sakin bir fon sesi çalar.
- Instagram API anket, müzik ve etiket eklemeye izin vermez; A/B seçenekleri hikâyede görsel olarak yazılır.
- Önizleme (API'siz): `python src/main.py preview ornek.json gorsel_klasoru --format reel`

## Zamanlama

İş akışı her saat :05 ve :35'te çalışır. GitHub'ın zamanlayıcısı bazen gecikir; cron-job.org'dan
`POST https://api.github.com/repos/ozerozgoru/gazipasapeyzaj/actions/workflows/automation.yml/dispatches`
(gövde `{"ref":"main","inputs":{"task":"auto"}}`) ile aynı saatlerde tetiklemek gecikmeyi önler.

## Kurallar

- Firma hakkında uydurma yok: fiyat, kampanya, müşteri yorumu, proje, yıl, garanti yazılmaz.
- Yüzde/oran/istatistik yazılmaz; emin olunmayan dozaj/ölçü/tarih yazılmaz.
- Yapay zekâ görselleri gerçek müşteri projesi gibi sunulmaz.
