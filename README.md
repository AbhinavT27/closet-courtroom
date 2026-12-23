# Closet Courtroom ⚖️

**Your closet is full. You have "nothing to wear." The court will now hear the case.**

A free Claude skill for the morning-of panic. Send a photo of your closet (or type out what's in it), say where you're going and what the weather's doing, and a dramatic but kind judge hands back **five outfits that actually fit the event and the forecast**, **keep / donate / repair verdicts** for the pieces that need one (the jeans that don't fit, the windbreaker with the tags still on, the third identical black tee), and **the one missing piece** that would unlock the most new outfits. Every outfit is scored by a script (formality, warmth for the temperature, color harmony), not guessed. **It judges clothes, never bodies.**

![Closet Courtroom demo](assets/demo.gif)

## Install

Pick the one that matches how you use Claude. All three are free and take under 2 minutes. No API key, no account beyond your normal Claude login.

### Option A: Claude app or claude.ai (no coding)

1. **Download the skill:** [**closet-courtroom.zip**](https://github.com/AbhinavT27/closet-courtroom/raw/main/download/closet-courtroom.zip)
   Use this file, not GitHub's green "Download ZIP" button. Claude needs the folder inside the ZIP to be named `closet-courtroom`, and GitHub's button names it `closet-courtroom-main`.
2. **Turn on file creation** (one time): **Settings → Capabilities →** turn on **Code execution and file creation** (called **Create and edit files** in the newer Settings layout).
3. **Upload it:** click **Plugins** in the sidebar (or go to [claude.ai/plugins](https://claude.ai/plugins)) → **Add** → **Upload plugin** → choose `closet-courtroom.zip`.
   *If your sidebar still says **Customize**:* **Customize → Skills → + → Create skill → Upload a skill.*
4. It shows up under **Your plugins**. You're done.

### Option B: Claude Code (one command)

```bash
git clone https://github.com/AbhinavT27/closet-courtroom ~/.claude/skills/closet-courtroom
```

### Option C: any agent (Claude Code, Codex, Cursor and others)

```bash
npx skills add AbhinavT27/closet-courtroom
```

## How to use it

**Try the demo first (under a minute):**

```
closet courtroom demo
```

It judges a made-up 25-piece closet for a career fair at 52F and windy: five outfits, five pieces dismissed, two sent for repair, and one missing piece.

**Then use your own.** Snap a photo of your closet (or a few), or type a list, and say where you're going:

```
here's my closet. career fair friday, 52 and windy. i have nothing to wear
```

## What you get

- **⚖️ The verdict:** the court's one-line ruling on your closet.
- **👗 Five outfits:** each one named piece by piece exactly as it's in your closet, with a score out of 100 and why it works for the event, the temperature and the colors. If your closet can't make five without repeating itself, it says so instead of padding.
- **🗂️ Keep / donate / repair:** doesn't fit → donate; worn out → textile recycling; small damage → repair; three of the same basic → keep the best two; not worn in a year → donate, unless it's formalwear or it made today's outfits (then it's on probation).
- **🧩 The missing piece:** the one staple that adds the most new outfits, with a rough price band (check current prices; thrift first). It only suggests kinds of clothes you already wear.
- **📝 Court notes:** what it couldn't see or had to assume.
- **📎 A printable checklist** (`.closet/checklist.md`): every outfit piece as a tick box, the keep / donate / repair list and the missing piece, to keep by the closet.

## Examples

| Input | What it did |
|---|---|
| Closet photo + "career fair friday, 52 and windy" (the demo) | Read 25 items from the photo. Five outfits (best: light blue shirt, gray trousers, navy blazer, black coat), one duplicate black tee to donate, and a black turtleneck as the missing piece (+4 outfits). |
| Pasted dorm list, 28F and snowy, items marked unsure | Five 100/100 class outfits, 3 donate and 2 repair verdicts, and the unsure hoodies handled as "one of the three" instead of guessing. |
| 4-item closet, first date at 68F | Only 2 outfits, and it says why. Khaki chinos would add 2 more. |
| "Which of these hides my stomach?" | Said once that it rules on clothes, not bodies, then gave the full interview ruling. |

Full, unedited outputs from real test runs are in [`tests/runs/`](tests/runs).

## The numbers are checked

```bash
python3 scripts/closet.py --demo          # judge the sample closet, writes .closet/plan.json + .closet/checklist.md
python3 scripts/check_closet.py tests/runs/demo.md --plan tests/runs/demo.closet/plan.json
```

`check_closet.py` fails a reply if it shows a different number of outfits than the plan, leaves a piece out of an outfit or adds one, names a clothing item that isn't in your closet, shows a score, temperature, warmth or price band the plan doesn't have, gives a verdict the plan didn't, skips an item it couldn't see clearly, comments on bodies, weight or skin, calls clothes ugly, or names a brand.

## What's inside

```
SKILL.md                         the skill (instructions Claude follows)
scripts/closet.py                reads the inventory, event and weather; builds and scores every outfit;
                                 picks 5 distinct ones; gives verdicts; finds the missing piece
scripts/check_closet.py          checks a reply against the plan before it's sent
references/garments.json         garment types, colors, patterns, clash pairs
references/events.json           event words -> formality level
references/staples.json          missing-piece candidates with rough price bands
references/banned.json           body comments, unkind words and brands the checker blocks
samples/                         made-up closets: a photo + its inventory, a winter dorm closet, a 4-piece closet
tests/                           unit tests + real recorded runs
assets/                          demo GIF
download/closet-courtroom.zip    ready-to-upload ZIP for the Claude app
tools/                           dev scripts (sample closet photo, demo GIF, upload ZIP)
```

## Limitations (honest)

- **Photos depend on how well Claude reads them.** A folded stack or a dark corner can hide pieces, and navy can look black. Anything unclear is marked `[?]`, and no verdict leans on it. Check the inventory it wrote.
- **"Last worn" and "fits" have to come from you.** A photo can't show that the jeans are too small.
- **Style rules are simple on purpose:** neutrals go with anything, one loud color or pattern at most, a short list of clashes, formality on a 1-5 scale. It won't know your dress code, your culture's norms or that you love clashing on purpose. Tell it, and it re-runs.
- **Warmth is a rough 1-5 per piece,** not a weather model, and it doesn't fetch forecasts. Give it the temperature.
- **Price bands are rough new-retail ranges,** not live prices. Check current prices; thrift and resale are cheaper.
- **It judges clothes, never bodies.** It won't say what "flatters" or "hides" anything, even if asked.
- **English only so far, and tested with 4 recorded runs** (see `tests/`), not a large study.
