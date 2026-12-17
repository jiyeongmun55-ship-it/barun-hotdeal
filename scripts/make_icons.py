#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""바른핫딜 앱 아이콘 생성 (홈 화면 추가용 PNG)."""
import os

from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Bold.ttf"
FALLBACK = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons")


def gradient(size, top=(255, 116, 61), bottom=(240, 46, 32)):
    img = Image.new("RGB", (size, size), top)
    draw = ImageDraw.Draw(img)
    for y in range(size):
        t = y / max(1, size - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (size, y)], fill=color)
    return img


def rounded(img, radius_ratio=0.22, inset=0.0):
    size = img.size[0]
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    pad = int(size * inset)
    draw.rounded_rectangle(
        [pad, pad, size - pad - 1, size - pad - 1],
        radius=int(size * radius_ratio),
        fill=255,
    )
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def make(size, radius_ratio=0.22, inset=0.0, glyph_ratio=0.52):
    base = gradient(size)
    canvas = rounded(base, radius_ratio=radius_ratio, inset=inset)

    font_path = FONT if os.path.exists(FONT) else FALLBACK
    font = ImageFont.truetype(font_path, int(size * glyph_ratio))
    draw = ImageDraw.Draw(canvas)
    text = "핫"
    box = draw.textbbox((0, 0), text, font=font)
    x = (size - (box[2] - box[0])) / 2 - box[0]
    y = (size - (box[3] - box[1])) / 2 - box[1] - size * 0.01
    draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))
    return canvas


def main():
    os.makedirs(OUT, exist_ok=True)
    make(180).save(os.path.join(OUT, "apple-touch-icon.png"))
    make(192).save(os.path.join(OUT, "icon-192.png"))
    make(512).save(os.path.join(OUT, "icon-512.png"))
    # maskable: 안전 영역을 남기고 배경을 꽉 채운다
    make(512, radius_ratio=0.0, inset=0.0, glyph_ratio=0.42).save(
        os.path.join(OUT, "icon-maskable-512.png")
    )
    # 파비콘용 작은 크기
    make(32, radius_ratio=0.18).save(os.path.join(OUT, "favicon-32.png"))
    print("아이콘 생성 완료:", OUT)


if __name__ == "__main__":
    main()
