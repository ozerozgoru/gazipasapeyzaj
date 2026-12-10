"""Ücretsiz LLM (Groq, yedek Gemini) ile günün gönderi ve Reels planlarını üretir."""
from __future__ import annotations

import json
import time
import random
import re

import requests

from common import CFG, DATA, env, log, read_json, write_json

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM = """Sen Gazipaşa'da (Antalya) hizmet veren GAZİPAŞA PEYZAJ'ın (peyzaj mimarlığı, peyzaj tasarımı,
kentsel tasarım, bitkisel tasarım ve uygulama) Instagram içerik editörüsün. Slogan: "Doğadan ilham, tasarımla yaşam."
Kitle: villa ve bahçe sahipleri, otel işletmeleri, mimarlık ofisleri, müteahhit ve inşaat firmaları,
peyzaj mimarları ve mimarlık öğrencileri, bitki meraklıları, gayrimenkul yatırımcıları; özellikle
Antalya, Alanya ve Gazipaşa bölgesi. Ton: minimalist, profesyonel, uzman ama anlaşılır; "siz" hitabı.
Sütun profesyonellere yönelikse (ilkeler, kentsel tasarım, ticari alan) doğru mesleki terimleri kullan.
Uygun düşerse açıklamanın sonuna tek satırlık kısa bir İngilizce özet ekle ("EN: …"). Yerel iklim: sıcak ve kurak yaz, ılık ve yağışlı kış,
deniz kenarı (tuzlu rüzgâr), kireçli toprak ve su tasarrufu önemli.

Kurallar:
- Amaç: işe yarar, kaydedilmeye değer bilgi. Her karede tek, uygulanabilir bir öneri.
- DOĞRULUK: Yalnızca bahçecilikte yaygın kabul gören, emin olduğun bilgileri yaz. Kesin olmadığın
  dozaj, ölçü ve tarihleri yazma; "ilkbaharda", "toprak kuruyunca" gibi niteliksel anlat.
  Yüzde, oran ve istatistik (ör. "%10 tasarruf") HİÇ yazma.
  Zehirli bitkiler konusunda (çocuk/evcil hayvan) dikkatli ol, emin değilsen o bitkiyi seçme.
- FİRMA HAKKINDA UYDURMA YASAK: Fiyat, kampanya, indirim, müşteri yorumu, "X projemiz",
  yıl/tecrübe, ödül, garanti, referans yazma. Görseller stok fotoğraftır; onları firmanın işi gibi
  sunma ("yaptığımız bahçe" deme). Hizmet çağrısı genel olsun: "Projeniz için bize yazın".
- Kapak başlığı merak uyandırsın ama yanıltmasın; en fazla 60 karakter. Örnek kalıplar
  (kelimeleri kendin seç): "Bahçenizi yazın yeşil tutmanın [N] yolu", "[Bitki] neden sararır?",
  "Aralık'ta bahçede yapılacak [N] iş", "Az su isteyen [N] bitki". Sahte aciliyet yok.
  Vurgulanacak 1-3 kelimeyi *yıldız* içine al.
- Sayılı listede kare sayısı başlıktaki sayıya eşit olsun.
- image_query: Pixabay'de aranacak 1-3 İngilizce kelime; o karede anlatılan bitkiyi/sahneyi
  göstersin (ör: "bougainvillea", "lavender garden", "drip irrigation", "lawn mowing",
  "mediterranean garden"). İnsan portresi, marka, logo yazma.
- Açıklama: ilk satır kanca, sonra 2-4 cümle, sonra "Kaydedin, lazım olacak." ve bir soru.
- 8-12 hashtag; yerel olanları ekle (#gazipaşa #alanya #antalya #peyzaj #bahçe ...).

YALNIZCA şu şemaya uyan geçerli JSON döndür, başka hiçbir şey yazma:
{
  "topic": "kısa konu adı",
  "pillar": "pillar id",
  "cover_headline": "…",
  "cover_image_query": "…",
  "slides": [
    {"title": "…", "text": "…", "image_query": "…"}
  ],
  "caption": "…",
  "hashtags": ["#…"],
  "story_poll": {"question": "…", "options": ["…", "…"]}
}"""

FORMAT_HINT = {
    "carousel": ("Biçim: kaydırmalı gönderi. Kare başlığı en fazla 40 karakter, açıklaması en fazla "
                 "150 karakter."),
    "reel": ("Biçim: Reels videosu. 'slides' videodaki sahnelerdir; her sahne ekranda ~3,5 saniye kalır. "
             "Sahne başlığı en fazla 32 karakter, 'text' en fazla 70 karakter (tek kısa cümle). "
             "cover_headline videonun ilk sahnesinde 2 saniyede okunacak, en fazla 45 karakter."),
}


def learned_weights() -> list[float]:
    """Performans döngüsü: data/metrics.json'daki (erişim + 5×kaydetme + 5×paylaşım) skoruna göre
    sütun ağırlıklarını büyütür/küçültür. Yeterli veri yoksa config'teki ağırlık kullanılır."""
    import statistics

    pillars = CFG["pillars"]
    base = [float(x["weight"]) for x in pillars]
    lc = CFG.get("learning", {})
    rows = list(read_json(DATA / "metrics.json", default={}).values())
    if not lc.get("enabled") or len(rows) < 6:
        return base
    score = lambda r: r.get("reach", 0) + 5 * r.get("saved", 0) + 5 * r.get("shares", 0)  # noqa: E731
    overall = statistics.mean(score(r) for r in rows) or 1
    out = []
    for p, w in zip(pillars, base):
        mine = [score(r) for r in rows if r.get("pillar") == p["id"]]
        if len(mine) < lc.get("min_posts_per_pillar", 3):
            out.append(w)
            continue
        f = statistics.mean(mine) / overall
        out.append(w * min(max(f, lc.get("min_factor", 0.5)), lc.get("max_boost", 2.0)))
    log.info("Öğrenilmiş ağırlıklar: %s", {p["id"]: round(w, 2) for p, w in zip(pillars, out)})
    return out


def pick_pillars(n: int) -> list[dict]:
    pillars = CFG["pillars"]
    weights = learned_weights()
    chosen: list[dict] = []
    while len(chosen) < n:
        p = random.choices(pillars, weights=weights)[0]
        if p not in chosen or len(chosen) >= len(pillars):
            chosen.append(p)
    return chosen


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


def generate_post(pillar: dict, avoid: list[str], fmt: str = "carousel") -> dict:
    from common import now

    if fmt == "reel":
        n_slides = random.randint(CFG["reel"]["scenes_min"], CFG["reel"]["scenes_max"])
    else:
        n_slides = random.randint(CFG["render"]["slides_min"], CFG["render"]["slides_max"])
    months = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
              "Eylül", "Ekim", "Kasım", "Aralık"]
    user = (
        f"Bugün: {now():%d.%m.%Y} ({months[now().month - 1]}). Mevsime uygun içerik üret.\n"
        f"Sütun: {pillar['name']} (id: {pillar['id']}).\n"
        f"{FORMAT_HINT[fmt]}\n"
        f"İçerik karesi/sahne sayısı (kapak hariç): {n_slides}.\n"
        f"Daha önce işlenen konular, TEKRARLAMA: {', '.join(avoid[-60:]) or 'yok'}.\n"
        "Konuyu seç ve gönderiyi üret."
    )
    text = ask_llm(user)
    post = _extract_json(text)
    validate(post)
    post = review_post(post)
    post["format"] = fmt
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
- Karakter sınırlarını koru, en az 4 kare kalmalı; kalmıyorsa "reject": true yaz.
Aynı şemada düzeltilmiş JSON döndür ve ekle: "review_notes": ["yaptığın her değişiklik, kısa"], "reject": false.
YALNIZCA JSON döndür."""


def review_post(post: dict) -> dict:
    """İkinci geçiş: modelin kendi çıktısını doğruluk açısından denetlemesi."""
    if not CFG["llm"].get("fact_check", True):
        return post
    text = ask_llm_with(REVIEW, json.dumps(post, ensure_ascii=False))
    checked = _extract_json(text)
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
        if not s.get("title") or not s.get("image_query"):
            raise ValueError(f"Kare {i + 1} eksik")
    if len(post["slides"]) < 4:
        raise ValueError("En az 4 kare gerekli")


def generate_day(formats: list[str]) -> list[dict | None]:
    """Her slot için bir gönderi; üretilemeyen slot None döner (diğerleri yine paylaşılır)."""
    avoid = recent_topics()
    posts: list[dict | None] = []
    for pillar, fmt in zip(pick_pillars(len(formats)), formats):
        for attempt in range(2):
            try:
                post = generate_post(pillar, avoid, fmt)
                avoid.append(post["topic"])
                posts.append(post)
                time.sleep(15)  # ücretsiz kotaları zorlamamak için
                log.info("Üretildi: %s", post["topic"])
                break
            except Exception as e:  # noqa: BLE001
                log.warning("Üretim denemesi %d başarısız (%s): %s", attempt + 1, pillar["id"], e)
        else:
            log.error("%s için gönderi üretilemedi, atlanıyor", pillar["id"])
            posts.append(None)
    if not any(posts):
        raise RuntimeError("Hiç gönderi üretilemedi")
    return posts


def remember(post: dict, date: str) -> None:
    hist = read_json(DATA / "history.json", default=[])
    hist.append({"date": date, "topic": post["topic"], "pillar": post.get("pillar")})
    write_json(DATA / "history.json", hist)
