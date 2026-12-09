#!/usr/bin/env python3
"""Pick a fresh visual / audio / script style for today's explainer.

Usage:  python3 tools/pick_style.py "<category or topic words>" [YYYY-MM-DD] [--repo DIR]
Prints a JSON object to merge into spec.json:  {"voice","speed","style":{...},"script_pattern":..., "hint":...}

It adapts to the subject (category keywords -> background effect, music mood, trend indicator),
then avoids whatever the most recent videos used (voice, effect, indicator, music, transitions, script pattern),
so two days in a row never look, sound or read the same.
"""
import glob, hashlib, json, os, random, sys

VOICES = ["am_michael", "af_heart", "bm_george", "am_adam", "af_nicole", "bf_emma", "am_eric", "af_sarah",
          "bm_lewis", "am_onyx", "af_bella", "bm_daniel", "am_echo", "bf_isabella", "af_nova", "am_fenrir"]
SPEED = (0.82, 0.90)
TRANS = ["wipe", "slide", "flash", "blinds", "iris"]
ZOOMS = ["in", "out", "drift"]
ARROWS = ["arrow", "chevrons", "gauge", "badge"]
SCRIPTS = {
    "question": "Every heading is a question the narration answers. Hook is a question.",
    "analogy": "One everyday analogy (pizza slices, bathtub, lemonade stand) carries the whole video.",
    "myth": "Myth versus fact: state the common belief, then correct it with the real numbers.",
    "three_numbers": "Three numbers, one per scene, each unpacked in plain words.",
    "timeline": "Walk through what happened step by step, in order, like a short story.",
    "before_after": "Contrast before and after, or two sides, then explain what changed.",
    "character": "Follow one imaginary person (a saver, a shop owner, a lender) through the mechanism.",
}
# keyword -> (fx options, music options, arrow options, default tone)
SUBJECTS = [
    (("bond", "yield", "treasury", "rate", "auction", "debt"), ["curve", "bars"], ["calm", "sleek"], ["gauge", "chevrons"]),
    (("commodit", "oil", "gas", "gold", "energy", "crude", "copper", "wheat"), ["bars", "curve"], ["tense", "drive"], ["chevrons", "arrow"]),
    (("currenc", "forex", "yen", "dollar", "euro", "exchange rate"), ["glyphs", "curve"], ["sleek", "calm"], ["badge", "gauge"]),
    (("ipo", "listing", "debut", "earnings", "company", "buyback", "share"), ["burst", "candles"], ["upbeat", "bright"], ["badge", "arrow"]),
    (("etf", "fund", "index", "hedge", "portfolio", "allocation"), ["pie", "candles"], ["calm", "bright"], ["gauge", "badge"]),
    (("mechanic", "institution", "exchange", "trading", "order", "market maker", "clearing", "settlement", "volatil", "vix"), ["book", "bars"], ["drive", "sleek"], ["chevrons", "gauge"]),
    (("stock", "equit", "nasdaq", "s&p", "dow", "selloff", "rally", "correction"), ["candles", "bars"], ["bright", "tense"], ["arrow", "chevrons"]),
]


def history(repo, n=4):
    out = []
    for p in sorted(glob.glob(os.path.join(repo, "20*", "spec*.json")))[::-1]:
        try:
            s = json.load(open(p))
        except Exception:
            continue
        out.append((os.path.dirname(p), s))
    # newest folders first, one spec per folder (prefer the posted spec.json)
    seen, res = set(), []
    for d, s in out:
        if d in seen:
            continue
        seen.add(d)
        res.append(s)
    return res[:n]


def pick(options, used, rnd):
    fresh = [o for o in options if o not in used]
    return rnd.choice(fresh or options)


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    repo = sys.argv[sys.argv.index("--repo") + 1] if "--repo" in sys.argv else os.path.join(os.path.dirname(__file__), "..")
    cat = (a[0] if a else "").lower()
    date = a[1] if len(a) > 1 else "today"
    rnd = random.Random(int(hashlib.sha256((cat + date).encode()).hexdigest(), 16))
    hist = history(repo)
    used = lambda f: [f(s) for s in hist if f(s)]
    fx_opts, mu_opts, ar_opts = ["candles", "curve", "bars", "book", "pie", "glyphs", "burst"], ["bright", "calm", "tense", "upbeat", "sleek", "drive", "piano_drama"], ARROWS
    for kws, fx, mu, ar in SUBJECTS:
        if any(k in cat for k in kws):
            fx_opts, mu_opts, ar_opts = fx, mu, ar
            break
    st = lambda s: s.get("style", {})
    fx = pick(fx_opts, used(lambda s: st(s).get("fx"))[:2], rnd)
    mu = pick(mu_opts, used(lambda s: st(s).get("music"))[:2], rnd)
    ar = pick(ar_opts, used(lambda s: st(s).get("arrow"))[:2], rnd)
    voice = pick(VOICES, used(lambda s: s.get("voice"))[:6], rnd)
    script = pick(list(SCRIPTS), used(lambda s: s.get("script_pattern"))[:3], rnd)
    trans = TRANS[:]
    rnd.shuffle(trans)
    last_t = used(lambda s: (st(s).get("transitions") or [None])[0])
    if last_t and trans[0] == last_t[0]:
        trans = trans[1:] + trans[:1]
    zooms = ZOOMS[:]
    rnd.shuffle(zooms)
    speed = round(rnd.uniform(*SPEED), 2)
    print(json.dumps({
        "voice": voice, "speed": speed, "theme": "terminal", "vivid": True, "music": True,
        "script_pattern": script, "script_hint": SCRIPTS[script],
        "style": {"fx": fx, "arrow": ar, "music": mu, "transitions": trans, "zooms": zooms},
    }, indent=1))


if __name__ == "__main__":
    main()
