#!/usr/bin/env python3
"""Build assets/demo.gif from the real demo run (samples/closet-photo.png -> tests/runs/demo.md). Needs Pillow.
Run it only after tests/runs/demo.md exists."""
import re
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
W, H, PAD = 900, 560, 26
BG, INK, HEAD, ACC, RED, GREEN, MUTED = (250, 247, 242), (34, 30, 38), (92, 52, 34), (150, 92, 40), (168, 52, 44), (40, 112, 70), (118, 112, 106)
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
f, fb, fh, fs = (ImageFont.truetype(SANS, 17), ImageFont.truetype(BOLD, 17), ImageFont.truetype(BOLD, 24), ImageFont.truetype(SANS, 14))
PILL = "Closet Courtroom  |  closet photo in, 5 outfits out"
FOOT = "Made-up sample data. Real run of the skill."


def clean(s):
    s = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]", "", s)
    return s.replace("**", "").replace("*", "").replace("`", "").strip()


def base(title):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([PAD - 10, 8, W - PAD + 10, 42], 17, fill=HEAD)
    d.text((PAD + 6, 14), PILL, font=fb, fill=(255, 255, 255))
    if title:
        d.text((PAD, 58), title, font=fh, fill=HEAD)
    return im, d


def text_frame(title, lines):
    im, d = base(title)
    y = 100
    for color, bold, text in lines:
        for i, part in enumerate(textwrap.wrap(clean(text), 82) or [""]):
            if y > H - 50:
                break
            d.text((PAD, y), part, font=fb if bold and i == 0 else f, fill=color)
            y += 22
        y += 5
    d.text((PAD, H - 28), FOOT, font=fs, fill=MUTED)
    return im


def section(run, emoji):
    m = re.search(rf"^#+\s*{emoji}[^\n]*\n(.*?)(?=\n#+\s|\Z)", run, re.S | re.M)
    return m.group(1).strip() if m else ""


def main():
    run = (ROOT / "tests" / "runs" / "demo.md").read_text()
    im, d = base(None)
    shot = Image.open(ROOT / "samples" / "closet-photo.png").convert("RGB")
    shot.thumbnail((W - 2 * PAD, H - 110))
    im.paste(shot, ((W - shot.width) // 2, 52))
    d.text((PAD, H - 38), "\"career fair friday, 52F and windy. i have nothing to wear\"", font=fb, fill=INK)
    frames, dur = [im], [3800]
    ruling = [l for l in section(run, "\u2696").splitlines() if l.strip()]
    outfits = [l for l in section(run, "\U0001F457").splitlines() if "Exhibit" in l][:4]
    frames.append(text_frame("The ruling", [(ACC, True, ruling[0] if ruling else "")] + [(INK, False, "")]
                             + [(INK, i == 0, l) for i, l in enumerate(outfits)])); dur.append(9000)
    kd = [l for l in section(run, "\U0001F5C2").splitlines() if l.startswith("- ")]
    frames.append(text_frame("Keep / donate / repair", [(RED if re.search("donat", l, re.I) else GREEN if re.search("repair", l, re.I) else INK, False, l)
                                                        for l in kd[:9]])); dur.append(8000)
    mp = [l for l in section(run, "\U0001F9E9").splitlines() if l.strip()]
    frames.append(text_frame("The missing piece", [(INK, i == 0, l) for i, l in enumerate(mp[:4])]
                             + [(MUTED, False, "It judges clothes, never bodies. Prices are rough bands: check current prices.")])); dur.append(7000)
    out = ROOT / "assets" / "demo.gif"
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=dur, loop=0, optimize=True)
    frames[1].save(ROOT / "assets" / "demo-ruling-frame.png")
    print(out, out.stat().st_size)


if __name__ == "__main__":
    main()
