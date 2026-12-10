"""Kurumsal yazı tiplerini (Montserrat, Playfair Display — SIL OFL) Google Fonts deposundan indirip
sabit kalınlıklara çevirir. Dosyalar zaten varsa bir şey yapmaz. Kullanım: python src/fonts.py"""
from __future__ import annotations

import io

import requests
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from common import FONTS, log

BASE = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
SOURCES = {
    "Montserrat": ("montserrat/Montserrat%5Bwght%5D.ttf", {"Medium": 500, "SemiBold": 600, "Bold": 700}),
    "PlayfairDisplay": ("playfairdisplay/PlayfairDisplay%5Bwght%5D.ttf", {"SemiBold": 600, "Bold": 700}),
}


def ensure() -> None:
    FONTS.mkdir(parents=True, exist_ok=True)
    for family, (path, weights) in SOURCES.items():
        missing = {w: v for w, v in weights.items() if not (FONTS / f"{family}-{w}.ttf").exists()}
        if not missing:
            continue
        data = requests.get(BASE + path, timeout=60).content
        for w, v in missing.items():
            instantiateVariableFont(TTFont(io.BytesIO(data)), {"wght": v}).save(FONTS / f"{family}-{w}.ttf")
            log.info("Yazı tipi hazır: %s-%s", family, w)


if __name__ == "__main__":
    ensure()
