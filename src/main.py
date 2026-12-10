"""Gazipaşa Peyzaj Instagram otomasyonu — komut satırı.

  python src/main.py auto                # saatlik: kuyruk yoksa üret, saati gelen gönderi/Reels'i yayınla
  python src/main.py generate [--force]  # bugünün gönderi + Reels'ini üret
  python src/main.py publish-instagram --folder queue/<tarih>/<saat>
  python src/main.py test-instagram      # yayınlanmamış en son içeriği hemen yayınla
  python src/main.py report              # istatistik raporu (data/report.md)
  python src/main.py refresh-ig-token
  python src/main.py preview post.json img_klasoru [--reel]   # API'siz önizleme
"""
from __future__ import annotations

import argparse
import os
import random
import statistics
import time
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

from common import CFG, DATA, QUEUE, log, now, plan_for, read_json, slots_for, write_json


def day_dir(d: datetime) -> Path:
    return QUEUE / d.strftime("%Y-%m-%d")


# ---------- üretim ----------

def render_post(post: dict, folder: Path, image_source) -> list[Path]:
    import render

    folder.mkdir(parents=True, exist_ok=True)
    paths, credits = [], []
    img, credit = image_source(post.get("cover_image_query") or post["slides"][0]["image_query"])
    credits.append(credit)
    paths.append(render.render_cover(img, post["cover_headline"], folder / "00_cover.jpg"))
    total = len(post["slides"])
    for i, s in enumerate(post["slides"], start=1):
        try:
            simg, credit = image_source(s["image_query"])
            credits.append(credit)
        except LookupError as e:
            log.warning("%s — kapak görseli tekrar kullanılıyor", e)
            simg = img
        paths.append(render.render_slide(simg, s["title"], s["text"], i, total, folder / f"{i:02d}.jpg"))
    paths.append(render.render_cta(img, folder / "99_cta.jpg"))
    render.render_story(paths[0], folder / "story.jpg")
    post["credits"] = credits
    return paths


def build_caption(post: dict) -> str:
    B = CFG["brand"]
    photo = sorted({f"{c['photographer']} ({c['provider']})" for c in post.get("credits", []) if c})
    parts = [post["caption"].strip(), ""]
    contact = (f"🌿 {B['name']} · {B.get('slogan', '')}\n{B.get('services', '')}\n"
               f"📍 {B.get('area', '')}\n💬 Projeniz için DM")
    if B.get("phone"):
        contact += f" ya da 📞 {B['phone']}"
    parts += [contact, ""]
    if photo:
        parts.append("📷 Görseller temsilidir: " + ", ".join(photo))
    parts.append("")
    parts.append(" ".join(post["hashtags"][:12]))
    return "\n".join(parts)[:2200]


def cmd_generate(args) -> None:
    from generate import generate_day, remember
    from images import find_image

    today = now()
    d = day_dir(today)
    if d.exists() and any(d.glob("*/post.json")) and not args.force:
        log.info("Bugünün kuyruğu zaten var: %s", d)
        return
    plan = plan_for(today)
    posts = generate_day([p["format"] for p in plan])
    used: set[str] = set()
    for slot, post in zip(plan, posts):
        if not post:
            continue
        folder = d / slot["time"].replace(":", "")
        source = (lambda q, pl=post.get("pillar"): find_image(q, used, pl))
        try:
            if post["format"] == "reel":
                import reel

                reel.render_reel(post, folder, source)
            else:
                render_post(post, folder, source)
        except Exception as e:  # noqa: BLE001
            log.error("%s slotu çizilemedi: %s", slot["time"], e)
            continue
        post["final_caption"] = build_caption(post)
        post.update({"slot": slot["time"], "approved": not CFG["require_approval"], "instagram": None,
                     "ai_generated": False})
        write_json(folder / "post.json", post)
        if CFG["require_approval"]:
            import approval

            post["issue"] = approval.open_issue(folder, post)
            write_json(folder / "post.json", post)
        remember(post, today.strftime("%Y-%m-%d"))
        log.info("%s %s hazır: %s", slot["time"], post["format"], post["cover_headline"])


# ---------- yayın ----------

def due_item(window_min: int = 45) -> Path | None:
    t = now()
    best, best_gap = None, None
    for slot in slots_for(t):
        h, m = map(int, slot.split(":"))
        slot_dt = t.replace(hour=h, minute=m, second=0, microsecond=0)
        gap = abs((t - slot_dt).total_seconds()) / 60
        folder = day_dir(t) / slot.replace(":", "")
        meta = read_json(folder / "post.json")
        if meta and not meta.get("instagram") and gap <= window_min and (best_gap is None or gap < best_gap):
            best, best_gap = folder, gap
    return best


def upload_all(folder: Path) -> list[str]:
    from storage import upload

    key_prefix = f"{folder.parent.name}/{folder.name}"
    urls = []
    for p in sorted(folder.glob("*.jpg")):
        if p.name == "story.jpg":
            continue
        urls.append(upload(p, f"{key_prefix}/{p.name}"))
    return urls


def cmd_publish_instagram(args) -> None:
    import publish_instagram as ig
    from storage import upload

    if not CFG["instagram"]["enabled"]:
        return
    folder = Path(args.folder) if args.folder else due_item()
    if not folder:
        log.info("Şu an yayınlanacak Instagram gönderisi yok.")
        return
    meta = read_json(folder / "post.json")
    if not meta.get("approved"):
        log.warning("%s onaylanmamış, atlanıyor (post.json içinde approved: true yap).", folder)
        return
    if not args.no_jitter:
        delay = random.randint(0, CFG["jitter_minutes"] * 2)
        log.info("%d dk bekleniyor (doğal görünüm)", delay)
        time.sleep(delay * 60)
    prefix = f"{folder.parent.name}/{folder.name}"
    if meta.get("format") == "reel":
        video_url = upload(folder / "reel.mp4", f"{prefix}/reel.mp4")
        cover_url = upload(folder / "cover.jpg", f"{prefix}/cover.jpg")
        media_id = ig.publish_reel(video_url, meta["final_caption"], cover_url)
        meta["instagram"] = {"media_id": media_id, "published_at": now().isoformat(),
                             "permalink": ig.permalink(media_id), "video_url": video_url}
    else:
        urls = upload_all(folder)
        media_id = ig.publish_carousel(urls, meta["final_caption"], meta.get("ai_generated", False))
        meta["instagram"] = {"media_id": media_id, "published_at": now().isoformat(),
                             "permalink": ig.permalink(media_id), "image_urls": urls}
    write_json(folder / "post.json", meta)
    if CFG["instagram"].get("post_story"):
        try:
            if meta.get("format") == "reel":
                meta["instagram"]["story_id"] = ig.publish_story_video(meta["instagram"]["video_url"])
            else:
                story_url = upload(folder / "story.jpg", f"{prefix}/story.jpg")
                meta["instagram"]["story_id"] = ig.publish_story(story_url)
            write_json(folder / "post.json", meta)
        except Exception as e:  # noqa: BLE001
            log.warning("Hikaye paylaşılamadı: %s", e)
    if meta.get("issue"):
        import approval

        approval.close_issue(meta["issue"], f"✅ Paylaşıldı: {meta['instagram'].get('permalink', '')}", "paylasildi")


def next_due(now_dt=None) -> Path | None:
    """Saati gelmiş (ya da geçmiş) ve henüz yayınlanmamış en erken gönderi. Gecikmeli çalışmaya dayanıklı."""
    t = now_dt or now()
    d = day_dir(t)
    for slot in slots_for(t):
        h, m = map(int, slot.split(":"))
        if t < t.replace(hour=h, minute=m, second=0, microsecond=0):
            continue
        folder = d / slot.replace(":", "")
        meta = read_json(folder / "post.json")
        if meta and not meta.get("instagram") and meta.get("approved") and not meta.get("rejected"):
            return folder
    return None


def cmd_auto(args) -> None:
    """Saatlik tetikleyici: bugünün kuyruğu yoksa üret, sonra saati gelmiş tek bir gönderiyi yayınla."""
    import types

    d = day_dir(now())
    if not (d.exists() and any(d.glob("*/post.json"))):
        log.info("Bugünün kuyruğu yok, üretiliyor")
        cmd_generate(types.SimpleNamespace(force=False))
    import approval

    approval.sync(day_dir(now()))
    approval.expire_old(day_dir(now()), QUEUE)
    if not CFG["instagram"]["enabled"] or not os.environ.get("IG_ACCESS_TOKEN"):
        log.info("Instagram bağlı değil, yayın atlandı")
        return
    folder = next_due()
    if not folder:
        log.info("Saati gelmiş gönderi yok")
        return
    cmd_publish_instagram(types.SimpleNamespace(folder=str(folder), no_jitter=args.no_jitter))


def cmd_test_instagram(args) -> None:
    """Bağlantı testi: en son kuyruktaki yayınlanmamış ilk gönderiyi hemen yayınla."""
    import types

    for meta_path in sorted(QUEUE.glob("*/*/post.json"), reverse=True):
        meta = read_json(meta_path)
        if not meta.get("instagram"):
            cmd_publish_instagram(types.SimpleNamespace(folder=str(meta_path.parent), no_jitter=True))
            return
    log.info("Yayınlanmamış gönderi yok")


# ---------- ölçüm ----------

def cmd_report(args) -> None:
    import publish_instagram as ig

    rows = read_json(DATA / "metrics.json", default={})
    for meta_path in QUEUE.glob("*/*/post.json"):
        meta = read_json(meta_path)
        info = meta.get("instagram") or {}
        mid = info.get("media_id")
        if not mid:
            continue
        age = now() - datetime.fromisoformat(info["published_at"])
        if age < timedelta(hours=24) or (mid in rows and age > timedelta(days=8)):
            continue
        try:
            stats = ig.insights(mid)
        except Exception as e:  # noqa: BLE001
            log.warning("İstatistik alınamadı %s: %s", mid, e)
            continue
        weekday = datetime.fromisoformat(info["published_at"]).weekday()
        rows[mid] = {"format": meta.get("format", "carousel"), "slot": meta["slot"], "weekend": weekday >= 5, "pillar": meta.get("pillar"),
                     "topic": meta["topic"], "date": meta_path.parent.parent.name, **stats}
    write_json(DATA / "metrics.json", rows)

    lines = ["# Haftalık performans raporu", "", f"Güncelleme: {now():%Y-%m-%d %H:%M}", "",
             "| Slot | Gönderi | Ort. erişim | Ort. kaydetme | Kaydetme/erişim |", "|---|---|---|---|---|"]
    by_slot: dict[str, list[dict]] = {}
    for r in rows.values():
        by_slot.setdefault(("HS " if r["weekend"] else "Hİ ") + r["slot"], []).append(r)
    scores = {}
    for slot, items in sorted(by_slot.items()):
        reach = statistics.mean(i.get("reach", 0) for i in items)
        saved = statistics.mean(i.get("saved", 0) for i in items)
        rate = saved / reach if reach else 0
        scores[slot] = reach
        lines.append(f"| {slot} | {len(items)} | {reach:,.0f} | {saved:,.0f} | %{rate * 100:.1f} |")
    by_fmt: dict[str, list[int]] = {}
    for r in rows.values():
        by_fmt.setdefault(r.get("format", "carousel"), []).append(r.get("reach", 0))
    lines += ["", "| Biçim | Gönderi | Ort. erişim |", "|---|---|---|"]
    lines += [f"| {f} | {len(v)} | {statistics.mean(v):,.0f} |" for f, v in sorted(by_fmt.items())]
    by_pillar: dict[str, list[int]] = {}
    for r in rows.values():
        by_pillar.setdefault(r.get("pillar") or "?", []).append(r.get("reach", 0))
    lines += ["", "| Sütun | Ort. erişim |", "|---|---|"]
    lines += [f"| {p} | {statistics.mean(v):,.0f} |" for p, v in sorted(by_pillar.items(), key=lambda x: -statistics.mean(x[1]))]
    if len(scores) >= 2 and sum(len(v) for v in by_slot.values()) >= 20:
        worst = min(scores, key=scores.get)
        best = max(scores, key=scores.get)
        if scores[worst] < 0.6 * scores[best]:
            lines += ["", f"**Öneri:** {worst} slotu en iyi slotun %60'ının altında. "
                          "config.yaml > schedule içinde bu slotu 1 saat kaydırmayı dene."]
    # Sabitleme önerisi: kaydetme oranı en yüksek 3 gönderi (Instagram API sabitlemeye izin vermez)
    perms = {}
    for meta_path in QUEUE.glob("*/*/post.json"):
        m = read_json(meta_path)
        if m.get("instagram"):
            perms[m["instagram"]["media_id"]] = m["instagram"].get("permalink", "")
    ranked = sorted(rows.items(), key=lambda kv: (kv[1].get("saved", 0) + kv[1].get("shares", 0)) /
                    max(kv[1].get("reach", 1), 1), reverse=True)[:3]
    if ranked:
        lines += ["", "## Profilde sabitlenecek 3 gönderi", "Kaydetme + paylaşım oranı en yüksek olanlar. "
                  "Instagram'da gönderiyi aç → ⋯ → Profilinde sabitle.", ""]
        lines += [f"{i}. {r['topic']} — {perms.get(mid, '')}" for i, (mid, r) in enumerate(ranked, 1)]
    (DATA / "report.md").write_text("\n".join(lines), encoding="utf-8")
    log.info("Rapor yazıldı: data/report.md")


def cmd_refresh_ig_token(args) -> None:
    import publish_instagram as ig

    print(ig.refresh_token())


def cmd_preview(args) -> None:
    """API olmadan önizleme: post.json + yerel görsel klasörü (jpg/png sırayla kullanılır)."""
    post = read_json(Path(args.post))
    images = sorted(p for p in Path(args.images).iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    it = iter(images * 10)

    def local(_q):
        p = next(it)
        return Image.open(p).convert("RGB"), {"provider": "yerel", "photographer": p.stem, "url": ""}

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.reel:
        import reel

        reel.render_reel(post, out, local)
    else:
        render_post(post, out, local)
    post["final_caption"] = build_caption(post)
    (out / "caption.txt").write_text(post["final_caption"], encoding="utf-8")
    log.info("Önizleme hazır: %s", out)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate"); g.add_argument("--force", action="store_true"); g.set_defaults(fn=cmd_generate)
    p = sub.add_parser("publish-instagram"); p.add_argument("--folder"); p.add_argument("--no-jitter", action="store_true")
    p.set_defaults(fn=cmd_publish_instagram)
    sub.add_parser("report").set_defaults(fn=cmd_report)
    a = sub.add_parser("auto"); a.add_argument("--no-jitter", action="store_true"); a.set_defaults(fn=cmd_auto)
    sub.add_parser("test-instagram").set_defaults(fn=cmd_test_instagram)
    sub.add_parser("refresh-ig-token").set_defaults(fn=cmd_refresh_ig_token)
    v = sub.add_parser("preview"); v.add_argument("post"); v.add_argument("images"); v.add_argument("--out", default="preview")
    v.add_argument("--reel", action="store_true")
    v.set_defaults(fn=cmd_preview)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
