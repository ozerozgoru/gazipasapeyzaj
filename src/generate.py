"""Ücretsiz LLM (Groq, yedek Gemini) ile içerik takvimine göre günün gönderi ve Reels içeriklerini üretir."""
from __future__ import annotations

import json
import time
import random
import re

import requests

from common import CFG, DATA, env, log, read_json, write_json

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM = """Sen GAZİPAŞA PEYZAJ'ın (Gazipaşa, Antalya) Instagram içerik yöneticisi ve kıdemli peyzaj mimarısın.
Firma: peyzaj mimarlığı, peyzaj tasarımı, kentsel tasarım, bitkisel tasarım ve uygulama, bakım, hafriyat,
arazi tesviyesi ve mini ekskavatör hizmetleri. Slogan: "Doğadan ilham, tasarımla yaşam."
Hesap profesyonel bir peyzaj mimarlığı ofisi gibi görünmeli: minimalist, uzman, güven veren; "siz" hitabı.
Kitle: villa ve bahçe sahipleri, oteller, mimarlık ofisleri, müteahhitler, inşaat firmaları, peyzaj mimarları,
mimarlık öğrencileri, bitki meraklıları, gayrimenkul yatırımcıları; özellikle Gazipaşa, Alanya, Antalya.
Yerel iklim: sıcak-kurak yaz, ılık-yağışlı kış, deniz kenarı (tuzlu rüzgâr), kireçli toprak, su tasarrufu önemli.

Kurallar:
- DOĞRULUK: Yalnızca peyzajda yaygın kabul gören, emin olduğun bilgileri yaz. Kesin olmadığın
  dozaj, ölçü ve tarihleri yazma; "ilkbaharda", "toprak kuruyunca" gibi niteliksel anlat.
  Yüzde, oran ve istatistik (ör. "%10 tasarruf") HİÇ yazma. Bitkilerin botanik özellikleri doğru olsun;
  zehirli bitkilerde (çocuk/evcil hayvan) uyar.
- FİRMA HAKKINDA UYDURMA YASAK: Fiyat, rakam, kampanya, indirim, müşteri yorumu, "X projemiz",
  kuruluş yılı, tecrübe yılı, ödül, garanti, referans yazma. Maliyet konusunda yalnızca maliyeti etkileyen
  etkenleri anlat, tutar verme. Görseller stok fotoğraf ya da yapay zekâ konsept görselidir; firmanın
  gerçek işi gibi sunma ("yaptığımız bahçe", "projemiz" deme; "konsept", "örnek tasarım" de).
- HİZMETLER YALNIZCA ŞUNLAR: peyzaj mimarlığı, peyzaj tasarımı, kentsel tasarım, bitkisel tasarım, peyzaj
  uygulaması, bahçe bakımı, hafriyat, arazi tesviyesi, mini ekskavatör. Bunların dışında bir hizmet (ör. ısıtmalı
  kış bahçesi, havuz yapımı, sera kurulumu) sunuyormuş gibi yazma; bu konuları yalnızca bilgi olarak anlat.
- TEKLİF UYDURMA YASAK: "ücretsiz", "bedava", "ücretsiz keşif/danışmanlık", indirim, kampanya, fırsat, hediye
  yazma. İletişim çağrısı yalnızca "bize yazın", "DM'den ulaşın" gibi olsun.
- ai_prompt her zaman AÇIK HAVA peyzaj sahnesi olsun (bahçe, teras, avlu, havuz çevresi, kent meydanı, arazi);
  iç mekân, ofis, oda YOK. İş makinelerinde marka, logo ve yazı YOK (unbranded).
- Başlık dikkat çekici ama yanıltıcı değil, en fazla 55 karakter; vurgulanacak 1-3 kelimeyi *yıldız* içine al.
  Sayılı başlıkta kare sayısı başlıktaki sayıya eşit olsun. Sahte aciliyet yok.
- image_query: stok fotoğraf için 1-3 İngilizce kelime; karede anlatılan bitkiyi/sahneyi göstersin
  (ör. "strelitzia reginae", "drip irrigation", "mini excavator garden"). İnsan, marka, logo yazma.
- ai_prompt: aynı kare için AYRINTILI İngilizce görsel üretim promptu (40-80 kelime): sahne, bitki türleri
  (Latince adlarıyla), malzemeler (doğal taş, ahşap, corten), ışık, kamera açısı, mevsim; fotogerçekçi
  mimari peyzaj render kalitesi; metin, logo, filigran, insan yüzü YOK. Akdeniz/Antalya bağlamı.
- Görsel çeşitliliği: her içerikte farklı kompozisyon, malzeme, bitki ve mimari üslup kullan; aynı villa/havuz
  sahnesini tekrar etme. Bitkilendirme Gazipaşa'nın Akdeniz iklimine uygun olsun.
- caption: profesyonel, doğal Türkçe; ilk cümle dikkat çekici; faydalı bilgi; gereksiz uzun değil (en fazla
  ~900 karakter); abartılı reklam dili ve gereksiz emoji YOK. Önceki girişleri/kapanışları tekrar etme.
  Sonda konuya uygun etkileşim çağrısı (kaydetme, yorum, paylaşma ya da iletişim). Uygunsa en sona tek satır
  kısa İngilizce özet ("EN: …"). Hashtag'leri caption'a yazma.
- hashtags: konuya özel EN FAZLA 4 hashtag (marka etiketi sistem tarafından eklenir; Instagram sınırı 5).
  Havuzdan uygun olanları ve konuya özgü olanları karıştır; her gönderide aynı grubu kullanma.
- cta: kısa etkileşim çağrısı. Örnekler: "Siz bahçenizde hangi bitkiyi tercih ederdiniz?",
  "Bahçe düzenlemesi yapmadan önce bu gönderiyi kaydedin.", "A mı, B mi? Tercihinizi yorumlarda belirtin.",
  "Bahçeniz için profesyonel peyzaj çözümleri hakkında bizimle iletişime geçebilirsiniz."
- summary: kaydırmalı gönderinin son sayfası için 1-2 cümlelik özet (en fazla 140 karakter).
- stories: aynı günün 3 hikâyesi; gönderiyle bağlantılı ama birebir tekrarı DEĞİL:
    09:00 "bilgi": günün bitkisi, bakım tavsiyesi ya da kısa teknik bilgi (title ≤ 30, text ≤ 120 karakter)
    13:00 "etkilesim": tasarım örneği, A/B karşılaştırması ya da soru; options en fazla 2 kısa seçenek
    21:00 "tanitim": günün paylaşımını öne çıkaran ya da iletişime çağıran kısa metin
  Her hikâyeye image_query ve ai_prompt yaz.

YALNIZCA şu şemaya uyan geçerli JSON döndür:
{
  "topic": "kısa konu adı",
  "category": "egitici | tasarim | bitki | hizmet",
  "cover_headline": "…",
  "subtitle": "en fazla 70 karakter alt başlık",
  "cover_image_query": "…",
  "cover_ai_prompt": "…",
  "slides": [
    {"title": "…", "text": "…", "image_query": "…", "ai_prompt": "…", "scene": "yalnızca Reels: çekim/hareket tarifi"}
  ],
  "caption": "…",
  "cta": "…",
  "hashtags": ["#…"],
  "summary": "…",
  "stories": [
    {"time": "09:00", "type": "bilgi", "title": "…", "text": "…", "image_query": "…", "ai_prompt": "…"},
    {"time": "13:00", "type": "etkilesim", "title": "…", "text": "…", "options": ["…", "…"], "image_query": "…", "ai_prompt": "…"},
    {"time": "21:00", "type": "tanitim", "title": "…", "text": "…", "image_query": "…", "ai_prompt": "…"}
  ]
}"""

FORMAT_HINT = {
    "carousel": ("Biçim: kaydırmalı gönderi. Kapak sayfası başlık+alt başlıktır; 'slides' ara sayfalardır: başlık en "
                 "fazla 40, metin en fazla 150 karakter; her sayfada farklı, kısa ve teknik bir bilgi, metin tekrarı yok. "
                 "Son sayfa sistem tarafından 'summary' + 'cta' ile oluşturulur."),
    "reel": ("Biçim: Reels videosu (toplam 17-27 sn). İlk 2 saniyede dikkat çeken kapak başlığı. "
             "'slides' 4-6 farklı sahnedir; her sahne ekranda ~3,4 sn kalır. 'scene' alanına "
             "kamera hareketini ve görüntüyü yaz (video senaryosu). Sahne başlığı en fazla 32, metin en fazla 70 "
             "karakter. cover_headline ilk sahnede 2 sn'de okunacak, en fazla 45 karakter. A/B karşılaştırmasıysa "
             "sahneleri 'A' ve 'B' diye başlıkla."),
    "image": ("Biçim: tek görsel gönderi. 'slides' görselin üzerindeki 3 kısa bilgi satırıdır (title en fazla 14, "
              "text en fazla 32 karakter; ör. title 'Güneş', text 'Tam güneş'). Görselde yazı kalabalığı olmasın. "
              "Bitki tanıtımıysa subtitle Latince bilimsel ad olsun; caption'da konuya uygun olanları yaz: Türkçe ve "
              "Latince ad, güneş, su, toprak isteği, ortalama boy, çiçeklenme dönemi, soğuğa dayanıklılık, peyzajda "
              "kullanım alanları, Gazipaşa iklimine uygunluk, bakım önerileri. Botanik bilgiler doğru olsun."),
}


def learned_weights() -> dict[str, float]:
    """Performans döngüsü: data/metrics.json'daki (erişim + 5×kaydetme + 5×paylaşım) skoruna göre
    kategori ağırlıklarını hafifçe büyütür/küçültür. Yeterli veri yoksa planın ağırlıkları kullanılır."""
    import statistics

    from common import PLAN

    cats = PLAN["categories"]
    base = {k: float(v["weight"]) for k, v in cats.items()}
    lc = CFG.get("learning", {})
    rows = list(read_json(DATA / "metrics.json", default={}).values())
    if not lc.get("enabled") or len(rows) < 10:
        return base
    score = lambda r: r.get("reach", 0) + 5 * r.get("saved", 0) + 5 * r.get("shares", 0)  # noqa: E731
    overall = statistics.mean(score(r) for r in rows) or 1
    out = {}
    for k, w in base.items():
        mine = [score(r) for r in rows if (r.get("category") or r.get("pillar")) == k]
        if len(mine) < lc.get("min_posts_per_category", 3):
            out[k] = w
            continue
        f = statistics.mean(mine) / overall
        out[k] = w * min(max(f, lc.get("min_factor", 0.6)), lc.get("max_boost", 1.6))
    log.info("Öğrenilmiş kategori ağırlıkları: %s", {k: round(v, 1) for k, v in out.items()})
    return out


def pick_category() -> str:
    w = learned_weights()
    return random.choices(list(w), weights=list(w.values()))[0]


def pool_topic(category: str, avoid: list[str]) -> str:
    """Havuzdan konu başlığı; model bu başlık altında özgün bir konu seçer."""
    from common import PLAN

    topics = PLAN["pool"].get(category) or ["Peyzaj"]
    fresh = [t for t in topics if t not in avoid[-40:]] or topics
    return random.choice(fresh)


# ---------- takvim ----------

def calendar_items() -> list[dict]:
    """content_plan.yaml takvimi + sistemin sonradan yazdığı aylık takvimler (data/calendar_auto.json)."""
    from common import PLAN

    items = list(PLAN.get("calendar", []))
    items += read_json(DATA / "calendar_auto.json", default=[])
    return items


def calendar_item_for(day) -> dict | None:
    from datetime import date

    start = date.fromisoformat(PLAN_START())
    idx = (day.date() - start).days
    items = calendar_items()
    if idx < 0:
        return None
    if idx >= len(items):
        extend_calendar(items)
        items = calendar_items()
    return items[idx] if idx < len(items) else None


def PLAN_START() -> str:  # noqa: N802
    from common import PLAN

    return str(PLAN.get("start_date"))


PLANNER = """Sen GAZİPAŞA PEYZAJ'ın Instagram içerik planlayıcısısın. Konu havuzundan istenen gün sayısı kadar yeni bir takvim yaz.
Dağılım: %40 egitici, %30 tasarim, %20 bitki, %10 hizmet. Biçimler: reel, carousel, image (tek görsel;
özellikle bitki tanıtımında). Her konu özgün ve somut olsun (ör. "Japon bahçesinde taş ve su dengesi"),
daha önce işlenenleri tekrarlama; bitki tanıtımlarında her ay farklı türler seç; başarılı konuların devamı
niteliğinde yeni açılar önerebilirsin. Mevsim temasını gözet. Fiyat/rakam içeren konu yazma.
YALNIZCA JSON döndür: {"calendar": [{"topic": "…", "format": "reel|carousel|image", "category": "…"}]}"""


def extend_calendar(existing: list[dict]) -> None:
    from common import PLAN

    import calendar as _cal
    from datetime import date, timedelta

    first = date.fromisoformat(PLAN_START()) + timedelta(days=len(existing))
    n_days = _cal.monthrange(first.year, first.month)[1] - first.day + 1
    if n_days < 7:  # ay sonuna az kaldıysa bir sonraki ayı da kapsa
        nxt = first + timedelta(days=n_days)
        n_days += _cal.monthrange(nxt.year, nxt.month)[1]
    season = PLAN.get("seasons", {}).get(first.month, "")
    pool = "\n".join(f"- {k}: {', '.join(v)}" for k, v in PLAN["pool"].items())
    done = [i["topic"] for i in existing][-120:] + recent_topics(120)
    top = _top_topics()
    try:
        text = ask_llm_with(PLANNER, f"Gün sayısı: {n_days} (başlangıç {first:%d.%m.%Y}). Mevsim teması: {season}.\n"
                                     f"Konu havuzu:\n{pool}\n\nEn başarılı konular (devamını düşünebilirsin): "
                                     f"{'; '.join(top) or 'henüz yok'}\n\nİşlenenler (TEKRARLAMA): {'; '.join(done)}")
        cal = _extract_json(text).get("calendar", [])
        cal = [c for c in cal if c.get("topic") and c.get("format") in ("reel", "carousel", "image")
               and c.get("category") in PLAN["categories"]][:n_days]
        if len(cal) >= 10:
            auto = read_json(DATA / "calendar_auto.json", default=[])
            write_json(DATA / "calendar_auto.json", auto + cal)
            log.info("Yeni %d günlük takvim yazıldı (data/calendar_auto.json)", len(cal))
    except Exception as e:  # noqa: BLE001
        log.warning("Yeni takvim yazılamadı, havuzdan devam: %s", e)


def _top_topics(n: int = 5) -> list[str]:
    rows = list(read_json(DATA / "metrics.json", default={}).values())
    score = lambda r: r.get("reach", 0) + 5 * r.get("saved", 0) + 5 * r.get("shares", 0)  # noqa: E731
    return [r["topic"] for r in sorted(rows, key=score, reverse=True)[:n] if r.get("topic")]


def plan_day(day) -> dict:
    """Günün ana paylaşımı: takvimden; takvim yoksa havuzdan (kategori dağılımına göre)."""
    item = calendar_item_for(day)
    if item:
        return {"format": item["format"], "category": item["category"], "topic": item["topic"], "source": "takvim"}
    cat = pick_category()
    fmt = random.choices(["reel", "carousel", "image"], weights=[45, 40, 15])[0]
    if cat == "bitki":
        fmt = random.choice(["image", "carousel"])
    return {"format": fmt, "category": cat, "topic": pool_topic(cat, recent_topics()), "source": "havuz"}


def recent_openings(limit: int = 12) -> list[str]:
    hist = read_json(DATA / "history.json", default=[])
    return [h["opening"] for h in hist[-limit:] if h.get("opening")]


def recent_topics(limit: int = 120) -> list[str]:
    hist = read_json(DATA / "history.json", default=[])
    return [h["topic"] for h in hist[-limit:]]


def _extract_json(text: str) -> dict:
    """Model çıktısından JSON'u toleranslı biçimde çıkarır (kod bloğu, sondaki virgül vb.)."""
    text = re.sub(r"```(?:json)?", "", text or "")
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("Model yanıtında JSON bulunamadı")
    raw = match.group(0)
    for candidate in (raw, re.sub(r",\s*([}\]])", r"\1", raw)):
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    return json.loads(raw)  # asıl hatayı göster


def generate_post(plan: dict, avoid: list[str]) -> dict:
    from common import PLAN, now

    fmt = plan["format"]
    if fmt == "reel":
        n = random.randint(CFG["reel"]["scenes_min"], CFG["reel"]["scenes_max"])
    elif fmt == "image":
        n = 3
    else:
        n = random.randint(CFG["render"]["slides_min"], CFG["render"]["slides_max"])
    months = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
              "Eylül", "Ekim", "Kasım", "Aralık"]
    cat = PLAN["categories"][plan["category"]]["name"]
    if plan["source"] == "takvim":
        konu = f"Konu (takvimden, aynen bu konuyu işle): {plan['topic']}"
    else:
        konu = (f"Konu başlığı (havuzdan): {plan['topic']}. Bu başlık altında somut, özgün bir konu seç; "
                f"daha önce işlenenleri TEKRARLAMA: {', '.join(avoid[-60:]) or 'yok'}.")
    season = PLAN.get("seasons", {}).get(now().month, "")
    pool_tags = " ".join(PLAN.get("hashtag_pool", []))
    openings = "; ".join(recent_openings()) or "yok"
    user = (
        f"Bugün: {now():%d.%m.%Y} ({months[now().month - 1]}). Bu ayın mevsim teması: {season}.\n"
        f"Hashtag havuzu: {pool_tags}\n"
        f"Son açıklamaların ilk cümleleri (bunlara BENZEMESİN): {openings}\n"
        f"Kategori: {cat} (id: {plan['category']}).\n{konu}\n"
        f"{FORMAT_HINT[fmt]}\n"
        f"Kare/sahne sayısı (kapak hariç): {n}.\n"
        "Gönderiyi üret."
    )
    text = ask_llm(user)
    post = _extract_json(text)
    post["format"] = fmt
    validate(post)
    post = review_post(post)
    post.update({"format": fmt, "category": plan["category"], "pillar": plan["category"],
                 "plan_source": plan["source"], "plan_topic": plan["topic"]})
    return post


def ask_gemini(user: str) -> str:
    """Ücretsiz Gemini. Yoğunluk (429/503) ve zaman aşımında bekleyip tekrar dener, sonra yedek modele geçer."""
    import time

    c = CFG["llm"]
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": 0.9, "maxOutputTokens": 8192,
                             "responseMimeType": "application/json"},
    }
    if c.get("use_web_search"):
        body["tools"] = [{"google_search": {}}]
        body["generationConfig"].pop("responseMimeType")
    headers = {"x-goog-api-key": env("GEMINI_API_KEY"), "Content-Type": "application/json"}
    last = None
    for model in c["gemini_models"]:
        for attempt in range(2):
            try:
                r = requests.post(GEMINI_URL.format(model=model), headers=headers, json=body, timeout=75)
                if r.status_code in (429, 500, 503):
                    raise RuntimeError(f"{model} meşgul ({r.status_code})")
                r.raise_for_status()
                return _gemini_text(r.json())
            except Exception as e:  # noqa: BLE001
                last = e
                wait = 15 * (attempt + 1)
                log.warning("Gemini %s denemesi %d başarısız: %s — %ds bekleniyor", model, attempt + 1, e, wait)
                time.sleep(wait)
    raise RuntimeError(f"Gemini yanıt vermedi: {last}")


def _gemini_text(data: dict) -> str:
    parts = data["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts)


def ask_groq(user: str) -> str:
    """Ücretsiz Groq. JSON modu açık; hız sınırında (429) bekleyip tekrar dener."""
    import time

    body = {"model": CFG["llm"]["groq_model"], "temperature": 0.8,
            "max_completion_tokens": 6000,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": user + "\nYalnızca JSON döndür."}]}
    for attempt in range(3):
        r = requests.post(GROQ_URL, headers={"Authorization": f"Bearer {env('GROQ_API_KEY')}"},
                          json=body, timeout=120)
        if r.status_code == 429:
            wait = min(int(float(r.headers.get("retry-after", 30))) + 2, 90)
            log.warning("Groq hız sınırı, %ds bekleniyor", wait)
            time.sleep(wait)
            continue
        if r.status_code == 400 and "response_format" in r.text:
            body.pop("response_format")  # model JSON modunu desteklemiyorsa
            continue
        r.raise_for_status()
        return r.json()["choices"][0]["message"].get("content") or ""
    raise RuntimeError("Groq hız sınırı aşılamadı")


def ask_llm_with(system: str, user: str) -> str:
    global SYSTEM
    saved, SYSTEM = SYSTEM, system
    try:
        return ask_llm(user)
    finally:
        SYSTEM = saved


def ask_llm(user: str) -> str:
    """Sıra config.yaml > llm.order: varsayılan önce Groq (hızlı, ücretsiz), sonra Gemini (ücretsiz)."""
    funcs = {"groq": (ask_groq, "GROQ_API_KEY"), "gemini": (ask_gemini, "GEMINI_API_KEY")}
    last = None
    for name in CFG["llm"].get("order", ["groq", "gemini"]):
        fn, key = funcs[name]
        if not env(key, required=False):
            continue
        try:
            return fn(user)
        except Exception as e:  # noqa: BLE001
            last = e
            log.warning("%s başarısız (%s), sıradakine geçiliyor", name, e)
    raise RuntimeError(f"Hiçbir dil modeli yanıt vermedi: {last}")


REVIEW = """Sen titiz bir ziraat mühendisi ve editörsün. Sana Türkçe bir Instagram gönderisinin JSON'u verilecek
(Gazipaşa/Antalya, Akdeniz iklimi). Her karedeki her öneriyi kontrol et:
- Yanlış ya da bu iklime uymayan bahçe bilgisini düzelt ya da o kareyi çıkar.
- Emin olmadığın dozaj, ölçü, tarih ve rakamları çıkar; cümleyi niteliksel ve doğru yeniden yaz.
- Bütün yüzde, oran ve istatistikleri (%…, "… kat") çıkar.
- Firma hakkında uydurma (fiyat, kampanya, müşteri yorumu, proje, yıl, garanti) varsa sil.
- Görselleri firmanın kendi işi gibi sunan ifadeleri sil.
- ai_prompt, image_query, scene, subtitle, cta, summary, stories alanlarını koru (hikâyelerdeki bilgileri de denetle).
- Caption'da emoji kalabalığı ve abartılı reklam dili varsa sadeleştir; hashtag sayısı en fazla 4 olsun.
- Karakter sınırlarını koru; kare sayısını azaltma (tek görsel biçiminde 3 bilgi satırı yeterli). Düzeltilemeyecek kadar hatalıysa "reject": true yaz.
Aynı şemada düzeltilmiş JSON döndür ve ekle: "review_notes": ["yaptığın her değişiklik, kısa"], "reject": false.
YALNIZCA JSON döndür."""


def review_post(post: dict) -> dict:
    """İkinci geçiş: modelin kendi çıktısını doğruluk açısından denetlemesi."""
    if not CFG["llm"].get("fact_check", True):
        return post
    text = ask_llm_with(REVIEW, json.dumps(post, ensure_ascii=False))
    checked = _extract_json(text)
    checked["format"] = post.get("format")
    for key in ("stories", "summary", "cta", "subtitle", "cover_ai_prompt"):
        checked.setdefault(key, post.get(key))
    checked = scrub(checked)
    if checked.get("reject"):
        raise ValueError("Doğrulama editörü gönderiyi reddetti: " + "; ".join(checked.get("review_notes", [])))
    validate(checked)
    for note in checked.get("review_notes", []):
        log.info("Düzeltme: %s", note)
    return checked


def validate(post: dict) -> None:
    for key in ("topic", "cover_headline", "slides", "caption", "hashtags"):
        if not post.get(key):
            raise ValueError(f"Eksik alan: {key}")
    for i, s in enumerate(post["slides"]):
        if not s.get("title") or not (s.get("image_query") or s.get("ai_prompt")):
            raise ValueError(f"Kare {i + 1} eksik")
    need = 1 if post.get("format") == "image" else 4
    if len(post["slides"]) < need:
        raise ValueError(f"En az {need} kare gerekli")


BANNED = re.compile(r"ücretsiz|bedava|indirim|kampanya|fırsat|hediye|garanti|%\s*\d|\d+\s*%", re.I)


def scrub(post: dict) -> dict:
    """Kod düzeyinde son kontrol: uydurma teklif/ifade içeren cümleleri açıklama, çağrı ve hikâyelerden siler;
    başlık ya da sayfa metninde varsa gönderiyi reddeder (yeniden üretilir)."""
    def clean(text: str) -> str:
        parts = re.split(r"(?<=[.!?])\s+", text or "")
        return " ".join(p for p in parts if not BANNED.search(p)).strip()

    for key in ("cover_headline", "subtitle", "summary"):
        if BANNED.search(post.get(key) or ""):
            raise ValueError(f"Yasaklı ifade ({key}): {post[key]}")
    for s in post.get("slides", []):
        if BANNED.search(f"{s.get('title', '')} {s.get('text', '')}"):
            raise ValueError(f"Yasaklı ifade (sayfa): {s.get('title')}")
    lines = [clean(line) if BANNED.search(line) else line for line in (post.get("caption") or "").split("\n")]
    post["caption"] = "\n".join(lines)
    if BANNED.search(post.get("cta") or ""):
        post["cta"] = "Bahçeniz için bize DM'den ulaşabilirsiniz."
    for st in post.get("stories") or []:
        for k in ("title", "text"):
            if BANNED.search(st.get(k) or ""):
                st[k] = clean(st[k]) or ("Detaylar için bize DM'den ulaşın." if k == "text" else "")
        st["options"] = [o for o in (st.get("options") or []) if not BANNED.search(o)]
    return post


def generate_day(plans: list[dict]) -> list[dict | None]:
    """Her saat için bir gönderi; üretilemeyen saat None döner (diğerleri yine paylaşılır)."""
    avoid = recent_topics()
    posts: list[dict | None] = []
    for plan in plans:
        for attempt in range(2):
            try:
                post = generate_post(plan, avoid)
                avoid.append(post["topic"])
                posts.append(post)
                time.sleep(15)  # ücretsiz kotaları zorlamamak için
                log.info("Üretildi (%s/%s): %s", plan["format"], plan["category"], post["topic"])
                break
            except Exception as e:  # noqa: BLE001
                log.warning("Üretim denemesi %d başarısız (%s): %s", attempt + 1, plan["topic"], e)
        else:
            log.error("%s için gönderi üretilemedi, atlanıyor", plan["topic"])
            posts.append(None)
    if not any(posts):
        raise RuntimeError("Hiç gönderi üretilemedi")
    return posts


def remember(post: dict, date: str) -> None:
    hist = read_json(DATA / "history.json", default=[])
    opening = re.split(r"(?<=[.!?])\s", post.get("caption", "").strip(), maxsplit=1)[0][:120]
    hist.append({"date": date, "topic": post["topic"], "category": post.get("category"),
                 "format": post.get("format"), "opening": opening})
    write_json(DATA / "history.json", hist)
