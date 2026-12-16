#!/usr/bin/env python3
"""cards.json → cards/*.png (1080x1350 텍스트 카드). 상품 사진은 쓰지 않음 (저작권 안전).
사용: python make_cards.py            # cards.json 전부
필요: pip install pillow
"""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1350
BG, INK, GREEN, ACCENT, MUTED, CARD = "#F6F1E7", "#1F2A26", "#2F5D50", "#E8A04B", "#6B6F69", "#FFFFFF"
F = lambda w, s: ImageFont.truetype(os.path.join(HERE, "fonts", f"Pretendard-{w}.otf"), s)


def wrap(d, text, font, maxw):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for ch in para:
            if d.textlength(cur + ch, font=font) <= maxw:
                cur += ch
            else:
                # 단어 중간에서 끊기지 않게 마지막 공백에서 자르기
                cut = cur.rfind(" ")
                if cut > 0:
                    lines.append(cur[:cut]); cur = cur[cut + 1:] + ch
                else:
                    lines.append(cur); cur = ch
        lines.append(cur)
    return lines


def header(d, label):
    d.rounded_rectangle((80, 90, 80 + d.textlength(label, font=F("Bold", 34)) + 56, 150), 30, fill=GREEN)
    d.text((108, 99), label, font=F("Bold", 34), fill="#FFFFFF")


def footer(d, page):
    d.text((80, H - 110), "AD · 쿠팡 파트너스 활동의 일환으로 수수료를 받을 수 있음", font=F("Regular", 26), fill=MUTED)
    d.text((W - 80, H - 110), page, font=F("Medium", 26), fill=MUTED, anchor="ra")


def card1(c, path):
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    header(d, f"자취템 리뷰 정리 · {c['cat']}")
    f = F("ExtraBold", 84)
    lines = wrap(d, c["hook"], f, W - 160)
    y = 300
    for ln in lines:
        d.text((80, y), ln, font=f, fill=INK); y += 112
    y += 40
    d.rectangle((80, y, 200, y + 10), fill=ACCENT)
    y += 60
    d.text((80, y), c["short"], font=F("Bold", 52), fill=GREEN); y += 80
    d.text((80, y), c.get("stat") or f"쿠팡 리뷰 {c['reviews']:,}개 · 5점 {c['five']}%", font=F("Medium", 40), fill=INK)
    d.text((80, H - 200), "자세한 정리는 옆으로 넘겨서 →", font=F("Medium", 34), fill=MUTED)
    footer(d, "1/2")
    im.save(path)


def card2(c, path):
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    header(d, "리뷰에 많이 나온 말")
    y = 210
    for p in c["pros"]:
        d.rounded_rectangle((80, y, W - 80, y + 130), 28, fill=CARD)
        d.ellipse((115, y + 40, 165, y + 90), fill=GREEN)
        d.text((140, y + 65), "✓", font=F("Bold", 34), fill="#FFFFFF", anchor="mm")
        d.text((195, y + 65), p, font=F("Bold", 44), fill=INK, anchor="lm")
        y += 155
    y += 30
    d.text((80, y), "아쉽다는 후기", font=F("Bold", 40), fill=ACCENT); y += 64
    for ln in wrap(d, c["cons_card"], F("Medium", 42), W - 160):
        d.text((80, y), ln, font=F("Medium", 42), fill=INK); y += 58
    y = H - 330
    d.rounded_rectangle((80, y, W - 80, y + 160), 28, fill=GREEN)
    d.text((120, y + 32), c["price_label"], font=F("Medium", 32), fill="#DDE8E3")
    d.text((120, y + 78), c["price_big"], font=F("ExtraBold", 54), fill="#FFFFFF")
    footer(d, "2/2")
    im.save(path)


def card_tip(c, path):
    """일반 글용 팁 카드 1장 (광고 문구 없음)."""
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    header(d, "자취 팁")
    f = F("ExtraBold", 80)
    y = 260
    for ln in wrap(d, c["title"], f, W - 160):
        d.text((80, y), ln, font=f, fill=INK); y += 106
    y += 30
    d.rectangle((80, y, 200, y + 10), fill=ACCENT)
    y += 70
    for i, it in enumerate(c["items"], 1):
        d.rounded_rectangle((80, y, W - 80, y + 120), 28, fill=CARD)
        d.ellipse((112, y + 35, 162, y + 85), fill=GREEN)
        d.text((137, y + 60), str(i), font=F("Bold", 30), fill="#FFFFFF", anchor="mm")
        d.text((192, y + 60), it, font=F("Bold", 42), fill=INK, anchor="lm")
        y += 145
    if c.get("note"):
        d.text((80, y + 20), c["note"], font=F("Medium", 38), fill=GREEN)
    d.text((W - 80, H - 110), "자취연구소", font=F("Bold", 28), fill=MUTED, anchor="ra")
    im.save(path)


def main():
    specs = json.load(open(os.path.join(HERE, "cards.json"), encoding="utf-8"))
    os.makedirs(os.path.join(HERE, "cards"), exist_ok=True)
    for c in specs:
        if c.get("kind") == "tip":
            p = os.path.join(HERE, "cards", f"{c['id']}.png"); card_tip(c, p)
            print("만듦:", os.path.relpath(p, HERE)); continue
        a = os.path.join(HERE, "cards", f"{c['id']}_1.png"); b = os.path.join(HERE, "cards", f"{c['id']}_2.png")
        card1(c, a); card2(c, b)
        print("만듦:", os.path.relpath(a, HERE), os.path.relpath(b, HERE))


if __name__ == "__main__":
    main()
