#!/usr/bin/env python3
"""Erzeugt die S-Meter-Bilder (Zeiger in 48 Stellungen) fuer das VBANRadio-Plugin."""
import math
import os
import sys
from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1] if len(sys.argv) > 1 else "meter"
W, H, SS, N = 360, 220, 3, 48
CX, CY, R = W / 2, 262, 200
A0, SPAN = 140, 100
FACE, INK, RED, HOUSE = (241, 227, 176), (42, 33, 24), (179, 38, 30), (29, 26, 23)
FD = "/usr/share/fonts/truetype/dejavu/"


def font(name, size):
    return ImageFont.truetype(FD + name, size * SS)


def pt(a, r):
    return (CX + r * math.cos(a)) * SS, (CY - r * math.sin(a)) * SS


def ang(f):
    return math.radians(A0 - SPAN * f)


def marks():
    m = []
    for n in range(1, 10):
        m.append((n * (50 / 9) / 100, str(n) if n % 2 else "", n % 2 == 1))
    for db in (10, 20, 30, 40, 50, 60):
        f = (50 + db / 60 * 50) / 100
        m.append((f, "+%d" % db if db % 20 == 0 else "", db % 20 == 0))
    return m


def base():
    img = Image.new("RGB", (W * SS, H * SS), HOUSE)
    d = ImageDraw.Draw(img)
    d.rectangle([6 * SS, 6 * SS, (W - 6) * SS, (H - 6) * SS], fill=FACE,
                outline=(107, 90, 58), width=4 * SS)
    bbox = [(CX - R) * SS, (CY - R) * SS, (CX + R) * SS, (CY + R) * SS]
    d.arc(bbox, 220, 270, fill=INK, width=2 * SS)
    d.arc(bbox, 270, 320, fill=RED, width=4 * SS)
    f_lbl = font("DejaVuSerif-Bold.ttf", 14)
    for f, label, major in marks():
        a = ang(f)
        col = RED if f >= 0.5 else INK
        d.line([pt(a, R), pt(a, R - (16 if major else 9))], fill=col,
               width=(2 if major else 1) * SS)
        if label:
            d.text(pt(a, R - 30), label, font=f_lbl, fill=col, anchor="mm")
    d.text((W / 2 * SS, 46 * SS), "S-METER", font=font("DejaVuSerif-BoldItalic.ttf", 15),
           fill=INK, anchor="mm")
    return img


def frame(img0, i):
    img = img0.copy()
    d = ImageDraw.Draw(img)
    a = ang(i / (N - 1.0))
    tip = pt(a, R - 8)
    piv = (CX * SS, CY * SS)
    d.line([(piv[0] + 3 * SS, piv[1] + 2 * SS), (tip[0] + 3 * SS, tip[1] + 2 * SS)],
           fill=(185, 169, 124), width=3 * SS)
    d.line([piv, tip], fill=(17, 17, 17), width=2 * SS)
    d.rectangle([6 * SS, (H - 30) * SS, (W - 6) * SS, (H - 6) * SS], fill=HOUSE,
                outline=(107, 90, 58), width=4 * SS)
    d.ellipse([(CX - 20) * SS, (H - 46) * SS, (CX + 20) * SS, (H + 10) * SS],
              fill=(17, 17, 17), outline=(68, 68, 68), width=SS)
    return img.resize((W, H), Image.LANCZOS)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    b = base()
    for i in range(N):
        frame(b, i).save(os.path.join(OUT, "meter_%02d.png" % i), optimize=True)
    frame(b, 30).resize((120, 73), Image.LANCZOS).save(
        os.path.join(os.path.dirname(os.path.abspath(OUT)), "plugin.png"))
    print("fertig:", N, "Bilder")
