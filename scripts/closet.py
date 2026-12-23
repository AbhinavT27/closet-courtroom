#!/usr/bin/env python3
"""Closet Courtroom: a closet inventory + an event + the weather -> 5 outfits, keep/donate/repair verdicts, the missing piece.

Usage:
  python3 scripts/closet.py --inventory .closet/inventory.txt --event "career fair" --weather "52F windy"
  python3 scripts/closet.py --inventory .closet/inventory.txt --event "career fair, 52F and windy"
  python3 scripts/closet.py --demo

Inventory: one item per line. Fields separated by | (or tabs, ; or commas), in this order when there's no header:
  name | type | color | pattern | formality 1-5 | warmth 1-5 | condition | last worn | fits
Only the name is required: type, color and pattern are read from it ("navy wool blazer") and formality/warmth
default from the garment type. Mark anything you're unsure of with [?]. Writes .closet/plan.json, prints a digest.
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF = ROOT / "references"
G = json.loads((REF / "garments.json").read_text(encoding="utf-8"))
EVENTS = json.loads((REF / "events.json").read_text(encoding="utf-8"))
STAPLES = json.loads((REF / "staples.json").read_text(encoding="utf-8"))["staples"]

GOOD = 75           # an outfit the court would sign off on
MIN_SCORE = 50      # below this it isn't shown as an outfit at all
MAX_SHARED = 2      # no two outfits share more than 2 pieces
MAX_USES = 3        # a top, bottom, dress or mid layer shows up in at most 3 of the 5 (coats and shoes can repeat)
STYLE_GATED = {"skirt", "dress", "sundress", "cocktail dress", "flats", "heels"}  # only suggested if the closet already has these kinds
STALE_MONTHS = 12   # not worn in this long -> donate (unless formalwear or it's in today's outfits)
KEEP_LIMIT = {"top": 2, "bottom": 2}  # identical items kept per type+color+pattern; 1 for everything else
TONE = {"neutral": 0.0, "soft": 0.5, "loud": 1.0}
LEVEL = {int(k): v for k, v in EVENTS["levels"].items()}
LABELS = ["Exhibit A", "Exhibit B", "Exhibit C", "Exhibit D", "Exhibit E"]
NUMWORD = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
           "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "couple of": 2, "few": 3}
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
SEASON_MONTH = {"spring": 4, "summer": 7, "fall": 10, "autumn": 10, "winter": 1}

COND_GOOD = ["good", "great", "new", "like new", "brand new", "ok", "okay", "fine", "excellent", "mint", "fair", "nwt", "faded", "wrinkled"]
COND_REPAIR = ["missing button", "loose button", "lost button", "broken zipper", "zipper broken", "stuck zipper", "needs hemming",
               "needs a hem", "needs hem", "hem down", "falling hem", "loose seam", "split seam", "torn seam", "ripped seam",
               "small hole", "tiny hole", "hole", "pilling", "pilled", "scuffed", "scuffs", "snag", "snagged", "loose thread",
               "broken strap", "worn sole", "worn heel", "heel worn", "needs polish", "needs dry cleaning", "needs tailoring", "lint"]
COND_WORN_OUT = ["stained", "stain", "stains", "holes", "big hole", "huge hole", "torn", "ripped", "worn out", "worn-out",
                 "falling apart", "threadbare", "frayed", "stretched out", "yellowed", "moth-eaten", "moth holes", "sole coming off",
                 "broken", "destroyed", "ruined"]
FIT_NO = ["doesn't fit", "doesnt fit", "does not fit", "don't fit", "dont fit", "too small", "too tight", "tight", "shrunk",
          "too short", "fits: no", "fits no", "fit: no", "fit no", "fits? no", "no longer fits", "fits=no", "fit=no"]
FIT_TAILOR = ["too big", "too long", "too loose", "loose", "a bit big", "slightly big", "needs taking in", "baggy waist"]
FIT_YES = ["fits", "fits well", "fits great", "fits: yes", "fits yes", "fit: yes", "fit yes", "fits? yes", "fits=yes", "fit=yes", "fit ok", "fits ok"]
DEFAULT_ORDER = ["name", "type", "color", "pattern", "formality", "warmth", "condition", "last_worn", "fits"]
HEADER_WORDS = {"name": "name", "item": "name", "piece": "name", "type": "type", "category": "type", "kind": "type",
                "color": "color", "colour": "color", "pattern": "pattern", "print": "pattern", "formality": "formality",
                "formal": "formality", "warmth": "warmth", "warm": "warmth", "condition": "condition", "state": "condition",
                "last worn": "last_worn", "worn": "last_worn", "last wear": "last_worn", "fits": "fits", "fit": "fits",
                "fits?": "fits", "notes": "notes", "note": "notes"}


class ClosetError(ValueError):
    pass


# ---------------------------------------------------------------- vocab lookups

def _variants(alias):
    out = {alias}
    if not alias.endswith("s"):
        out.add(alias + ("es" if alias.endswith(("sh", "ch", "x")) else "s"))
    return out


def _table(entries):
    rows = []
    for canon, aliases in entries:
        for a in aliases:
            for v in _variants(a.lower()):
                rows.append((re.compile(rf"(?<![a-z0-9]){re.escape(v)}(?![a-z0-9])"), canon, v))
    return rows


# Footwear said in the singular or by a common nickname ("a black slide", "tan boot", "clog") is still shoes. Kept here, not in
# garments.json, so the reply checker doesn't start treating words like "boot" or "heel" in ordinary sentences as garments.
FOOTWEAR_EXTRA = {
    "sandals": ["sandal", "slide", "pool slide", "shower slide", "flip-flop", "flip flop", "thong sandal", "slipper", "house slipper"],
    "sneakers": ["trainer", "tennis shoe", "high-top", "high top", "low-top", "slip-on", "slip on"],
    "running shoes": ["running shoe", "gym shoe", "athletic shoe"],
    "loafers": ["penny loafer", "boat shoe"],
    "dress shoes": ["dress shoe", "oxford shoe", "brogue", "derby shoe", "monk strap"],
    "ankle boots": ["ankle boot", "chelsea boot", "bootie", "chukka boot", "chukka", "desert boot"],
    "boots": ["boot", "combat boot", "work boot", "knee boot", "knee-high boot", "cowboy boot"],
    "rain boots": ["rain boot", "snow boot", "hiking boot", "duck boot", "wellie", "welly"],
    "flats": ["ballet flat", "espadrille"],
    "heels": ["heel", "pump", "kitten heel", "block heel", "stiletto", "wedge", "slingback"],
    "mules": ["mule", "clog"],
    "shoes": ["shoe"],
}
TYPE_TABLE = _table([(k, v["aliases"] + [k] + FOOTWEAR_EXTRA.get(k, [])) for k, v in G["types"].items()])
COLOR_TABLE = _table([(k, v["aliases"] + [k] + (["khakis"] if k == "beige" else [])) for k, v in G["colors"].items()])
PATTERN_TABLE = _table([(k, v) for k, v in G["patterns"].items()])


def _matches(text, table):
    t = text.lower()
    found = [(m.start(), m.end(), canon) for rx, canon, _ in table for m in rx.finditer(t)]
    keep = [f for f in found if not any(o[0] <= f[0] and f[1] <= o[1] and (o[1] - o[0]) > (f[1] - f[0]) for o in found)]
    return sorted(set(keep))


def find_type(text):
    """The garment word, preferring the rightmost (the head noun: 'denim jacket' is a jacket)."""
    ms = _matches(text, TYPE_TABLE)
    if not ms:
        return None
    return max(ms, key=lambda m: (m[1], m[1] - m[0]))[2]


def shoe_word(text):
    """The footwear word itself, normalized: 'shower slide' -> 'slides', 'flip flop' -> 'flip-flops'. Slides and flip-flops are
    both 'sandals' to the scorer, but a pair of each is not a duplicate."""
    t = text.lower()
    found = [(m.end(), m.end() - m.start(), v) for rx, canon, v in TYPE_TABLE if G["types"][canon]["slot"] == "shoes" for m in rx.finditer(t)]
    if not found:
        return None
    alias = max(found)[2]
    if "flip" in alias:
        return "flip-flops"
    w = alias.split()[-1]
    return w if w.endswith("s") else w + "s"


def find_colors(text):
    ms = _matches(text, COLOR_TABLE)
    seen = []
    for m in ms:
        if m[2] not in seen:
            seen.append(m[2])
    return seen


def find_pattern(text):
    ms = [m for m in _matches(text, PATTERN_TABLE) if m[2] != "solid"]
    return ms[0][2] if ms else None


def phrase_in(text, phrases):
    t = text.lower()
    hits = [p for p in phrases if re.search(rf"(?<![a-z]){re.escape(p)}(?![a-z])", t)]
    return max(hits, key=len) if hits else None


# ---------------------------------------------------------------- parsing the inventory

def months_since(text, today):
    """'2 years ago', 'last week', '2025-06', 'Mar 2025', 'never', '14mo' -> (months, approx). None if not a date."""
    t = text.lower().strip()
    t = re.sub(r"^(?:last worn|last wear|worn|lw)\s*[:=]?\s*", "", t)
    if not t:
        return None
    if re.search(r"\bnever\b|tags? (?:still )?on|\bnwt\b", t):
        return (999, False)
    if re.search(r"\b(?:today|yesterday|this week|last week|recently|this month|few days ago|days ago)\b", t):
        return (0, False)
    if re.search(r"\blast month\b", t):
        return (1, False)
    if re.search(r"\b(?:over|more than|1\+|a year\+|over one)\s*(?:a |one )?(?:year|yr)\b|\byears ago\b(?<!\d years ago)", t) and not re.search(r"\d", t):
        return (13, True)
    m = re.search(r"\b(\d+|" + "|".join(NUMWORD) + r")\s*(day|week|wk|month|mo|year|yr|y|m)s?\b(?:\s*ago)?", t)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else NUMWORD[m.group(1)]
        unit = m.group(2)
        mo = {"day": n / 30, "week": n / 4.3, "wk": n / 4.3, "month": n, "mo": n, "m": n, "year": 12 * n, "yr": 12 * n, "y": 12 * n}[unit]
        return (int(mo), False)
    m = re.search(r"\blast (spring|summer|fall|autumn|winter|year)\b", t)
    if m:
        if m.group(1) == "year":
            return (12, True)
        mo = (today.month - SEASON_MONTH[m.group(1)]) % 12
        return (mo + 12 if mo < 3 else mo, True)
    m = re.search(r"\b(20\d\d|19\d\d)[-/.](\d{1,2})(?:[-/.]\d{1,2})?\b", t) or None
    if m:
        y, mth = int(m.group(1)), int(m.group(2))
    else:
        m = re.search(r"\b(\d{1,2})[/.-](20\d\d)\b", t)
        if m:
            mth, y = int(m.group(1)), int(m.group(2))
        else:
            m = re.search(r"\b(" + "|".join(MONTHS) + r")[a-z]*\.?\s*,?\s*(20\d\d)\b", t)
            if m:
                mth, y = MONTHS[m.group(1)], int(m.group(2))
            else:
                m = re.search(r"\b(?:in |since )?(20\d\d)\b", t)
                if not m:
                    return None
                y, mth = int(m.group(1)), 6
                diff = (today.year - y) * 12 + today.month - mth
                return (max(0, diff), True)
    if not 1 <= mth <= 12:
        return None
    return (max(0, (today.year - y) * 12 + today.month - mth), False)


def _clean_cell(s):
    return re.sub(r"\s+", " ", s.replace("[?]", " ").replace("**", "")).strip(" -*:\u2022")


def split_fields(line):
    s = re.sub(r"^\s*(?:[-*\u2022\u00b7]|\d+[.)])\s+", "", line.strip())
    if "|" in s:
        parts = s.strip().strip("|").split("|")
    elif "\t" in s:
        parts = s.split("\t")
    elif ";" in s:
        parts = s.split(";")
    elif s.count(",") >= 2:
        parts = s.split(",")
    elif re.search(r"\s[-\u2013\u2014]\s", s):
        parts = re.split(r"\s[-\u2013\u2014]\s", s)
    else:
        parts = [s]
    return [p.strip() for p in parts]


def is_header(fields):
    hits = sum(1 for f in fields if f.strip().lower().rstrip(":") in HEADER_WORDS)
    return len(fields) >= 3 and hits >= 3


def classify(cell, today):
    """Guess what a field holds when there's no header. Returns (key, value) or (None, cell)."""
    c = cell.lower().strip()
    if not c or c in {"-", "n/a", "na", "?", "none", "unknown"}:
        return (None, None)
    m = re.match(r"^(?:formality|formal|form|f)\s*[:=]?\s*([1-5])(?:\s*/\s*5)?$", c)
    if m:
        return ("formality", int(m.group(1)))
    m = re.match(r"^(?:warmth|warm|w)\s*[:=]?\s*([0-5])(?:\s*/\s*5)?$", c)
    if m:
        return ("warmth", int(m.group(1)))
    for key, phrases in (("fits", FIT_NO), ("fits", FIT_TAILOR), ("fits", FIT_YES)):
        p = phrase_in(c, phrases)
        if p and (len(p) >= len(c) - 12 or c.startswith("fit")):
            return ("fits", {id(FIT_NO): "no", id(FIT_TAILOR): "tailor", id(FIT_YES): "yes"}[id(phrases)])
    if re.match(r"^(?:last worn|worn|lw|last wear)\b", c) or re.search(r"\bago\b|\bnever\b|^\d{4}[-/]\d{1,2}|\b(?:last week|last month|yesterday|recently|this week)\b", c):
        ms = months_since(c, today)
        if ms:
            return ("last_worn", ms)
    for label, phrases in (("worn out", COND_WORN_OUT), ("repair", COND_REPAIR), ("good", COND_GOOD)):
        p = phrase_in(c, phrases)
        if p:
            return ("condition", (label, cell.strip()))
    if c in {"lounge", "gym"}:
        return ("formality", 1)
    if c in {"casual", "smart casual", "business casual", "business", "formal", "dressy"}:
        return ("formality", {"casual": 2, "smart casual": 3, "business casual": 3, "business": 4, "formal": 5, "dressy": 4}[c])
    if c in {"light", "lightweight", "thin", "medium", "midweight", "mid-weight", "heavy", "heavyweight", "warm", "very warm"}:
        return ("warmth", {"light": 1, "lightweight": 1, "thin": 1, "medium": 3, "midweight": 3, "mid-weight": 3, "warm": 4,
                           "heavy": 5, "heavyweight": 5, "very warm": 5}[c])
    if re.fullmatch(r"[0-5](?:\s*/\s*5)?", c):
        return ("digit", int(c[0]))
    pat = find_pattern(c)
    if pat and len(c) <= 20:
        return ("pattern", pat)
    if c in {"solid", "plain"}:
        return ("pattern", "solid")
    cols = find_colors(c)
    if cols and len(c) <= 24 and not find_type(c):
        return ("color", cols)
    t = find_type(c)
    if t and len(c) <= 24:
        return ("type", t)
    ms = months_since(c, today)
    if ms:
        return ("last_worn", ms)
    return (None, cell.strip())


def interpret(key, cell, today):
    """Read a cell whose meaning the header told us."""
    c = cell.strip()
    if not c or c.lower() in {"-", "n/a", "na", "?", "none", "unknown"}:
        return (None, None)
    if key == "name":
        return ("name", c)
    if key == "formality":
        m = re.search(r"[1-5]", c)
        return ("formality", int(m.group(0))) if m else classify(c, today)
    if key == "warmth":
        m = re.search(r"[0-5]", c)
        return ("warmth", int(m.group(0))) if m else classify(c, today)
    if key == "type":
        t = find_type(c)
        return ("type", t) if t else (None, c)
    if key == "color":
        cols = find_colors(c)
        return ("color", cols) if cols else (None, c)
    if key == "pattern":
        p = find_pattern(c)
        return ("pattern", p or "solid")
    if key == "last_worn":
        ms = months_since(c, today)
        return ("last_worn", ms) if ms else (None, c)
    if key == "fits":
        lc = c.lower()
        if lc in {"y", "yes", "ok", "good", "true"}:
            return ("fits", "yes")
        if lc in {"n", "no", "false"}:
            return ("fits", "no")
        return classify(c, today)
    if key == "condition":
        r = classify(c, today)
        return r if r[0] == "condition" else ("condition", ("good", c)) if c.lower() in {"ok", "fine"} else r
    return classify(c, today)


def make_item(name, info, uncertain, line_no, notes):
    tname = info.get("type") or find_type(name)
    spec = G["types"].get(tname) if tname else None
    colors = info.get("color") or find_colors(name)
    if not colors and spec and spec.get("default_color"):
        colors = [spec["default_color"]]
    color = colors[0] if colors else "unknown"
    cinfo = G["colors"].get(color, {"family": "unknown", "tone": "neutral"})
    pattern = info.get("pattern") or find_pattern(name) or (spec or {}).get("pattern") or "solid"
    f = info.get("formality", (spec or {}).get("formality", 3))
    w = info.get("warmth", (spec or {}).get("warmth", 2))
    cond, cond_note = info.get("condition", ("good", ""))
    lw = info.get("last_worn")
    it = {
        "name": name, "type": tname, "slot": (spec or {}).get("slot"), "color": color, "color_family": cinfo["family"],
        "tone": cinfo["tone"], "accent_color": colors[1] if len(colors) > 1 else None, "pattern": pattern,
        "formality": max(1, min(5, int(f))), "warmth": max(0, min(5, int(w))), "condition": cond, "condition_note": cond_note,
        "months_since_worn": None if lw is None else (None if lw[0] == 999 else lw[0]), "never_worn": bool(lw and lw[0] == 999),
        "last_worn_approx": bool(lw and lw[1]), "fits": info.get("fits", "unknown"), "uncertain": sorted(uncertain),
        "line": line_no, "base": bool((spec or {}).get("base")), "also_mid": bool((spec or {}).get("also_mid")),
        "rain": bool((spec or {}).get("rain")), "windproof": bool((spec or {}).get("windproof")),
        "wet_ok": bool((spec or {}).get("wet_ok")), "kind": (spec or {}).get("kind"),
        "wet_bad": bool((spec or {}).get("slot") == "shoes" and (re.search("|".join(G["wet_bad_words"]), name.lower()) or tname == "sandals")),
    }
    if not spec:
        notes.append(f"Couldn't tell what kind of item '{name}' is (line {line_no}); left it out of outfits. Add its type, like 'shirt' or 'boots'.")
    return it


BASE_ALIASES = {a.lower() for v in G["types"].values() for a in v["aliases"]} | set(G["types"])
LINE_LEAD = re.compile(r"^\s*(?:(?:and|also|plus|i have|i've got|i got|i also have)\s+)+(?:(?:a|an)\s+)?", re.I)


def singular(name):
    words = name.split()
    w = words[-1].lower() if words else ""
    if w in BASE_ALIASES:
        return name
    for cut in (1, 2):
        if w.endswith("s"[:1] if cut == 1 else "es") and w[:-cut] in BASE_ALIASES:
            return " ".join(words[:-1] + [words[-1][:-cut]])
    return name


PAIRS_OF = re.compile(r"^\s*(?:(\d{1,2}|a|an|one|two|three|four|five|six|seven|eight|nine|ten)\s+)?pairs?\s+of\s+", re.I)
WORD_QTY = re.compile(r"^\s*(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+(?=[a-z])", re.I)
PROSE_LEAD = re.compile(r"^\s*(?:(?:and|also|plus|i have|i've got|i got|there's|there are|my|some|a|an|the|pair of|pairs of)\s+)+", re.I)


def expand_prose(lines):
    """'I have a black blazer, two white shirts and some sneakers' -> one line per item."""
    out = []
    for line in lines:
        if "|" in line or "\t" in line or line.strip().startswith("#"):
            out.append(line)
            continue
        parts = [p for p in re.split(r",|;|\s+and\s+|\s+plus\s+", line.strip().rstrip(".")) if p.strip()]
        typed = [p for p in parts if find_type(p)]
        if len(parts) >= 2 and len(typed) == len(parts):
            for p in parts:
                p = PROSE_LEAD.sub("", p).strip()
                m = re.match(r"^(" + "|".join(k for k in NUMWORD if " " not in k) + r")\s+(?:pairs? of\s+)?", p, re.I)
                if m and m.group(1).lower() not in ("a", "an"):
                    p = f"{singular(p[m.end():])} x{NUMWORD[m.group(1).lower()]}"
                out.append(p)
        else:
            out.append(line)
    return out


def parse_inventory(text, today=None):
    today = today or date.today()
    lines = expand_prose(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    items, notes, header = [], [], None
    for n, raw in enumerate(lines, 1):
        line = raw.strip()
        if line.startswith("#") and is_header(split_fields(line.lstrip("# "))):
            header = [HEADER_WORDS.get(f.strip().lower().rstrip(":"), "notes") for f in split_fields(line.lstrip("# "))]
            continue
        if not line or line.startswith("#") or re.match(r"^\|?\s*:?-{3,}", line) or re.match(r"^[=_~-]{3,}$", line):
            continue
        line = LINE_LEAD.sub("", line)
        fields = split_fields(line)
        if len(fields) == 1 and line.endswith(":"):
            continue  # a section heading like "Tops:" or "Shoes:"
        if is_header(fields):
            header = [HEADER_WORDS.get(f.strip().lower().rstrip(":"), "notes") for f in fields]
            continue
        if re.search(r"\?\s*$", fields[0]) and "[?]" not in fields[0]:
            fields[0] = re.sub(r"\?+\s*$", " [?]", fields[0])
        uncertain_line = "[?]" in line or "[?]" in fields[0] or any("?" in f for f in fields[1:])
        name_raw = fields[0]
        extras = []
        for paren in re.findall(r"\(([^)]*)\)", name_raw):
            extras += [p.strip() for p in re.split(r",|;", paren) if p.strip()]
        name = re.sub(r"\([^)]*\)", " ", name_raw)
        pair_qty = None
        m = PAIRS_OF.match(name)
        if m:  # "two pairs of slides", "a pair of sandals", "2 pairs of boots": count the pairs, keep the shoe name
            n_ = m.group(1)
            pair_qty = 1 if not n_ else int(n_) if n_.isdigit() else NUMWORD[n_.lower()]
            name = name[m.end():]
        elif header is None:
            m = WORD_QTY.match(name)
            if m and find_type(name[m.end():]):  # "two white t-shirts" on its own line
                pair_qty, name = NUMWORD[m.group(1).lower()], singular(name[m.end():].strip())
        qty = 1
        m = re.search(r"(?:^|\s)[x\u00d7]\s?(\d{1,2})\b|\b(\d{1,2})\s?[x\u00d7](?=\s|$)", name)
        if m:
            qty = int(m.group(1) or m.group(2))
            name = name[:m.start()] + " " + name[m.end():]
        else:
            m = re.match(r"^\s*(\d{1,2})\s+(?=[a-z])", name, re.I)
            if m and header is None:
                qty, name = int(m.group(1)), name[m.end():]
        if pair_qty and qty == 1:
            qty = pair_qty
        for ex in [e for e in extras if re.fullmatch(r"[x\u00d7]\s?\d{1,2}|\d{1,2}\s?[x\u00d7]", e.strip().lower())]:
            qty = int(re.search(r"\d+", ex).group(0))
            extras.remove(ex)
        name = _clean_cell(name)
        if not name:
            continue
        if not find_type(name) and len(fields) == 1 and not extras:
            if line.endswith(":") or len(name.split()) > 7 or not find_colors(name):
                notes.append(f"Skipped line {n} ('{line[:40]}'): no clothing word in it.")
                continue
        if not find_type(name) and not any(find_type(_clean_cell(f)) for f in fields[1:] + extras) \
                and not find_colors(name) and not re.search(r"\bsuits?\b", name, re.I):
            notes.append(f"Skipped line {n} ('{line[:40]}'): no clothing word in it.")
            continue
        info, uncertain, digits = {}, set(), []
        if uncertain_line and "[?]" in name_raw:
            uncertain.add("what it is")
        cells = [(header[j] if header and j < len(header) else None, fields[j]) for j in range(1, len(fields))] + [(None, e) for e in extras]
        if header and header[0] != "name":
            cells = [(header[j] if j < len(header) else None, fields[j]) for j in range(len(fields))] + [(None, e) for e in extras]
            nm = next((fields[j] for j in range(len(fields)) if j < len(header) and header[j] == "name"), fields[0])
            name = _clean_cell(nm)
        for key, cell in cells:
            unsure = "?" in cell
            c = _clean_cell(cell)
            k, v = interpret(key, c, today) if key and key != "notes" else classify(c, today)
            if k is None:
                if v and key not in ("name",) and len(str(v).split()) <= 3:
                    notes.append(f"Line {n}: didn't understand '{v}' for {name}; ignored it.")
                pos = cells.index((key, cell)) + 1 if (key, cell) in cells else None
                guess = key or (DEFAULT_ORDER[pos] if header is None and len(fields) >= 7 and pos is not None and pos < len(DEFAULT_ORDER) else None)
                if unsure and guess:
                    uncertain.add(guess)
                continue
            if k == "digit":
                digits.append(v)
                continue
            if k == "name":
                continue
            if k == "pattern" and "color" not in info and find_colors(c):
                info["color"] = find_colors(c)
            if k == "color" and "pattern" not in info and find_pattern(c):
                info["pattern"] = find_pattern(c)
            if unsure:
                uncertain.add(k)
                if k in ("condition", "fits", "last_worn"):
                    continue  # don't rule on a fact you're not sure of
            info.setdefault(k, v)
        if digits:
            if "formality" not in info:
                info["formality"] = max(1, digits.pop(0))
            if digits and "warmth" not in info:
                info["warmth"] = digits.pop(0)
        if uncertain_line and not uncertain:
            uncertain.add("item")
        if not find_type(name) and not info.get("type") and re.search(r"\bsuits?\b", name, re.I):
            for part, t, f in (("jacket", "suit jacket", 5), ("pants", "trousers", 5)):
                i2 = dict(info, type=t, formality=f)
                items.append(make_item(f"{name} ({part})", i2, set(uncertain), n, notes))
            notes.append(f"Split '{name}' into its jacket and pants so they can be worn separately too.")
            continue
        for q in range(qty):
            items.append(make_item(name if qty == 1 else f"{name} #{q + 1}", info, set(uncertain), n, notes))
    seen = {}
    for it in items:
        k = it["name"].lower()
        if k in seen:
            seen[k] += 1
            it["name"] = f"{it['name']} #{seen[k]}"
        else:
            seen[k] = 1
    for i, it in enumerate(items):
        it["id"] = i
    if not items and any(l.strip() and not l.strip().startswith("#") for l in lines):
        raise ClosetError("couldn't recognize any clothes in the inventory. Each line needs a garment word, like 'gray hoodie' or 'black jeans'")
    if not items:
        raise ClosetError("the inventory is empty. List one item per line, like 'navy blazer | blazer | navy | solid | 4 | 2 | good'")
    if not any(it["slot"] for it in items):
        raise ClosetError("couldn't recognize any clothes in the inventory. Each line needs a garment word, like 'gray hoodie' or 'black jeans'")
    return items, notes


# ---------------------------------------------------------------- event and weather

def parse_event(text):
    t = (text or "").lower()
    m = re.search(r"formality\s*[:=]?\s*([1-5])", t)
    hits = [(p, lvl) for p, lvl in EVENTS["events"].items() if re.search(rf"(?<![a-z]){re.escape(p)}(?![a-z])", t)]
    if hits:
        p, lvl = max(hits, key=lambda h: len(h[0]))
        label = p
    else:
        label, lvl = None, None
    if m:
        lvl = int(m.group(1))
        label = label or LEVEL[lvl]
    if lvl is None:
        return {"text": text or "", "label": "everyday (no event given)", "formality": 2, "formality_name": LEVEL[2], "assumed": True, "rules": []}
    return {"text": text or "", "label": label, "formality": lvl, "formality_name": LEVEL[lvl], "assumed": False,
            "rules": EVENTS.get("rules", {}).get(label, [])}


def warmth_band(temp_f):
    for lo_t, band in ((85, (2, 3)), (75, (3, 4)), (65, (4, 6)), (55, (6, 8)), (45, (8, 10)), (35, (10, 12)), (25, (12, 14))):
        if temp_f >= lo_t:
            return list(band)
    return [13, 16]


def parse_weather(text):
    t = (text or "").lower()
    out = {"text": text or "", "temp_f": None, "temp_given": None, "conditions": [], "warmth_target": None, "assumed_temp": False}
    m = re.search(r"(-?\d{1,3}(?:\.\d)?)\s*(?:\u00b0|degrees?|deg)?\s*(f|c|fahrenheit|celsius)?(?![a-z])", t)
    nums_ok = m and (m.group(2) or re.search(r"\u00b0|degree|deg", m.group(0)) or re.fullmatch(r"\s*-?\d{1,3}\s*", t))
    if m and nums_ok:
        v = float(m.group(1))
        unit = (m.group(2) or "f")[0]
        out["temp_given"] = f"{m.group(1)}{'\u00b0C' if unit == 'c' else 'F'}"
        out["temp_f"] = round(v * 9 / 5 + 32) if unit == "c" else round(v)
    else:
        words = {"freezing": 28, "very cold": 35, "frigid": 25, "cold": 42, "chilly": 52, "brisk": 52, "cool": 58, "crisp": 55,
                 "mild": 65, "nice": 68, "warm": 75, "hot": 88, "scorching": 98, "humid": 82}
        hit = phrase_in(t, list(words))
        if hit:
            out["temp_f"], out["assumed_temp"] = words[hit], True
    for cond, rx in (("rainy", r"rain|drizzl|shower|wet|storm|downpour"), ("snowy", r"snow|sleet|flurr|blizzard"),
                     ("windy", r"wind|breez|gust"), ("sunny", r"sunny|clear sk")):
        if re.search(rx, t):
            out["conditions"].append(cond)
    if out["temp_f"] is not None:
        band = warmth_band(out["temp_f"])
        if "windy" in out["conditions"] and out["temp_f"] < 70:
            band = [band[0] + 1, band[1] + 1]
        out["warmth_target"] = band
    return out


EVENT_STRIP = re.compile(r"-?\d{1,3}(?:\.\d)?\s*(?:\u00b0|degrees?|deg)?\s*(?:f|c|fahrenheit|celsius)\b|\b(?:and|with)\b|"
                         r"rain\w*|snow\w*|wind\w*|sunny|cold|chilly|hot|warm|mild|cool|freezing", re.I)


# ---------------------------------------------------------------- scoring

def loudness(it):
    return max(TONE.get(it["tone"], 0.0), 1.0 if it["pattern"] != "solid" else 0.0)


CLASH = {frozenset(p) for p in G["clash_pairs"]}


def harmony(items):
    """Color penalty and its reasons. Neutrals go with anything; one loud piece max; two patterns fight; a few clash pairs."""
    loud = sum(loudness(i) for i in items)
    pen, why = 0.0, []
    if loud > 1:
        pen += 8 * (loud - 1)
        louds = [i["name"] for i in items if loudness(i) > 0]
        why.append(f"{' and '.join(louds)} compete for attention")
    pats = [i for i in items if i["pattern"] != "solid"]
    if len(pats) >= 2:
        pen += 8
        why.append(f"two patterns ({pats[0]['name']}, {pats[1]['name']})")
    fams = [(i["color_family"], i["name"]) for i in items if i["tone"] != "neutral"]
    for a in range(len(fams)):
        for b in range(a + 1, len(fams)):
            if frozenset((fams[a][0], fams[b][0])) in CLASH:
                pen += 8
                why.append(f"{fams[a][1]} and {fams[b][1]} clash")
    return pen, why


def wear_items(combo):
    return [i for i in combo if i is not None]


def score_combo(combo, target, wx, rules=()):
    top, bottom, one, mid, outer, shoes = combo
    items = wear_items(combo)
    weighted = [(i["formality"], 0.5 if i["slot"] == "outer" else 1.0) for i in items]
    mean = sum(f * w for f, w in weighted) / sum(w for _, w in weighted)
    pen = 12 * abs(mean - target)
    for i in items:
        k = 0.5 if i["slot"] == "outer" else 1.0
        if i["formality"] < target - 1:
            pen += 10 * k * (target - 1 - i["formality"])
        elif i["formality"] > target + 1:
            pen += 5 * k * (i["formality"] - target - 1)
    f_score = max(0.0, 40 - pen)
    warm_total = sum(i["warmth"] * (2 if i["slot"] == "onepiece" else 1) for i in items if i["slot"] != "shoes")
    band = wx.get("warmth_target")
    if band:
        lo, hi = band
        w_pen = 6 * (lo - warm_total) if warm_total < lo else 4 * (warm_total - hi) if warm_total > hi else 0
        w_score = max(0.0, 25 - w_pen)
        too_cold = warm_total < lo - 3
    else:
        w_score, too_cold = 25.0, False
    c_pen, _ = harmony(items)
    c_score = max(0.0, 25 - c_pen)
    x = 10.0
    conds, temp = wx.get("conditions", []), wx.get("temp_f")
    if "rainy" in conds:
        if not (outer and outer["rain"]):
            x -= 5
        if shoes and shoes["wet_bad"]:
            x -= 3
    if "snowy" in conds:
        if not (shoes and shoes["wet_ok"]):
            x -= 5
        if not outer:
            x -= 3
    if "windy" in conds and temp is not None and temp < 65 and not (outer and outer["windproof"]):
        x -= 4
    if temp is not None and temp >= 80 and outer:
        x -= 5
    x = max(0.0, x)
    etiquette = 15 if "no_white_dress" in rules and one is not None and one["color_family"] == "white" else 0
    return {"score": max(0, int(round(f_score + w_score + c_score + x - etiquette))), "etiquette": -etiquette, "formality": round(f_score), "warmth": round(w_score),
            "color": round(c_score), "weather": round(x), "warmth_total": warm_total, "formality_avg": round(mean, 1), "too_cold": too_cold}


def pools(usable):
    by = {s: [i for i in usable if i["slot"] == s] for s in ("top", "bottom", "onepiece", "mid", "outer", "shoes")}
    by["mid_all"] = by["mid"] + [i for i in by["top"] if i["also_mid"]]
    return by


def combos(usable, must=None):
    """Every outfit: (top + bottom) or onepiece, optional mid layer, optional outer layer, shoes (if any are listed)."""
    P = pools(usable)
    runs = []
    if must is None:
        runs.append((P["top"], P["bottom"], P["onepiece"], P["mid_all"], P["outer"]))
    else:
        s = must["slot"]
        if s == "top":
            runs.append(([must], P["bottom"], [], P["mid_all"], P["outer"]))
            if must["also_mid"]:
                runs.append(([t for t in P["top"] if t is not must], P["bottom"], P["onepiece"], [must], P["outer"]))
        elif s == "bottom":
            runs.append((P["top"], [must], [], P["mid_all"], P["outer"]))
        elif s == "onepiece":
            runs.append(([], [], [must], P["mid_all"], P["outer"]))
        elif s == "mid":
            runs.append((P["top"], P["bottom"], P["onepiece"], [must], P["outer"]))
        elif s == "outer":
            runs.append((P["top"], P["bottom"], P["onepiece"], P["mid_all"], [must]))
        elif s == "shoes":
            runs.append((P["top"], P["bottom"], P["onepiece"], P["mid_all"], P["outer"]))
    shoes_opts = ([must] if must is not None and must["slot"] == "shoes" else P["shoes"]) or [None]
    for tops, bottoms, ones, mids, outers in runs:
        bases = [(t, b, None) for t in tops for b in bottoms] + [(None, None, o) for o in ones]
        for t, b, o in bases:
            for mid in [None] + mids:
                if mid is not None:
                    if mid is t or (t is not None and not t["base"]):
                        continue
                    if mid["slot"] == "top" and o is not None and mid["type"] not in ("sweater", "flannel"):
                        continue
                for out in [None] + outers:
                    for sh in shoes_opts:
                        yield (t, b, o, mid, out, sh)


def core_ids(combo):
    return {i["id"] for i in combo if i is not None}


COMBO_LIMIT = 25000  # bigger closets: score only the best-matching pieces per slot


def estimate(usable):
    P = pools(usable)
    return (len(P["top"]) * len(P["bottom"]) + len(P["onepiece"])) * (len(P["mid_all"]) + 1) * (len(P["outer"]) + 1) * max(1, len(P["shoes"]))


def prune(usable, event, wx):
    """For a very big closet, drop the pieces furthest from the event's formality (and the loudest) until the count is sane."""
    if estimate(usable) <= COMBO_LIMIT:
        return usable, None
    t = event["formality"]
    fit = lambda i: (abs(i["formality"] - t) * 2 + loudness(i), i["id"])
    keep = list(usable)
    while estimate(keep) > COMBO_LIMIT:
        by = {}
        for i in keep:
            by.setdefault(i["slot"], []).append(i)
        slot = max(by, key=lambda k: (len(by[k]), k))
        if len(by[slot]) <= 2:
            break
        keep.remove(max(by[slot], key=fit))
    return keep, (f"Big closet: scored the {len(keep)} pieces closest to a {event['label']} "
                  f"(of {len(usable)} wearable) so it runs fast; the rest still got verdicts.")


# ---------------------------------------------------------------- reasons for one outfit

def reasons(combo, sc, event, wx):
    items = wear_items(combo)
    t = event["formality"]
    out = []
    core = [i for i in items if i["slot"] != "outer"]
    if all(i["formality"] == t for i in core):
        out.append(f"every piece is {LEVEL[t]} level ({t} of 5), right for a {event['label']}")
    else:
        low = [i for i in core if i["formality"] < t - 1]
        high = [i for i in core if i["formality"] > t + 1]
        line = f"formality averages {sc['formality_avg']:g} of 5 for a {event['label']} (target {t})"
        if low:
            line += f"; most casual piece: the {low[0]['name']}"
        if high:
            line += f"; dressier than the event: the {high[0]['name']}"
        out.append(line)
    band = wx.get("warmth_target")
    if band:
        lo, hi = band
        cond = (", " + ", ".join(wx["conditions"])) if wx["conditions"] else ""
        line = f"warmth {sc['warmth_total']} for {wx['temp_f']}F{cond} (target {lo}-{hi})"
        outer = combo[4]
        if sc["warmth_total"] < lo:
            line += ": you'll be cold"
        elif sc["warmth_total"] > hi:
            line += ": on the warm side" + (f", so the {outer['name']} comes off indoors" if outer else "")
        elif outer and sc["warmth_total"] - outer["warmth"] < lo:
            line += f": keep the {outer['name']} on outside"
        out.append(line)
    pen, why = harmony(items)
    accents = [i["name"] for i in items if loudness(i) > 0]
    if not pen and not accents:
        out.append("all neutrals, nothing can clash")
    elif not pen:
        out.append(f"neutrals with one accent ({accents[0]})" if len(accents) == 1 else f"soft colors that sit together ({', '.join(accents)})")
    else:
        out.append("color risk: " + "; ".join(why))
    outer, shoes = combo[4], combo[5]
    if sc.get("etiquette"):
        out.append(f"a {combo[2]['color']} {combo[2]['type']} at a {event['label']} is traditionally the couple's color (-15)")
    if "rainy" in wx["conditions"]:
        out.append(f"the {outer['name']} handles rain" if outer and outer["rain"] else "no rain layer in this outfit: bring an umbrella")
        if shoes and shoes["wet_bad"]:
            out.append(f"the {shoes['name']} won't love puddles")
    if "snowy" in wx["conditions"] and shoes:
        out.append(f"the {shoes['name']} can handle snow" if shoes["wet_ok"] else f"the {shoes['name']} aren't snow shoes")
    if "windy" in wx["conditions"] and outer and outer["windproof"] and (wx["temp_f"] or 0) < 65:
        out.append(f"the {outer['name']} blocks the wind")
    return out


def extras_for(combo, accessories, event, wx):
    """Add a scarf/hat when it's cold or windy, a tie for business events with a collared shirt. Not counted in scores."""
    add = []
    items = wear_items(combo)
    temp = wx.get("temp_f")
    loud = sum(loudness(i) for i in items)
    def fits_colors(a):
        return loudness(a) == 0 or loud == 0
    if temp is not None and (temp < 50 or ("windy" in wx["conditions"] and temp < 60)):
        warm = [a for a in accessories if a["kind"] == "warm" and fits_colors(a)]
        warm.sort(key=lambda a: (a["type"] != "scarf", abs(a["formality"] - event["formality"]), a["id"]))
        if warm:
            add.append(warm[0])
    top = combo[0]
    if event["formality"] >= 4 and top and top["type"] in ("button-down", "dress shirt"):
        ties = [a for a in accessories if a["kind"] == "tie" and fits_colors(a)]
        if ties:
            add.append(ties[0])
    return add


# ---------------------------------------------------------------- verdicts

def pair_ok(a, b):
    return abs(a["formality"] - b["formality"]) <= 2 and harmony([a, b])[0] == 0


def partners(it, usable):
    s = it["slot"]
    if s == "top":
        ps = [u for u in usable if u["slot"] == "bottom"]
        if it["also_mid"]:
            ps += [u for u in usable if u["slot"] == "top" and u["base"] and u is not it]
        return ps
    if s == "bottom":
        return [u for u in usable if u["slot"] == "top"]
    if s == "onepiece":
        return [u for u in usable if u["slot"] in ("shoes", "mid", "outer")]
    if s == "mid":
        return [u for u in usable if (u["slot"] == "top" and u["base"]) or u["slot"] == "onepiece"]
    if s == "outer":
        return [u for u in usable if u["slot"] in ("top", "onepiece")]
    if s == "shoes":
        return [u for u in usable if u["slot"] in ("bottom", "onepiece")]
    return None


def is_orphan(it, usable):
    ps = partners(it, usable)
    if ps is None or not ps:
        return False  # accessories, or nothing to compare with at all: not this item's fault
    return not any(pair_ok(it, p) for p in ps)


def verdicts(items, usable, chosen_ids, missing):
    out = {}
    for it in items:
        if it["fits"] == "no":
            out[it["id"]] = ("donate", ["doesn't fit"])
        elif it["condition"] == "worn out":
            out[it["id"]] = ("donate", [f"worn out ({it['condition_note']}): textile recycling, not the donation bin"])
        elif it["condition"] == "repair":
            out[it["id"]] = ("repair", [f"{it['condition_note']}: worth fixing"])
        elif it["fits"] == "tailor":
            out[it["id"]] = ("repair", ["fits loose or long: a tailor can take it in"])
    # duplicates among what's still in play
    groups = {}
    for it in items:
        if it["id"] in out or not it["slot"]:
            continue
        style = shoe_word(it["name"]) if it["slot"] == "shoes" else None
        groups.setdefault((it["type"], it["color_family"], it["pattern"], style), []).append(it)
    for (t, fam, pat, _style), grp in groups.items():
        limit = KEEP_LIMIT.get(grp[0]["slot"], 1)
        if len(grp) <= limit or fam == "unknown":
            continue
        grp.sort(key=lambda i: (i["id"] not in chosen_ids, i["never_worn"], i["months_since_worn"] if i["months_since_worn"] is not None else 6, i["id"]))
        for extra in grp[limit:]:
            out[extra["id"]] = ("donate", [f"duplicate: {len(grp)} alike ({', '.join(g['name'] for g in grp)}), keeping the best {limit}"])
    rescued = set(missing["rescues_ids"]) if missing else set()
    for it in items:
        if it["id"] in out or not it["slot"]:
            continue
        stale = it["never_worn"] or (it["months_since_worn"] is not None and it["months_since_worn"] >= STALE_MONTHS)
        when = "never worn" if it["never_worn"] else f"not worn in {it['months_since_worn']} months" + (" (rough guess)" if it["last_worn_approx"] else "")
        if stale and it["formality"] >= 5:
            out[it["id"]] = ("keep", [f"{when}, but formalwear gets a pass: it waits for the right event"])
        elif stale and it["id"] in chosen_ids:
            out[it["id"]] = ("keep", [f"{when}, but it's in today's outfits: on probation, wear it or donate it"], "probation")
        elif stale:
            out[it["id"]] = ("donate", [when])
        elif it in usable and is_orphan(it, usable):
            recent = it["months_since_worn"] is not None and it["months_since_worn"] < 6
            if it["id"] in rescued:
                out[it["id"]] = ("keep", [f"goes with nothing else here yet; the {missing['name']} would fix that"], "probation")
            elif recent:
                out[it["id"]] = ("keep", ["nothing here goes with it, but you wear it, so it must pair with something I can't see"])
            else:
                out[it["id"]] = ("donate", ["goes with nothing else in this closet (0 outfits)"])
    res = []
    for it in items:
        v = out.get(it["id"], ("keep", []))
        res.append({"item": it["name"], "verdict": v[0], "reasons": v[1], "probation": len(v) > 2 and v[2] == "probation"})
    return res


# ---------------------------------------------------------------- the missing piece

def staple_item(s, next_id):
    spec = G["types"][s["type"]]
    c = G["colors"][s["color"]]
    return {"id": next_id, "name": s["name"], "type": s["type"], "slot": spec["slot"], "color": s["color"], "color_family": c["family"],
            "tone": c["tone"], "accent_color": None, "pattern": s["pattern"], "formality": s["formality"], "warmth": s["warmth"],
            "condition": "good", "condition_note": "", "months_since_worn": 0, "never_worn": False, "last_worn_approx": False,
            "fits": "yes", "uncertain": [], "line": 0, "base": bool(spec.get("base")), "also_mid": bool(spec.get("also_mid")),
            "rain": bool(spec.get("rain")), "windproof": bool(spec.get("windproof")), "wet_ok": bool(spec.get("wet_ok")),
            "wet_bad": False, "kind": spec.get("kind")}


def count_good(usable, event, wx, must=None, threshold=GOOD):
    n = 0
    for c in combos(usable, must):
        if score_combo(c, event["formality"], wx, event.get("rules", ()))["score"] >= threshold:
            n += 1
    return n


def distinct_count(good, cap=60):
    """How many outfits from a best-first list don't share more than MAX_SHARED pieces with each other."""
    chosen = []
    for _, ids in good:
        if any(len(ids & ch) > MAX_SHARED for ch in chosen):
            continue
        chosen.append(ids)
        if len(chosen) >= cap:
            break
    return len(chosen)


def missing_piece(items, usable, event, wx, base_good, pool_items=None):
    """Try each staple from references/staples.json; pick the one that adds the most distinct outfits scoring GOOD+."""
    good_now = distinct_count(base_good)
    orphans = [u for u in usable if is_orphan(u, usable)]
    unfit = [i for i in items if i not in usable and i["slot"]]
    nowx = {"conditions": [], "temp_f": None, "warmth_target": None}
    best = []
    for k, s in enumerate(STAPLES):
        cand = staple_item(s, 10000 + k)
        if any(u["type"] == cand["type"] and u["color_family"] == cand["color_family"] for u in usable):
            continue
        if cand["type"] in STYLE_GATED and not any(i["type"] in STYLE_GATED or i["slot"] == "onepiece" for i in items):
            continue  # don't push a kind of clothing this person doesn't already wear
        pool = (pool_items if pool_items is not None else usable) + [cand]
        new = []
        for c in combos(pool, must=cand):
            r = score_combo(c, event["formality"], wx, event["rules"])
            if r["score"] >= GOOD and not r["too_cold"]:
                new.append((r["score"], core_ids(c)))
        merged = sorted(base_good + new, key=lambda g: (-g[0], sorted(g[1])))
        unlocks = max(0, distinct_count(merged) - good_now)
        general = sum(count_good(pool, {"formality": lvl}, nowx, must=cand) for lvl in (2, 3, 4))
        rescues = [o for o in orphans if not is_orphan(o, usable + [cand])]
        replaces = [u["name"] for u in unfit if u["type"] == cand["type"] and u["color_family"] == cand["color_family"]]
        low = int(re.search(r"\d+", s["price_band"]).group(0))
        best.append((-unlocks, -len(rescues), -len(new), -general, low, k, cand, s, unlocks, general, rescues, replaces, len(new)))
    if not best:
        return None
    best.sort(key=lambda b: b[:6])
    cand, s, unlocks, general, rescues, replaces, raw = best[0][6:]
    runner = best[1] if len(best) > 1 else None
    if unlocks:
        why = f"adds {unlocks} new {event['label']} outfit{'s' if unlocks != 1 else ''} scoring {GOOD}+ that don't repeat each other"
    elif raw:
        why = f"adds {raw} new {event['label']} combinations scoring {GOOD}+, though they overlap outfits you already have"
    else:
        why = f"no single piece adds a {event['label']} outfit scoring {GOOD}+; this one adds the most everyday options"
    return {"name": s["name"], "type": s["type"], "color": s["color"], "unlocks": unlocks, "good_now": good_now,
            "good_with": good_now + unlocks, "new_combinations": raw, "general_unlocks": general,
            "rescues": [r["name"] for r in rescues], "rescues_ids": [r["id"] for r in rescues], "replaces": replaces,
            "price_band": s["price_band"],
            "price_note": "rough new-retail band, not a live price: check current prices, and thrift or resale first", "why": why,
            "runner_up": {"name": runner[7]["name"], "unlocks": runner[8]} if runner else None}


def article(label):
    return ("an " if label[:1].lower() in "aeiou" else "a ") + label


def pick_five(scored, max_uses):
    chosen, uses = [], {}
    for s, c, sc in scored:
        if s < MIN_SCORE:
            break
        if sc["too_cold"]:
            continue
        ids = core_ids(c)
        if any(len(ids & core_ids(ch[1])) > MAX_SHARED for ch in chosen):
            continue
        capped = [i["id"] for i in c if i and i["slot"] in ("top", "bottom", "onepiece", "mid")]
        if max_uses and any(uses.get(i, 0) >= max_uses for i in capped):
            continue
        chosen.append((s, c, sc))
        for i in capped:
            uses[i] = uses.get(i, 0) + 1
        if len(chosen) == 5:
            break
    return chosen


# ---------------------------------------------------------------- the whole case

def judge(inv_text, event_text="", weather_text="", today=None):
    today = today or date.today()
    items, notes = parse_inventory(inv_text, today)
    combined = f"{event_text} {weather_text}".strip()
    wx = parse_weather(weather_text if weather_text and parse_weather(weather_text)["temp_f"] is not None else combined)
    if not wx["conditions"] and weather_text:
        wx["conditions"] = parse_weather(combined)["conditions"]
    event = parse_event(EVENT_STRIP.sub(" ", event_text) if event_text else "")
    if event["assumed"] and weather_text:
        e2 = parse_event(EVENT_STRIP.sub(" ", weather_text))
        if not e2["assumed"]:
            event = e2
    if event["assumed"]:
        notes.append("No event given, so the court assumed an everyday casual day (formality 2).")
    if wx["temp_f"] is None:
        notes.append("No temperature given, so warmth wasn't scored. Tell me the forecast for a sharper ruling.")
    elif wx["assumed_temp"]:
        notes.append(f"No number in the forecast; read '{wx['text'] or combined}' as about {wx['temp_f']}F.")
    usable = [i for i in items if i["slot"] and i["slot"] != "accessory" and i["fits"] != "no" and i["condition"] == "good"]
    accessories = [i for i in items if i["slot"] == "accessory" and i["fits"] != "no" and i["condition"] == "good"]
    if not any(i["slot"] == "shoes" for i in usable):
        notes.append("No wearable shoes in the inventory, so outfits are shown without shoes.")
    scoring_pool, big_note = prune(usable, event, wx)
    if big_note:
        notes.append(big_note)
    scored = []
    for c in combos(scoring_pool):
        sc = score_combo(c, event["formality"], wx, event["rules"])
        scored.append((sc["score"], c, sc))
    scored.sort(key=lambda x: (-x[0], -x[2]["formality"], tuple(i["id"] if i else -1 for i in x[1])))
    chosen = pick_five(scored, MAX_USES) or []
    if len(chosen) < 5:
        chosen = pick_five(scored, None)
    fewer = None
    if len(chosen) < 5:
        above = sum(1 for s, _, x in scored if s >= MIN_SCORE and not x["too_cold"])
        cold = sum(1 for s, _, x in scored if s >= MIN_SCORE and x["too_cold"])
        if not scored:
            fewer = "no complete outfits: the closet needs at least one top and one bottom, or a dress"
        elif above == 0:
            fewer = f"no outfit here scores {MIN_SCORE}+ for {article(event['label'])}" + (" without leaving you cold" if cold else "")
        elif above < 5 and above == len(chosen):
            fewer = f"only {above} outfit{'s' if above != 1 else ''} score {MIN_SCORE}+ for {article(event['label'])}" + (" and keep you warm enough" if cold else "")
        else:
            fewer = f"only {len(chosen)} outfit{'s' if len(chosen) != 1 else ''} without repeating more than {MAX_SHARED} pieces"
    chosen_ids = set().union(*[core_ids(c) for _, c, _ in chosen]) if chosen else set()
    base_good = [(sc_, core_ids(c)) for sc_, c, x in scored if sc_ >= GOOD and not x["too_cold"]]
    mp = missing_piece(items, usable, event, wx, base_good, scoring_pool)
    vs = verdicts(items, usable, chosen_ids, mp)
    slots = ["top", "bottom", "dress", "layer", "outer layer", "shoes"]
    outfits = []
    for k, (s, c, sc) in enumerate(chosen):
        ex = extras_for(c, accessories, event, wx)
        outfits.append({"label": LABELS[k], "score": s, "items": [i["name"] for i in c if i], "extras": [e["name"] for e in ex],
                        "slots": {slots[j]: c[j]["name"] for j in range(6) if c[j]}, "warmth_total": sc["warmth_total"],
                        "formality_avg": sc["formality_avg"],
                        "parts": {"formality": sc["formality"], "warmth": sc["warmth"], "color": sc["color"], "weather": sc["weather"]},
                        "reasons": reasons(c, sc, event, wx)})
    used = {}
    for o in outfits:
        for n in o["items"] + o["extras"]:
            used.setdefault(n, []).append(o["label"])
    nocolor = [i["name"] for i in items if i["color"] == "unknown" and i["slot"]]
    if nocolor:
        notes.append(f"No color given for {', '.join(nocolor)}; treated as neutral.")
    for it in items:
        if it["uncertain"]:
            notes.append(f"Not sure about the {it['name']} ({', '.join(it['uncertain'])}): marked [?], so no verdict leans on it.")
        if it["last_worn_approx"]:
            notes.append(f"'{it['name']}': last-worn date is a rough guess.")
    counts = {v: sum(1 for x in vs if x["verdict"] == v) for v in ("keep", "donate", "repair")}
    counts["probation"] = sum(1 for x in vs if x["probation"])
    inventory = []
    for it, v in zip(items, vs):
        row = {k: it[k] for k in ("id", "name", "type", "slot", "color", "pattern", "formality", "warmth", "condition", "condition_note",
                                  "months_since_worn", "never_worn", "fits", "uncertain", "line")}
        row.update({"verdict": v["verdict"], "used_in": used.get(it["name"], []), "usable": it in usable or it in accessories})
        inventory.append(row)
    return {"event": event, "weather": wx, "today": today.isoformat(), "inventory": inventory, "outfits": outfits,
            "fewer_reason": fewer, "candidates_scored": len(scored), "verdicts": vs, "counts": counts, "missing_piece": mp,
            "notes": notes, "rules": {"good": GOOD, "min_score": MIN_SCORE, "max_shared": MAX_SHARED, "stale_months": STALE_MONTHS}}


def digest(d):
    e, w = d["event"], d["weather"]
    wline = f"{w['temp_f']}F" + (", " + ", ".join(w["conditions"]) if w["conditions"] else "") + (f" -> warmth {w['warmth_target'][0]}-{w['warmth_target'][1]}" if w["warmth_target"] else "") if w["temp_f"] is not None else "no temperature"
    inv = d["inventory"]
    lines = [f"\u2696\ufe0f Closet Courtroom: {e['label']} ({e['formality_name']}, formality {e['formality']}) \u00b7 {wline}",
             f"Inventory: {len(inv)} items, {sum(1 for i in inv if i['usable'])} wearable today, {d['candidates_scored']} outfit combinations scored"]
    for o in d["outfits"]:
        lines.append(f"{o['label']} {o['score']}/100: " + " + ".join(o["items"]) + (f"  (+ {', '.join(o['extras'])})" if o["extras"] else ""))
    if d["fewer_reason"]:
        lines.append(f"Fewer than 5: {d['fewer_reason']}")
    c = d["counts"]
    lines.append(f"Verdicts: keep {c['keep']} ({c['probation']} on probation) \u00b7 donate {c['donate']} \u00b7 repair {c['repair']}")
    for v in d["verdicts"]:
        if v["verdict"] != "keep" or v["probation"]:
            lines.append(f"  {v['verdict'].upper():7} {v['item']}: {'; '.join(v['reasons'])}")
    mp = d["missing_piece"]
    if mp:
        lines.append(f"Missing piece: {mp['name']} -> +{mp['unlocks']} distinct outfits scoring {GOOD}+ ({mp['good_now']} now, {mp['good_with']} with it)"
                     f" \u00b7 rough {mp['price_band']}, check current prices" + (f" \u00b7 rescues {', '.join(mp['rescues'])}" if mp["rescues"] else ""))
    for n in d["notes"][:6]:
        lines.append(f"Note: {n}")
    return "\n".join(lines)


COUNT_WORD = {1: "One outfit", 2: "Two outfits", 3: "Three outfits", 4: "Four outfits", 5: "Five outfits"}


def checklist_md(d):
    """A printable checklist: the outfits (one box per piece), the keep / donate / repair list and the missing piece."""
    e, w = d["event"], d["weather"]
    wline = (f"{w['temp_f']}F" + (", " + ", ".join(w["conditions"]) if w["conditions"] else "")) if w["temp_f"] is not None else "no temperature given"
    out = ["# Closet Courtroom checklist", "",
           f"Event: {e['label']} ({e['formality_name']}, formality {e['formality']} of 5) \u00b7 Weather: {wline} \u00b7 Ruled on {d['today']}", ""]
    outs = d["outfits"]
    out.append(f"## {COUNT_WORD.get(len(outs), 'No outfits')}")
    if d["fewer_reason"]:
        out.append(f"Fewer than 5: {d['fewer_reason']}.")
    out.append("")
    for o in outs:
        out.append(f"### {o['label']} ({o['score']}/100)")
        out += [f"- [ ] {n}" for n in o["items"]] + [f"- [ ] {n} (extra)" for n in o["extras"]]
        out.append("")
    vs = d["verdicts"]
    out += ["## Keep / donate / repair", ""]
    groups = [("Donate", [v for v in vs if v["verdict"] == "donate"]), ("Repair", [v for v in vs if v["verdict"] == "repair"]),
              ("Keep, on probation", [v for v in vs if v["verdict"] == "keep" and v["probation"]]),
              ("Keep", [v for v in vs if v["verdict"] == "keep" and not v["probation"]])]
    for title, rows in groups:
        if not rows:
            continue
        out.append(f"### {title} ({len(rows)})")
        out += [f"- [ ] {v['item']}" + (f": {'; '.join(v['reasons'])}" if v["reasons"] else "") for v in rows]
        out.append("")
    mp = d["missing_piece"]
    out += ["## The missing piece", ""]
    if mp:
        out.append(f"- [ ] {mp['name']}: adds {mp['unlocks']} new outfits scoring {GOOD}+ ({mp['good_now']} now, {mp['good_with']} with it). "
                   f"Rough {mp['price_band']} band, not a live price: check current prices, and thrift or resale first.")
    else:
        out.append("- Nothing to add: the court found no single piece that adds new outfits.")
    out += ["", "_The court rules on clothes, never bodies._", ""]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--inventory", help="inventory text file ('-' for stdin)")
    ap.add_argument("--event", default="", help='e.g. "career fair", "first date", "class", or "business"')
    ap.add_argument("--weather", default="", help='e.g. "52F windy", "11C rain", "cold"')
    ap.add_argument("--today", help="YYYY-MM-DD, for 'last worn' dates (default: today)")
    ap.add_argument("--out", default=".closet/plan.json")
    ap.add_argument("--demo", action="store_true", help="run the made-up sample closet for a career fair, 52F and windy")
    a = ap.parse_args(argv)
    if a.demo:
        a.inventory = str(ROOT / "samples" / "closet-photo-inventory.txt")
        a.event, a.weather = a.event or "career fair", a.weather or "52F and windy"
    if not a.inventory:
        print("error: give --inventory FILE (or --demo to try the sample closet)", file=sys.stderr)
        return 2
    try:
        today = date.fromisoformat(a.today) if a.today else date.today()
        text = sys.stdin.read() if a.inventory == "-" else Path(a.inventory).read_text(encoding="utf-8")
        d = judge(text, a.event, a.weather, today)
    except FileNotFoundError as e:
        print(f"error: no file at {e.filename}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    export = out.parent / "checklist.md"
    export.write_text(checklist_md(d), encoding="utf-8")
    print(digest(d))
    print(f"Saved {out}")
    print(f"Export: {export}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
