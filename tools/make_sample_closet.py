#!/usr/bin/env python3
"""Draw samples/closet-photo.png: a made-up closet (two rails, a shelf, a hook, shoes) that matches
samples/closet-photo-inventory.txt, for the photo demo. Needs Pillow."""
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
f, fb, ft = ImageFont.truetype(F, 15), ImageFont.truetype(FB, 15), ImageFont.truetype(FB, 28)
C = {"white": (246, 246, 242), "light blue": (170, 200, 232), "burgundy": (122, 32, 52), "gray": (150, 152, 156),
     "black": (34, 34, 38), "red": (196, 46, 46), "navy": (32, 44, 84), "cream": (226, 214, 190), "denim": (70, 98, 140),
     "lime": (150, 214, 60), "khaki": (196, 176, 130), "wood": (150, 104, 62), "wall": (236, 230, 220), "ink": (60, 58, 64)}
W, H = 1600, 1080
img = Image.new("RGB", (W, H), C["wall"])
d = ImageDraw.Draw(img)


def label(cx, y, text):
    for k, line in enumerate(textwrap.wrap(text, 14)):
        tw = d.textlength(line, font=f)
        d.text((cx - tw / 2, y + k * 18), line, font=f, fill=C["ink"])


def hanger(cx, y):
    d.line([cx, y - 26, cx, y - 14], fill=(110, 110, 116), width=3)
    d.arc([cx - 8, y - 40, cx + 8, y - 22], 180, 360, fill=(110, 110, 116), width=3)
    d.line([cx - 40, y, cx, y - 14, cx + 40, y], fill=(110, 110, 116), width=3)


def top(cx, y, color, length=150, sleeves="long", kind="shirt", stripes=None):
    w = 70
    body = [(cx - w // 2, y), (cx + w // 2, y), (cx + w // 2 + 4, y + length), (cx - w // 2 - 4, y + length)]
    sl = 120 if sleeves == "long" else 46
    d.polygon([(cx - w // 2, y), (cx - w // 2 - 26, y + 10), (cx - w // 2 - 34, y + sl), (cx - w // 2 - 16, y + sl + 4), (cx - w // 2, y + 40)], fill=color, outline=(80, 80, 80))
    d.polygon([(cx + w // 2, y), (cx + w // 2 + 26, y + 10), (cx + w // 2 + 34, y + sl), (cx + w // 2 + 16, y + sl + 4), (cx + w // 2, y + 40)], fill=color, outline=(80, 80, 80))
    d.polygon(body, fill=color, outline=(80, 80, 80))
    if stripes:
        for yy in range(y + 14, y + length, 16):
            d.line([cx - w // 2, yy, cx + w // 2 + 3, yy], fill=stripes, width=5)
    if kind == "shirt":
        d.polygon([(cx - 14, y), (cx, y + 18), (cx + 14, y)], fill=(255, 255, 255), outline=(90, 90, 90))
        for yy in range(y + 30, y + length - 10, 24):
            d.ellipse([cx - 2, yy, cx + 2, yy + 4], fill=(120, 120, 120))
    elif kind == "hoodie":
        d.ellipse([cx - 22, y - 16, cx + 22, y + 22], fill=color, outline=(80, 80, 80))
        d.rectangle([cx - 20, y + length - 60, cx + 20, y + length - 30], outline=(90, 90, 90))
    elif kind in ("blazer", "coat", "cardigan", "jacket"):
        d.line([cx, y + 6, cx, y + length], fill=(20, 20, 20), width=2)
        d.polygon([(cx - 4, y), (cx - 22, y + 50), (cx - 2, y + 70)], fill=tuple(max(0, v - 25) for v in color))
        d.polygon([(cx + 4, y), (cx + 22, y + 50), (cx + 2, y + 70)], fill=tuple(max(0, v - 25) for v in color))
    elif kind == "sweater":
        d.rectangle([cx - w // 2 - 4, y + length - 12, cx + w // 2 + 4, y + length], fill=tuple(max(0, v - 20) for v in color))


def pants(cx, y, color, length=190):
    d.rectangle([cx - 34, y, cx + 34, y + 18], fill=color, outline=(80, 80, 80))
    d.polygon([(cx - 34, y + 18), (cx - 2, y + 18), (cx - 6, y + length), (cx - 36, y + length)], fill=color, outline=(80, 80, 80))
    d.polygon([(cx + 2, y + 18), (cx + 34, y + 18), (cx + 36, y + length), (cx + 6, y + length)], fill=color, outline=(80, 80, 80))


def skirt(cx, y, color):
    d.polygon([(cx - 30, y), (cx + 30, y), (cx + 48, y + 90), (cx - 48, y + 90)], fill=color, outline=(80, 80, 80))
    for xx in range(cx - 44, cx + 48, 14):
        d.line([xx, y, xx, y + 90], fill=(40, 40, 60), width=2)
    for yy in range(y + 12, y + 90, 18):
        d.line([cx - 48, yy, cx + 48, yy], fill=(250, 220, 90), width=2)


def shoe(x, y, color, high=False):
    if high:
        d.rounded_rectangle([x, y - 40, x + 50, y + 30], 10, fill=color, outline=(60, 60, 60))
        d.rounded_rectangle([x, y + 4, x + 96, y + 30], 12, fill=color, outline=(60, 60, 60))
        d.line([x + 2, y + 26, x + 94, y + 26], fill=(250, 250, 250), width=4)
    else:
        d.rounded_rectangle([x, y, x + 96, y + 30], 14, fill=color, outline=(60, 60, 60))
        d.ellipse([x + 4, y - 10, x + 44, y + 14], fill=color, outline=(60, 60, 60))


d.text((40, 24), "my closet (made-up photo mockup)", font=ft, fill=C["ink"])
d.rectangle([20, 70, W - 20, H - 20], outline=C["wood"], width=8)

# upper rail: tops and layers
d.line([40, 120, W - 360, 120], fill=C["wood"], width=8)
upper = [("white button-down", C["white"], "shirt", "long", None), ("light blue dress shirt", C["light blue"], "shirt", "long", None),
         ("burgundy crewneck sweater", C["burgundy"], "sweater", "long", None), ("gray hoodie", C["gray"], "hoodie", "long", None),
         ("red striped tee", C["red"], "tee", "short", C["white"]), ("navy blazer", C["navy"], "blazer", "long", None),
         ("oatmeal cardigan", C["cream"], "cardigan", "long", None), ("black wool coat", C["black"], "coat", "long", None),
         ("denim jacket", C["denim"], "jacket", "long", None), ("lime windbreaker", C["lime"], "jacket", "long", None)]
for k, (name, col, kind, sl, st) in enumerate(upper):
    cx = 100 + k * 116
    hanger(cx, 160)
    top(cx, 160, col, length=230 if kind == "coat" else 150, sleeves=sl, kind=kind, stripes=st)
    label(cx, 400 if kind == "coat" else 330, name)

# lower rail: bottoms
d.line([40, 520, W - 360, 520], fill=C["wood"], width=8)
lower = [("gray wool trousers", C["gray"]), ("black dress pants", C["black"]), ("dark wash jeans", C["denim"]), ("khaki chinos", C["khaki"])]
for k, (name, col) in enumerate(lower):
    cx = 110 + k * 150
    hanger(cx, 560)
    pants(cx, 560, col)
    label(cx, 760, name)
cx = 110 + 4 * 150
hanger(cx, 560)
skirt(cx, 560, C["red"])
label(cx, 660, "plaid mini skirt")

# shelf: folded stack
d.rectangle([W - 330, 300, W - 40, 312], fill=C["wood"])
stack = [("black t-shirt x3", C["black"], 3), ("band tee", C["black"], 1), ("black joggers", C["black"], 1)]
y = 296
for name, col, n in stack:
    y0 = y
    for _ in range(n):
        d.rounded_rectangle([W - 300, y - 22, W - 170, y], 6, fill=col, outline=(90, 90, 90))
        if name == "band tee":
            d.text((W - 262, y - 20), "LOGO", font=fb, fill=(220, 220, 220))
        y -= 24
    d.line([W - 166, (y0 + y) // 2, W - 156, (y0 + y) // 2], fill=C["ink"], width=2)
    d.text((W - 150, (y0 + y) // 2 - 9), name, font=f, fill=C["ink"])

# hook: scarf and tie
d.ellipse([W - 200, 380, W - 186, 394], fill=C["wood"])
d.rectangle([W - 230, 394, W - 206, 560], fill=C["gray"], outline=(90, 90, 90))
d.polygon([(W - 182, 394), (W - 168, 394), (W - 160, 520), (W - 175, 540), (W - 190, 520)], fill=C["navy"], outline=(60, 60, 60))
label(W - 200, 570, "gray scarf + navy tie")

# floor: shoes
d.line([30, 930, W - 30, 930], fill=C["wood"], width=6)
for k, (name, col, high) in enumerate([("black loafers", C["black"], False), ("white sneakers", C["white"], False), ("red high-tops", C["red"], True)]):
    x = 120 + k * 260
    shoe(x, 880, col, high)
    shoe(x + 100, 880, col, high)
    label(x + 98, 940, name)
d.text((40, H - 50), "Made-up sample closet for Closet Courtroom. No real person's clothes.", font=f, fill=(120, 116, 110))
out = ROOT / "samples" / "closet-photo.png"
img.save(out)
print(out, img.size)
