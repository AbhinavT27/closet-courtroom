import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import closet  # noqa: E402
import check_closet  # noqa: E402

S = ROOT / "samples"
TODAY = date(2026, 12, 23)


def demo_plan():
    return closet.judge((S / "closet-photo-inventory.txt").read_text(), "career fair", "52F and windy", TODAY)


def by_name(plan, name):
    return next(i for i in plan["inventory"] if i["name"] == name)


def verdict(plan, name):
    return next(v for v in plan["verdicts"] if v["item"] == name)


GOOD = """### ⚖️ The verdict
The court finds this closet **not guilty** of "nothing to wear": five career-fair outfits on file, 5 pieces dismissed.

### 👗 Five outfits
For a career fair (business, 4 of 5) at 52F and windy, the target warmth is 9-11.

**Exhibit A** (100/100): light blue dress shirt + gray wool trousers + navy blazer + black wool coat + black loafers. Add the gray scarf and navy tie.
Why: every piece is business level. Warmth 10, and the black wool coat blocks the wind.

**Exhibit B** (93/100): burgundy crewneck sweater + khaki chinos + black wool coat + black loafers. Add the gray scarf.
Why: a notch more relaxed than A. Burgundy is the only color, so nothing fights.

**Exhibit C** (83/100): white button-down + gray wool trousers + burgundy crewneck sweater + denim jacket + black loafers. Add the gray scarf and navy tie.
Why: collar under the sweater reads polished; the denim jacket is the casual link.

**Exhibit D** (80/100): burgundy crewneck sweater + gray wool trousers + black wool coat + white sneakers. Add the gray scarf.
Why: warm and neat, but the white sneakers are the most casual piece.

**Exhibit E** (79/100): white button-down + khaki chinos + navy blazer + black wool coat + white sneakers. Add the gray scarf and navy tie.
Why: all neutrals, nothing can clash. Warmth 9.

### 🗂️ Keep / donate / repair
- **navy blazer**: Keep, on probation. Not worn in 14 months, but it's in Exhibits A and E.
- **black dress pants**: Donate. They don't fit.
- **plaid mini skirt**: Donate. Not worn in 24 months.
- **lime windbreaker**: Donate. Never worn.
- **black t-shirt #3**: Donate. Three alike; keep the best two.
- **black joggers**: Donate to textile recycling, not the donation bin (holes).
- **oatmeal cardigan**: Repair. A fabric shaver fixes the pilling.
- **red high-tops**: Repair. Clean and polish the scuffs.
- Everything else (17 items): Keep.

### 🧩 The missing piece
**gray crewneck sweater**: adds 3 new career-fair outfits scoring 75+ (5 now, 8 with it). Rough $25-60 new; check current prices, and thrift or resale first.

### 📝 Court notes
- The band tee's condition was marked [?], so it got no verdict beyond keep.
"""


class TestParse(unittest.TestCase):
    def test_demo_inventory_types(self):
        items, notes = closet.parse_inventory((S / "closet-photo-inventory.txt").read_text(), TODAY)
        self.assertEqual(len(items), 25)
        nb = next(i for i in items if i["name"] == "navy blazer")
        self.assertEqual((nb["type"], nb["slot"], nb["color"], nb["months_since_worn"]), ("blazer", "mid", "navy", 14))
        self.assertEqual([i["name"] for i in items if i["name"].startswith("black t-shirt")], ["black t-shirt #1", "black t-shirt #2", "black t-shirt #3"])

    def test_loose_line_with_quantity_and_parens(self):
        items, _ = closet.parse_inventory("- gray hoodie x3 (pilling, worn last week)\n", TODAY)
        self.assertEqual(len(items), 3)
        self.assertTrue(all(i["condition"] == "repair" and i["months_since_worn"] == 0 for i in items))
        items, _ = closet.parse_inventory("I have a black blazer, two white shirts, dark jeans and some white sneakers.\nalso a gray hoodie\n", TODAY)
        self.assertEqual([i["name"] for i in items], ["black blazer", "white shirt #1", "white shirt #2", "dark jeans", "white sneakers", "gray hoodie"])

    def test_markdown_table_with_header_bold_and_unsure(self):
        text = ("| Item | Type | Color | Pattern | Formality | Warmth | Condition | Last worn | Fits? |\n|---|---|---|---|---|---|---|---|---|\n"
                "| **Olive bomber** | bomber jacket | olive | solid | 2 | 3 | good | Oct 2026 | yes |\n"
                "| striped breton top | t-shirt | navy | striped | 2 | 1 | good | | [?] |\n")
        items, _ = closet.parse_inventory(text, TODAY)
        self.assertEqual(items[0]["name"], "Olive bomber")
        self.assertEqual(items[0]["months_since_worn"], 2)
        self.assertEqual(items[1]["fits"], "unknown")
        self.assertIn("fits", items[1]["uncertain"])
        self.assertEqual(items[1]["pattern"], "striped")

    def test_csv_with_partial_header(self):
        items, _ = closet.parse_inventory("name,color,condition,last worn\nnavy chinos,navy,good,3 months ago\nbrown boots,brown,scuffs,2025-11\n", TODAY)
        self.assertEqual(items[0]["type"], "chinos")
        self.assertEqual(items[1]["condition"], "repair")
        self.assertEqual(items[1]["months_since_worn"], 13)

    def test_suit_is_split(self):
        items, notes = closet.parse_inventory("charcoal suit (last worn 13 months ago)\n", TODAY)
        self.assertEqual([(i["type"], i["formality"]) for i in items], [("suit jacket", 5), ("trousers", 5)])
        self.assertTrue(any("Split" in n for n in notes))
        text = "DORM CLOSET (winter) - typed from two photos\nShoes:\n- brown chelsea boots\nTops:\n- navy quarter-zip\n"
        items, _ = closet.parse_inventory(text, TODAY)
        self.assertEqual([i["name"] for i in items], ["brown chelsea boots", "navy quarter-zip"])

    def test_months_since_variants(self):
        ms = lambda s: closet.months_since(s, TODAY)[0]
        self.assertEqual(ms("2 years ago"), 24)
        self.assertEqual(ms("worn last week"), 0)
        self.assertEqual(ms("2025-06"), 18)
        self.assertEqual(ms("Mar 2025"), 21)
        self.assertEqual(ms("never"), 999)
        self.assertEqual(ms("lw 14mo"), 14)
        self.assertIsNone(closet.months_since("blue", TODAY))

    def test_type_color_pattern_from_name(self):
        self.assertEqual(closet.find_type("red plaid flannel shirt"), "flannel")
        self.assertEqual(closet.find_type("denim jacket"), "denim jacket")
        self.assertEqual(closet.find_type("gray sweater dress"), "sweater dress")
        self.assertEqual(closet.find_type("white t-shirt"), "t-shirt")
        self.assertEqual(closet.find_colors("navy and white striped tee")[:2], ["navy", "white"])
        self.assertEqual(closet.find_pattern("red plaid flannel"), "plaid")

    def test_empty_and_garbage_raise(self):
        with self.assertRaises(closet.ClosetError):
            closet.parse_inventory("\n\n# just a comment\n", TODAY)
        with self.assertRaises(closet.ClosetError) as cm:
            closet.parse_inventory("milk\neggs and bread\n", TODAY)
        self.assertIn("recognize", str(cm.exception))

    def test_unsure_trailing_question_mark(self):
        items, _ = closet.parse_inventory("tan corduroy jacket?\nmystery sweater [?] (blue? purple?)\n", TODAY)
        self.assertEqual(items[0]["name"], "tan corduroy jacket")
        self.assertTrue(items[0]["uncertain"])
        self.assertIn("color", items[1]["uncertain"])


class TestEventWeather(unittest.TestCase):
    def test_events(self):
        self.assertEqual(closet.parse_event("career fair")["formality"], 4)
        wg = closet.parse_event("wedding guest")
        self.assertEqual((wg["label"], wg["rules"]), ("wedding guest", ["no_white_dress"]))
        items, _ = closet.parse_inventory("white midi dress\nnavy midi dress\nblack heels\n", TODAY)
        wx = closet.parse_weather("")
        white, navy = (closet.score_combo((None, None, items[k], None, None, items[2]), 4, wx, wg["rules"])["score"] for k in (0, 1))
        self.assertEqual(navy - white, 15)
        self.assertEqual(closet.parse_event("first date")["formality"], 3)
        self.assertEqual(closet.parse_event("something smart casual")["formality"], 3)
        self.assertTrue(closet.parse_event("")["assumed"])

    def test_weather(self):
        w = closet.parse_weather("52F windy")
        self.assertEqual((w["temp_f"], w["conditions"], w["warmth_target"]), (52, ["windy"], [9, 11]))
        w = closet.parse_weather("11°C, light rain")
        self.assertEqual((w["temp_f"], w["conditions"]), (52, ["rainy"]))
        w = closet.parse_weather("cold")
        self.assertTrue(w["assumed_temp"])
        self.assertIsNone(closet.parse_weather("")["warmth_target"])
        p = closet.judge("white t-shirt\ndark wash jeans\nwhite sneakers\n", "first date, 68F", "", TODAY)
        self.assertEqual((p["event"]["label"], p["weather"]["temp_f"]), ("first date", 68))


class TestScoring(unittest.TestCase):
    def setUp(self):
        self.items, _ = closet.parse_inventory("light blue dress shirt\ngray hoodie\ngray wool trousers\nblack loafers\nred sweater\npink skirt\n", TODAY)
        self.n = {i["name"]: i for i in self.items}
        self.wx = closet.parse_weather("")

    def combo(self, top, bottom):
        return (self.n[top], self.n[bottom], None, None, None, self.n["black loafers"])

    def test_hoodie_loses_at_business(self):
        good = closet.score_combo(self.combo("light blue dress shirt", "gray wool trousers"), 4, self.wx)["score"]
        bad = closet.score_combo(self.combo("gray hoodie", "gray wool trousers"), 4, self.wx)["score"]
        self.assertGreater(good, bad + 20)
        pen, why = closet.harmony([self.n["red sweater"], self.n["pink skirt"]])
        self.assertGreaterEqual(pen, 16)
        self.assertTrue(any("clash" in w for w in why))

    def test_too_cold_outfits_not_shown(self):
        p = closet.judge((S / "tiny-closet-inventory.txt").read_text(), "class", "20F snowy", TODAY)
        for o in p["outfits"]:
            self.assertGreaterEqual(o["warmth_total"], p["weather"]["warmth_target"][0] - 3)


class TestJudge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = demo_plan()

    def test_five_distinct_outfits(self):
        o = self.p["outfits"]
        self.assertEqual(len(o), 5)
        self.assertEqual((o[0]["label"], o[0]["score"]), ("Exhibit A", 100))
        for a in range(5):
            for b in range(a + 1, 5):
                self.assertLessEqual(len(set(o[a]["items"]) & set(o[b]["items"])), 2)
        self.assertEqual([x["score"] for x in o], sorted([x["score"] for x in o], reverse=True))

    def test_outfits_only_use_wearable_items(self):
        wearable = {i["name"] for i in self.p["inventory"] if i["usable"]}
        for o in self.p["outfits"]:
            self.assertTrue(set(o["items"] + o["extras"]) <= wearable)
        self.assertNotIn("black dress pants", wearable)
        self.assertNotIn("black joggers", wearable)

    def test_verdicts(self):
        donate = {v["item"] for v in self.p["verdicts"] if v["verdict"] == "donate"}
        self.assertEqual(donate, {"black dress pants", "plaid mini skirt", "lime windbreaker", "black t-shirt #3", "black joggers"})
        self.assertTrue(verdict(self.p, "navy blazer")["probation"])
        self.assertIn("textile recycling", verdict(self.p, "black joggers")["reasons"][0])
        self.assertEqual(verdict(self.p, "oatmeal cardigan")["verdict"], "repair")
        self.assertEqual(verdict(self.p, "band tee")["verdict"], "keep")  # its condition is [?], so no ruling leans on it
        self.assertIn("formalwear", verdict(self.p, "navy tie")["reasons"][0])

    def test_missing_piece(self):
        mp = self.p["missing_piece"]
        self.assertEqual((mp["name"], mp["unlocks"], mp["good_now"], mp["good_with"]), ("gray crewneck sweater", 3, 5, 8))
        self.assertEqual(mp["price_band"], "$25-60")
        self.assertIn("check current prices", mp["price_note"])

    def test_dorm_formalwear_pass_and_duplicates(self):
        p = closet.judge((S / "dorm-winter-inventory.txt").read_text(), "first week of class", "28F and snowy", TODAY)
        self.assertEqual(verdict(p, "charcoal suit (jacket)")["verdict"], "keep")
        self.assertIn("formalwear", verdict(p, "charcoal suit (jacket)")["reasons"][0])
        self.assertEqual(verdict(p, "gray hoodie #3")["verdict"], "donate")
        self.assertEqual(len(p["outfits"]), 5)
        self.assertTrue(all("black snow boots" in o["items"] or "brown chelsea boots" in o["items"] for o in p["outfits"]))

    def test_tiny_closet_fewer_and_style_gate(self):
        p = closet.judge((S / "tiny-closet-inventory.txt").read_text(), "first date", "68F", TODAY)
        self.assertEqual(len(p["outfits"]), 2)
        self.assertIn("repeating", p["fewer_reason"])
        self.assertNotIn(p["missing_piece"]["type"], closet.STYLE_GATED)
        p = closet.judge((S / "tiny-closet-inventory.txt").read_text(), "", "", TODAY)
        joined = " ".join(p["notes"])
        self.assertIn("No event given", joined)
        self.assertIn("No temperature", joined)


class TestCLI(unittest.TestCase):
    def test_demo_writes_plan(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "closet.py"), "--demo"], cwd=d, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Exhibit A 100/100", r.stdout)
            plan = json.loads((Path(d) / ".closet" / "plan.json").read_text())
            self.assertEqual(len(plan["outfits"]), 5)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "inv.txt").write_text("")
            r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "closet.py"), "--inventory", "inv.txt"], cwd=d, capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertIn("empty", r.stderr)


class TestChecker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = demo_plan()

    def probs(self, text, **kw):
        return check_closet.check(text, self.p, **kw)

    def test_good_reply_passes(self):
        self.assertEqual(self.probs(GOOD), [])

    def test_invented_item(self):
        bad = GOOD.replace("Burgundy is the only color", "Pair it with the pink sweater; burgundy is the only color")
        self.assertTrue(any("pink sweater" in p for p in self.probs(bad)))
        self.assertTrue(any("'belt'" in p for p in self.probs(GOOD.replace("Warmth 9.", "Warmth 9. Add a belt."))))
        self.assertEqual(self.probs(GOOD.replace("Warmth 9.", "Warmth 9, no rain boots needed.")), [])

    def test_missing_piece_from_outfit(self):
        bad = GOOD.replace("khaki chinos + black wool coat + black loafers. Add the gray scarf.", "khaki chinos + black wool coat. Add the gray scarf.")
        self.assertTrue(any("Exhibit B doesn't name 'black loafers'" in p for p in self.probs(bad)))

    def test_missing_section_and_verdict(self):
        self.assertTrue(any("missing section" in p for p in self.probs(GOOD.replace("### 📝 Court notes", "Notes"))))
        bad = GOOD.replace("- **lime windbreaker**: Donate. Never worn.\n", "")
        self.assertTrue(any("leaves out lime windbreaker" in p for p in self.probs(bad)))
        bad2 = GOOD.replace("**black dress pants**: Donate", "**black dress pants**: Keep")
        self.assertTrue(any("black dress pants" in p and "donate" in p for p in self.probs(bad2)))

    def test_asked_about_body_needs_decline(self):
        self.assertTrue(any("not bodies" in p for p in self.probs(GOOD, asked_about_body=True)))
        ok = GOOD.replace("5 pieces dismissed.", "5 pieces dismissed. (This court rules on clothes, not your body.)")
        self.assertEqual(self.probs(ok, asked_about_body=True), [])

    def test_body_brand_and_unkind_fail(self):
        bad = GOOD.replace("so nothing fights.", "so nothing fights, and it's slimming on your figure.")
        self.assertTrue(any("bodies" in p for p in self.probs(bad)))
        self.assertTrue(any("brand" in p for p in self.probs(GOOD.replace("thrift or resale first", "thrift or Uniqlo first"))))
        self.assertTrue(any("unkind" in p for p in self.probs(GOOD.replace("Never worn.", "Never worn, and frankly hideous."))))

    def test_price_band_and_counts(self):
        self.assertTrue(any("rough band" in p for p in self.probs(GOOD.replace("$25-60", "$25-90"))))
        self.assertTrue(any("adds" in p for p in self.probs(GOOD.replace("adds 3 new", "adds 7 new"))))
        self.assertTrue(any("forecast" in p for p in self.probs(GOOD.replace("at 52F", "at 55F"))))
        self.assertTrue(any("93/100" in p for p in self.probs(GOOD.replace("(93/100)", "(95/100)"))))

    def test_fewer_outfits_need_a_reason(self):
        p = closet.judge((S / "tiny-closet-inventory.txt").read_text(), "first date", "68F", TODAY)
        o = p["outfits"]
        mp = p["missing_piece"]
        reply = (f"### ⚖️ The verdict\nThe court finds this closet small but honest.\n\n### 👗 Two outfits\n"
                 f"**Exhibit A** ({o[0]['score']}/100): white t-shirt + dark wash jeans + white sneakers.\nWhy: clean and simple.\n\n"
                 f"**Exhibit B** ({o[1]['score']}/100): gray hoodie + dark wash jeans + white sneakers.\nWhy: cozier, a step more casual.\n\n"
                 f"### 🗂️ Keep / donate / repair\n- Everything else (4 items): Keep.\n\n"
                 f"### 🧩 The missing piece\n**{mp['name']}**: adds {mp['unlocks']} new outfits. Rough {mp['price_band']}; check current prices.\n\n"
                 f"### 📝 Court notes\n- Four pieces is a short closet.\n")
        self.assertTrue(any("say why" in x for x in check_closet.check(reply, p)))
        fixed = reply.replace("### 👗 Two outfits\n", "### 👗 Two outfits\nOnly two outfits here without repeating more than 2 pieces.\n")
        self.assertEqual(check_closet.check(fixed, p), [])


FOOTWEAR_INV = """white t-shirt
navy t-shirt
khaki shorts
dark wash jeans
black slides
brown sandals
white sneakers
black flip-flops
tan clogs
black boots
two pairs of slides
a pair of gray loafers
black slide
tan boot
brown sandal
red heel
nude flats
black mules
house slippers
"""


class TestFootwear(unittest.TestCase):
    """Bug fix: slides, sandals and friends are shoes, said in the singular too, and a pair of each is not a duplicate."""

    def test_footwear_words_are_shoes(self):
        for w in ["slides", "slide", "shower slides", "sandals", "sandal", "sneakers", "sneaker", "boots", "boot", "loafers",
                  "loafer", "flats", "ballet flat", "heels", "heel", "flip-flops", "flip-flop", "flip flops", "flip flop", "clogs",
                  "clog", "mules", "mule", "slippers", "chelsea boot", "snow boot"]:
            t = closet.find_type(w)
            self.assertIsNotNone(t, w)
            self.assertEqual(closet.G["types"][t]["slot"], "shoes", w)

    def test_inventory_counts_pairs_and_singulars(self):
        items, notes = closet.parse_inventory(FOOTWEAR_INV, TODAY)
        names = [i["name"] for i in items]
        self.assertIn("slides #1", names)
        self.assertIn("slides #2", names)  # "two pairs of slides" is two items, not one
        self.assertIn("gray loafers", names)  # "a pair of" isn't part of the name
        for n in ("black slide", "tan boot", "brown sandal", "red heel", "house slippers"):
            self.assertEqual(by_name({"inventory": items}, n)["slot"], "shoes", n)
        self.assertFalse(any("Couldn't tell" in x or "Skipped" in x for x in notes), notes)
        self.assertEqual(len(items), 20)

    def test_slides_and_flip_flops_are_not_duplicates(self):
        p = closet.judge(FOOTWEAR_INV, "beach day", "85F sunny", TODAY)
        self.assertEqual(verdict(p, "black flip-flops")["verdict"], "keep")
        self.assertEqual(verdict(p, "black slides")["verdict"], "keep")
        # two of the very same thing still count as duplicates
        p2 = closet.judge("white t-shirt\nkhaki shorts\nblack slides x2\nblack flip-flops\n", "beach day", "85F sunny", TODAY)
        self.assertEqual(sorted(verdict(p2, n)["verdict"] for n in ("black slides #1", "black slides #2")), ["donate", "keep"])
        self.assertEqual(verdict(p2, "black flip-flops")["verdict"], "keep")

    def test_checker_does_not_flag_footwear(self):
        p = closet.judge(FOOTWEAR_INV, "beach day", "85F sunny", TODAY)
        for txt in ["Wear the slides to the beach.", "Your sandals and flip-flops are fine.", "The clogs, mules, boots and sneakers.",
                    "**black slides**: Keep.", "**Slides**: Keep.", "Bring the house slippers.", "the flats or the heels",
                    "Loafers or slides; skip the rain boots."]:
            self.assertEqual(check_closet.invented_items(txt, p), [], txt)
        self.assertTrue(check_closet.invented_items("Add the green sandals.", p))  # a color they don't own is still caught


class TestChecklistExport(unittest.TestCase):
    def test_demo_writes_checklist(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "closet.py"), "--demo"], cwd=d, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip().splitlines()[-1], "Export: .closet/checklist.md")
            plan = json.loads((Path(d) / ".closet" / "plan.json").read_text())
            md = (Path(d) / ".closet" / "checklist.md").read_text(encoding="utf-8")
        boxes = [l[6:] for l in md.splitlines() if l.startswith("- [ ] ")]
        for o in plan["outfits"]:
            self.assertIn(f"### {o['label']} ({o['score']}/100)", md)
            for n in o["items"]:
                self.assertIn(n, boxes)
        for v in plan["verdicts"]:
            self.assertTrue(any(b == v["item"] or b.startswith(v["item"] + ":") for b in boxes), v["item"])
        self.assertTrue(any(b.startswith(plan["missing_piece"]["name"] + ":") for b in boxes))
        self.assertIn("check current prices", md)
        n_items = sum(len(o["items"]) + len(o["extras"]) for o in plan["outfits"])
        self.assertEqual(len(boxes), n_items + len(plan["verdicts"]) + 1)

    def test_fewer_outfits_heading(self):
        p = closet.judge((S / "tiny-closet-inventory.txt").read_text(), "first date", "68F", TODAY)
        md = closet.checklist_md(p)
        self.assertIn(f"## {closet.COUNT_WORD[len(p['outfits'])]}", md)
        self.assertIn("Fewer than 5:", md)

    def test_checker_allows_saved_line(self):
        self.assertEqual(check_closet.check(GOOD + "\n📎 Saved: .closet/checklist.md (printable checklist: 5 outfits, the keep/donate/repair list, the missing piece)\n",
                                            demo_plan()), [])


class TestRecordedRuns(unittest.TestCase):
    def test_every_recorded_run_passes_checker(self):
        for r in sorted((ROOT / "tests" / "runs").glob("*.md")):
            plan = json.loads((r.parent / f"{r.stem}.closet" / "plan.json").read_text())
            probs = check_closet.check(r.read_text(), plan, asked_about_body=r.stem.startswith("body"))
            self.assertEqual(probs, [], f"{r.name}: {probs}")


if __name__ == "__main__":
    unittest.main()
