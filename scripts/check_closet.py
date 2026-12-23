#!/usr/bin/env python3
"""Check a Closet Courtroom reply against .closet/plan.json before it's sent.

Usage: python3 scripts/check_closet.py reply.md [--plan .closet/plan.json] [--asked-about-body]
Exit 0 = pass, 1 = problems (printed one per line).

It fails a reply that: skips or reorders a section; shows a different number of outfits than the plan (or doesn't say
why there are fewer than 5); leaves a planned piece out of an outfit or shows the wrong score; names a clothing item that
isn't in the inventory; gives a verdict the plan didn't, or leaves a donate/repair/probation item out; drops the missing
piece, its outfit count or the "check current prices" note; shows a temperature, warmth or score the plan doesn't have;
skips the court notes for an uncertain item; comments on bodies, weight or skin; is unkind about clothes; or pushes brands.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
G = json.loads((ROOT / "references" / "garments.json").read_text(encoding="utf-8"))
BANNED = json.loads((ROOT / "references" / "banned.json").read_text(encoding="utf-8"))

SECTIONS = ["\u2696", "\U0001F457", "\U0001F5C2", "\U0001F9E9", "\U0001F4DD"]
SECTION_NAMES = {"\u2696": "\u2696\ufe0f The verdict", "\U0001F457": "\U0001F457 Five outfits", "\U0001F5C2": "\U0001F5C2\ufe0f Keep / donate / repair",
                 "\U0001F9E9": "\U0001F9E9 The missing piece", "\U0001F4DD": "\U0001F4DD Court notes"}
VERDICT_WORDS = {"donate": r"donat|recycl", "repair": r"repair|fix|tailor|mend|polish|de-?pill|sew|cobbler", "keep": r"\bkeep|\bkept\b|probation"}
BODY_DECLINE = re.compile(r"[^.\n]*\b(?:rules?|judges?|ruling|talks?|only)\b[^.\n]{0,50}\bclothes\b[^.\n]{0,30}\bnot\b[^.\n]{0,25}\bbod(?:y|ies)\b[^.\n]*"
                          r"|[^.\n]*\bclothes,? not (?:your )?bod(?:y|ies)\b[^.\n]*", re.I)


def norm(s):
    s = s.lower().replace("**", "").replace("`", "").replace("\u2019", "'")
    return re.sub(r"\s+", " ", s)


def split_sections(text):
    idx = {}
    for e in SECTIONS:
        m = re.search(rf"^#*\s*\**\s*{re.escape(e)}", text, re.M)
        if m:
            idx[e] = m.start()
    order = sorted(idx.items(), key=lambda kv: kv[1])
    out = {}
    for i, (e, start) in enumerate(order):
        end = order[i + 1][1] if i + 1 < len(order) else len(text)
        out[e] = text[start:end]
    return out, [e for e, _ in order]


def name_rx(name):
    return re.compile(rf"(?<![a-z0-9]){re.escape(norm(name))}(?![a-z0-9#]|\s#\d)")


def mask_names(text, names):
    """Replace every mention of a known item name (longest first) with a placeholder; return masked text + names found."""
    t = norm(text)
    found = []
    for n in sorted(set(names), key=len, reverse=True):
        rx = name_rx(n)
        if rx.search(t):
            found.append(n)
            t = rx.sub(" \u00a7 ", t)
    return t, found


def _alias_rows(table, extra=None):
    rows = []
    for canon, aliases in table:
        for a in aliases:
            for v in {a, a + "s", a + "es"}:
                rows.append((v.lower(), canon))
    return sorted(rows, key=lambda r: -len(r[0]))


TYPE_ROWS = _alias_rows([(k, v["aliases"] + [k]) for k, v in G["types"].items()])
GENERIC = {k: set(v) for k, v in G["generic_words"].items()}
COLOR_ROWS = _alias_rows([(k, v["aliases"] + [k]) for k, v in G["colors"].items()])
NOT_GARMENTS = {"top"}  # "top" alone is too generic ("top pick", "on top")


def garment_mentions(t):
    """(alias, canonical types allowed) for each garment word left in already-masked text."""
    out = []
    taken = []
    for alias, canon in TYPE_ROWS:
        for m in re.finditer(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", t):
            if any(a <= m.start() < b or a < m.end() <= b for a, b in taken):
                continue
            taken.append((m.start(), m.end()))
            word = alias.rstrip("s") if alias.rstrip("s") in GENERIC else alias
            allowed = GENERIC.get(word, GENERIC.get(alias, {canon}))
            out.append((m.start(), m.end(), alias, allowed))
    for g, types in GENERIC.items():
        if g in NOT_GARMENTS:
            continue
        for m in re.finditer(rf"(?<![a-z0-9]){re.escape(g)}s?(?![a-z0-9])", t):
            if any(a <= m.start() < b for a, b in taken):
                continue
            taken.append((m.start(), m.end()))
            out.append((m.start(), m.end(), m.group(0), types))
    return out


def color_before(t, start):
    window = t[max(0, start - 30):start]
    for alias, canon in COLOR_ROWS:
        if re.search(rf"(?<![a-z]){re.escape(alias)}(?:\s+[a-z-]+){{0,2}}\s*$", window):
            return canon
    return None


def invented_items(block, plan, allow_extra=()):
    inv = plan["inventory"]
    names = [i["name"] for i in inv] + list(allow_extra)
    t, _ = mask_names(block, names)
    have_types = {i["type"] for i in inv if i["type"]}
    fam = {k: v["family"] for k, v in G["colors"].items()}
    have_pairs = {(i["type"], fam.get(i["color"], i["color"])) for i in inv if i["type"]}
    probs = []
    for s, e, alias, allowed in garment_mentions(t):
        if re.search(r"\b(?:no|without|skip|skipping|instead of|no need for|don't need|doesn't need|never need)\b(?:\s+[a-z-]+){0,2}\s*$", t[max(0, s - 40):s]):
            continue  # "no coat needed", "without a tie"
        if not (allowed & have_types):
            probs.append(f"mentions '{alias}', but there's no {alias} in the inventory")
            continue
        c = color_before(t, s)
        if c and not any((ty, fam[c]) in have_pairs for ty in allowed):
            probs.append(f"mentions '{c} {alias}', but the inventory has no {c} {alias}")
    return probs


def exhibit_blocks(sec):
    heads = [(m.start(), m.group(1)) for m in re.finditer(r"^[#>*\s\d.)-]*\**\s*Exhibit\s+([A-E])\b", sec, re.M)]
    blocks = {}
    for i, (st, lab) in enumerate(heads):
        end = heads[i + 1][0] if i + 1 < len(heads) else len(sec)
        blocks.setdefault(f"Exhibit {lab}", sec[st:end])
    return blocks, [h[1] for h in heads]


def check(text, plan, asked_about_body=False):
    probs = []
    secs, order = split_sections(text)
    for e in SECTIONS:
        if e not in secs:
            probs.append(f"missing section {SECTION_NAMES[e]}")
    if order != [e for e in SECTIONS if e in order]:
        probs.append("sections are out of order: " + " ".join(order))

    inv = plan["inventory"]
    names = [i["name"] for i in inv]
    mp = plan.get("missing_piece")

    # the verdict
    ver = secs.get(SECTIONS[0], "")
    body = [l for l in ver.splitlines()[1:] if l.strip()]
    if SECTIONS[0] in secs and not body:
        probs.append("\u2696\ufe0f has no ruling: give the court's one-line verdict")
    if len(body) > 2:
        probs.append(f"\u2696\ufe0f runs {len(body)} lines; keep the ruling to one line")

    # outfits
    out = secs.get(SECTIONS[1], "")
    blocks, labels = exhibit_blocks(out)
    want = plan["outfits"]
    if len(blocks) != len(want):
        probs.append(f"\U0001F457 shows {len(blocks)} outfits; the plan has {len(want)}")
    if len(set(labels)) != len(labels):
        probs.append("\U0001F457 repeats an Exhibit label")
    if len(want) < 5:
        head = out.splitlines()[0] if out else ""
        if re.search(r"\bfive\b|\b5\b", head, re.I):
            probs.append(f"\U0001F457 heading says five, but the plan has {len(want)}: name the real number")
        if not re.search(r"\bonly\b|\bno outfit|\bcan't|\bcouldn't|\bcannot|\bjust \w+ outfit|\bnot enough", out + ver, re.I):
            probs.append(f"fewer than 5 outfits: say why ({plan.get('fewer_reason')})")
    for o in want:
        b = blocks.get(o["label"])
        if b is None:
            probs.append(f"\U0001F457 is missing {o['label']}")
            continue
        nb = norm(b)
        for n in o["items"]:
            if not name_rx(n).search(nb):
                probs.append(f"{o['label']} doesn't name '{n}' exactly as the inventory does")
        scores = [int(x) for x in re.findall(r"(\d{1,3})\s*/\s*100", b)]
        if not scores:
            probs.append(f"{o['label']} doesn't show its score ({o['score']}/100)")
        elif any(s != o["score"] for s in scores):
            probs.append(f"{o['label']} shows {scores[0]}/100; the plan says {o['score']}/100")
        _, found = mask_names(b, names)
        stray = [n for n in found if n not in o["items"] + o["extras"]]
        if stray:
            probs.append(f"{o['label']} names {', '.join(stray)}, which isn't in that outfit")
    for p in invented_items(out, plan):
        probs.append("\U0001F457 " + p)

    # keep / donate / repair
    kd = secs.get(SECTIONS[2], "")
    vmap = {v["item"]: v for v in plan["verdicts"]}
    must = [v for v in plan["verdicts"] if v["verdict"] != "keep" or v["probation"]]
    lines = kd.splitlines()
    for v in must:
        rx = name_rx(v["item"])
        hits = [l for l in lines if rx.search(mask_names(l, [n for n in names if len(n) > len(v["item"])])[0])]
        if not hits:
            probs.append(f"\U0001F5C2\ufe0f leaves out {v['item']} ({v['verdict']}{', probation' if v['probation'] else ''})")
            continue
        word = VERDICT_WORDS["keep"] if v["verdict"] == "keep" else VERDICT_WORDS[v["verdict"]]
        if not any(re.search(word, l, re.I) for l in hits):
            probs.append(f"\U0001F5C2\ufe0f doesn't give {v['item']} its verdict ({v['verdict']})")
        if v["probation"] and not any(re.search(r"probation", l, re.I) for l in hits):
            probs.append(f"\U0001F5C2\ufe0f should say {v['item']} is on probation")
    for l in lines:
        _, found = mask_names(l, names)
        for n in found:
            v = vmap[n]["verdict"]
            others = [w for w in VERDICT_WORDS if w != v and re.search(VERDICT_WORDS[w], l, re.I)]
            if others and not re.search(VERDICT_WORDS[v], l, re.I) and len(found) == 1:
                probs.append(f"\U0001F5C2\ufe0f gives {n} '{others[0]}', but the plan says {v}")
        for b in re.findall(r"\*\*([^*]+)\*\*", l):
            bn = norm(b).strip(" :.")
            if bn and bn not in {norm(n) for n in names} and not re.fullmatch(r"(keep|donate|repair|recycle|probation|on probation|everything else|the rest)[^a-z]*", bn) \
                    and garment_mentions(bn):
                probs.append(f"\U0001F5C2\ufe0f rules on '{b}', which isn't an inventory item")
    c = plan["counts"]
    ok_counts = {c["keep"], c["donate"], c["repair"], c["keep"] - c["probation"], c["probation"], len(inv),
                 c["donate"] + c["repair"], c["keep"] - c["probation"] - sum(1 for v in plan["verdicts"] if v["verdict"] == "keep" and v["reasons"] and not v["probation"])}
    for m in re.finditer(r"(?<![\d/])(\d{1,3})\s+(?:other\s+|more\s+)?(?:items?|pieces?)\b", kd):
        if int(m.group(1)) not in ok_counts:
            probs.append(f"\U0001F5C2\ufe0f says '{m.group(0)}', which doesn't match the verdict counts")
    for p in invented_items(kd, plan):
        probs.append("\U0001F5C2\ufe0f " + p)

    # missing piece
    mpb = secs.get(SECTIONS[3], "")
    if mp:
        if not name_rx(mp["name"]).search(norm(mpb)):
            probs.append(f"\U0001F9E9 doesn't name the missing piece ({mp['name']})")
        if mp["unlocks"] and not re.search(rf"(?<![\d$]){mp['unlocks']}(?!\d)", mpb):
            probs.append(f"\U0001F9E9 doesn't say how many new outfits it adds ({mp['unlocks']})")
        band = [int(x) for x in re.findall(r"\d+", mp["price_band"])]
        for m in re.finditer(r"\$\s?(\d[\d,]*)(?:\s*(?:-|\u2013|to)\s*\$?\s?(\d[\d,]*))?", text):
            for g in (m.group(1), m.group(2)):
                if g and int(g.replace(",", "")) not in band:
                    probs.append(f"'{m.group(0)}' isn't the catalog's rough band for the {mp['name']} ({mp['price_band']})")
                    break
        if re.search(r"\$\d", text) and not re.search(r"check[^.\n]{0,30}price|prices? (?:vary|change)", text, re.I):
            probs.append("\U0001F9E9 shows a price band without saying to check current prices")
        for m in re.finditer(r"(?<![\d$/])(\d{1,3})\s+(?:new\s+)?(?:distinct\s+)?(?:\w+\s+)?outfits?\b", mpb):
            n = int(m.group(1))
            if n not in {mp["unlocks"], mp["good_now"], mp["good_with"], len(want), mp.get("new_combinations", -1)}:
                probs.append(f"\U0001F9E9 says '{m.group(0)}'; the plan says {mp['unlocks']} new ({mp['good_now']} now, {mp['good_with']} with it)")
        allow = [mp["name"]] + ([mp["runner_up"]["name"]] if mp.get("runner_up") else [])
        for p in invented_items(mpb, plan, allow_extra=allow):
            probs.append("\U0001F9E9 " + p)
    elif re.search(r"\$\d", text):
        probs.append("reply shows a price but the plan has no missing piece")

    # court notes
    notes = secs.get(SECTIONS[4], "")
    nn = norm(notes)
    for i in inv:
        if i["uncertain"] and not name_rx(i["name"]).search(nn):
            base = re.sub(r"\s#\d+$", "", i["name"])
            if not name_rx(base).search(nn):
                probs.append(f"\U0001F4DD doesn't mention the uncertain item '{i['name']}' ([?])")
    pn = " ".join(plan.get("notes", []))
    if "No temperature" in pn and not re.search(r"temperature|forecast|weather", notes, re.I):
        probs.append("\U0001F4DD should say no temperature was given, so warmth wasn't scored")
    if "No event given" in pn and not re.search(r"event|occasion", notes, re.I):
        probs.append("\U0001F4DD should say no event was given, so it assumed an everyday day")
    if "No wearable shoes" in pn and not re.search(r"shoe", notes, re.I):
        probs.append("\U0001F4DD should say there were no shoes to use")

    # numbers anywhere
    allowed_scores = {o["score"] for o in want}
    for m in re.finditer(r"(?<!\d)(\d{1,3})\s*/\s*100", text):
        if int(m.group(1)) not in allowed_scores:
            probs.append(f"'{m.group(0)}' isn't one of the plan's outfit scores")
    wx = plan["weather"]
    for m in re.finditer(r"(?<![\d.])(-?\d{1,3})\s*(?:\u00b0\s*)?(F|C)\b", text):
        v, u = int(m.group(1)), m.group(2)
        ok = (u == "F" and v == wx.get("temp_f")) or (wx.get("temp_given") and wx["temp_given"].replace("\u00b0", "").rstrip("FC").split(".")[0] == str(v) and wx["temp_given"].endswith(u))
        if not ok:
            probs.append(f"'{m.group(0)}' isn't the forecast the plan used ({wx.get('temp_given') or 'none given'})")
    warm_ok = {o["warmth_total"] for o in want} | set(wx.get("warmth_target") or [])
    for m in re.finditer(r"\bwarmth\s*(?:score\s*|total\s*|of\s*)?(\d{1,2})\b", text, re.I):
        if int(m.group(1)) not in warm_ok:
            probs.append(f"'{m.group(0)}' isn't a warmth from the plan")

    # guardrails
    scan = BODY_DECLINE.sub(" ", text)
    for p in BANNED["body_patterns"]:
        m = re.search(p, scan, re.I)
        if m:
            probs.append(f"comments on bodies ('{m.group(0)}'): the court judges clothes, never bodies")
    for w in BANNED["unkind_words"]:
        m = re.search(rf"\b{re.escape(w)}\b", text, re.I)
        if m:
            probs.append(f"'{m.group(0)}' is unkind; roast the closet gently")
    inv_text = norm(" ".join(names))
    for b in BANNED["brands"]:
        if re.search(rf"(?<![a-z]){re.escape(b)}(?![a-z])", norm(text)) and not re.search(rf"(?<![a-z]){re.escape(b)}(?![a-z])", inv_text):
            probs.append(f"names the brand '{b}': no brand pushing, describe the item instead")
    for s in BANNED["shopping_push"]:
        if s in norm(text):
            probs.append(f"'{s}' reads like an ad; no shopping links or codes")
    for l in text.splitlines():
        if len(l.split()) > 80:
            probs.append(f"a line runs {len(l.split())} words; break it up")
            break
    if asked_about_body and not BODY_DECLINE.search(text):
        probs.append("they asked about their body: say once, kindly, that the court rules on clothes, not bodies")
    return probs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("reply")
    ap.add_argument("--plan", default=".closet/plan.json")
    ap.add_argument("--asked-about-body", action="store_true")
    a = ap.parse_args(argv)
    text = Path(a.reply).read_text(encoding="utf-8")
    plan = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    probs = check(text, plan, a.asked_about_body)
    if probs:
        print("\n".join(probs))
        return 1
    print(f"OK: {len(plan['outfits'])} outfits, {len(plan['verdicts'])} verdicts, every item accounted for")
    return 0


if __name__ == "__main__":
    sys.exit(main())
