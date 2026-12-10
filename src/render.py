"""Gazipaşa Peyzaj gönderi şablonu: 1080x1350 JPEG kareler + hikaye."""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from common import CFG, FONTS

B = CFG["brand"]
W, H = CFG["render"]["width"], CFG["render"]["height"]
PAD = 72


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


ACCENT, BG, TEXT = _hex(B["accent"]), _hex(B["background"]), _hex(B["text"])
BEIGE, DARK = _hex(B.get("beige", "#E5DDCA")), _hex(B.get("dark", "#282828"))

# Kurumsal yazı tipleri: başlık Playfair Display, gövde Montserrat, yedek Inter.
FONT_MAP = {
    "ExtraBold": ["PlayfairDisplay-Bold.ttf", "Inter-ExtraBold.otf"],
    "Serif": ["PlayfairDisplay-SemiBold.ttf", "Inter-Bold.otf"],
    "Bold": ["Montserrat-Bold.ttf", "Inter-Bold.otf"],
    "SemiBold": ["Montserrat-SemiBold.ttf", "Inter-SemiBold.otf"],
    "Medium": ["Montserrat-Medium.ttf", "Inter-Medium.otf"],
}
FONT_DIRS = [FONTS, Path("/usr/share/fonts/opentype/inter")]


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    for name in FONT_MAP.get(weight, [f"Inter-{weight}.otf"]):
        for d in FONT_DIRS:
            if (d / name).exists():
                return ImageFont.truetype(str(d / name), size)
    raise FileNotFoundError("Yazı tipi bulunamadı (assets/fonts ya da fonts-inter)")


def cover_crop(img: Image.Image) -> Image.Image:
    return ImageOps.fit(img, (W, H), method=Image.LANCZOS, centering=(0.5, 0.4))


def gradient(img: Image.Image, start: float = 0.35, strength: int = 245) -> Image.Image:
    """Alttan yukarı koyulaşan degrade; yazının her fotoğrafta okunmasını sağlar."""
    overlay = Image.new("L", (1, H))
    for y in range(H):
        t = max(0.0, (y / H - start) / (1 - start))
        overlay.putpixel((0, y), int(strength * (t ** 1.4)))
    mask = overlay.resize((W, H))
    dark = Image.new("RGB", (W, H), BG)
    return Image.composite(dark, img, mask)


def tokens(text: str) -> list[tuple[str, bool]]:
    """'Dünyanın *en soğuk* köyü' -> [(Dünyanın,False),(en,True),(soğuk,True),(köyü,False)]"""
    out = []
    for part in re.split(r"(\*[^*]+\*)", text):
        if not part:
            continue
        hl = part.startswith("*") and part.endswith("*")
        words = part.strip("*").split()
        if words and out and not hl and not part[0].isspace():
            # "*iki model*:" -> ":" bir önceki kelimeye yapışık kalsın
            prev, prev_hl = out.pop()
            out.append((prev + words.pop(0), prev_hl))
        for w in words:
            out.append((w, hl))
    return out


def wrap(words: list[tuple[str, bool]], f: ImageFont.FreeTypeFont, max_w: int):
    lines, line = [], []
    space = f.getlength(" ")
    for w in words:
        trial = sum(f.getlength(x[0]) for x in line) + space * len(line) + f.getlength(w[0])
        if line and trial > max_w:
            lines.append(line)
            line = []
        line.append(w)
    if line:
        lines.append(line)
    return lines


def fit_text(text: str, weight: str, max_size: int, min_size: int, max_w: int, max_lines: int):
    words = tokens(text)
    for size in range(max_size, min_size - 1, -4):
        f = font(weight, size)
        lines = wrap(words, f, max_w)
        if len(lines) <= max_lines:
            return f, lines
    f = font(weight, min_size)
    return f, wrap(words, f, max_w)


def draw_lines(d: ImageDraw.ImageDraw, lines, f, x: int, y_bottom: int, leading: float = 1.12) -> int:
    """Satırları alttan hizalı çizer, ilk satırın y'sini döner."""
    lh = int(f.size * leading)
    y = y_bottom - lh * len(lines)
    top = y
    space = f.getlength(" ")
    for line in lines:
        cx = x
        for w, hl in line:
            d.text((cx, y), w, font=f, fill=BEIGE if hl else TEXT)
            cx += f.getlength(w) + space
        y += lh
    return top


def brand_layer(d: ImageDraw.ImageDraw, page: str | None, cover: bool) -> None:
    # üst vurgu bandı
    d.rectangle([0, 0, W, 8], fill=ACCENT)
    # logo
    r = 44
    cx, cy = PAD + r - 16, PAD + r - 16
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BEIGE)
    lf = font("ExtraBold", 36)
    d.text((cx, cy), B["logo_text"], font=lf, fill=BG, anchor="mm")
    d.text((cx + r + 18, cy), B["name"], font=font("Bold", 26), fill=TEXT, anchor="lm",
           stroke_width=2, stroke_fill=BG)
    if page:
        pf = font("Bold", 28)
        tw = pf.getlength(page) + 36
        x1 = W - PAD + 16
        d.rounded_rectangle([x1 - tw, cy - 24, x1, cy + 24], radius=24, fill=BG)
        d.text((x1 - tw / 2, cy), page, font=pf, fill=TEXT, anchor="mm")
    # alt satır
    sf = font("Medium", 26)
    d.text((PAD, H - 56), B["handle"], font=sf, fill=(200, 200, 200), anchor="ls")
    hint = "Kaydır  →" if cover else ""
    if hint:
        d.text((W - PAD, H - 56), hint, font=font("Bold", 28), fill=BEIGE, anchor="rs")


def render_cover(img: Image.Image, headline: str, out: Path) -> Path:
    base = gradient(cover_crop(img), start=0.3)
    d = ImageDraw.Draw(base)
    f, lines = fit_text(headline, "ExtraBold", 92, 60, W - 2 * PAD, 4)
    top = draw_lines(d, lines, f, PAD, H - 120)
    d.rectangle([PAD, top - 34, PAD + 120, top - 24], fill=ACCENT)
    brand_layer(d, None, cover=True)
    base.save(out, "JPEG", quality=92, optimize=True)
    return out


def render_slide(img: Image.Image, title: str, text: str, idx: int, total: int, out: Path) -> Path:
    base = gradient(cover_crop(img), start=0.25, strength=250)
    d = ImageDraw.Draw(base)
    bf, blines = fit_text(text, "Medium", 40, 32, W - 2 * PAD, 5)
    body_top = draw_lines(d, blines, bf, PAD, H - 120, leading=1.3)
    tf, tlines = fit_text(f"*{idx}.* {title}", "ExtraBold", 72, 48, W - 2 * PAD, 3)
    draw_lines(d, tlines, tf, PAD, body_top - 24)
    brand_layer(d, f"{idx}/{total}", cover=False)
    base.save(out, "JPEG", quality=92, optimize=True)
    return out


def render_cta(img: Image.Image, out: Path) -> Path:
    base = cover_crop(img).filter(ImageFilter.GaussianBlur(28))
    base = Image.blend(base, Image.new("RGB", (W, H), BG), 0.72)
    d = ImageDraw.Draw(base)
    draw_contact(d, W, H)
    brand_layer(d, None, cover=False)
    base.save(out, "JPEG", quality=92, optimize=True)
    return out


def draw_contact(d: ImageDraw.ImageDraw, w: int, h: int, cy: int | None = None) -> None:
    """İletişim bloğu: slogan + 'Projeniz için bize yazın' + hizmetler + DM/telefon."""
    cy = cy if cy is not None else h // 2
    d.text((w / 2, cy - 250), B.get("slogan", ""), font=font("Serif", 40), fill=BEIGE, anchor="mm")
    d.line([w / 2 - 60, cy - 200, w / 2 + 60, cy - 200], fill=ACCENT, width=3)
    f1 = font("ExtraBold", 84)
    d.text((w / 2, cy - 120), "Projeniz için", font=f1, fill=TEXT, anchor="mm")
    d.text((w / 2, cy - 20), "bize yazın.", font=f1, fill=BEIGE, anchor="mm")
    f2 = font("Medium", 34)
    y = cy + 80
    for line in [B.get("services", ""), B.get("area", "")]:
        if line:
            d.text((w / 2, y), line, font=f2, fill=(222, 226, 216), anchor="mm")
            y += 54
    y += 40
    contact = f"DM: {B['handle']}" + (f"   ·   {B['phone']}" if B.get("phone") else "")
    bf = font("Bold", 38)
    tw = bf.getlength(contact) + 80
    d.rounded_rectangle([w / 2 - tw / 2, y - 42, w / 2 + tw / 2, y + 42], radius=42, fill=BEIGE)
    d.text((w / 2, y), contact, font=bf, fill=BG, anchor="mm")


def render_story(cover_path: Path, out: Path) -> Path:
    """1080x1920 hikaye: kapak ortada, üstte 'Yeni gönderi' etiketi."""
    story = Image.new("RGB", (1080, 1920), BG)
    cover = Image.open(cover_path).resize((960, 1200))
    story.paste(cover, (60, 360))
    d = ImageDraw.Draw(story)
    d.rounded_rectangle([60, 220, 520, 310], radius=45, fill=BEIGE)
    d.text((290, 265), "YENİ GÖNDERİ", font=font("Bold", 36), fill=BG, anchor="mm")
    d.text((540, 1660), "Tamamı profilde, kaydırarak okuyun", font=font("Bold", 40), fill=TEXT, anchor="mm")
    d.text((540, 1740), B.get("slogan", ""), font=font("Serif", 36), fill=BEIGE, anchor="mm")
    story.save(out, "JPEG", quality=90)
    return out
