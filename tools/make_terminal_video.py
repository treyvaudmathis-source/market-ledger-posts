#!/usr/bin/env python3
"""Market Ledger TERMINAL-style explainer generator (vertical 1080x1920, voice-over, dark finance-terminal look).
Reuses the voice (Kokoro) and piano code of make_explainer_video.py (must sit in the same folder).
Usage: python3 -I make_terminal_video.py spec.json OUT.mp4 [--models DIR] [--preview DIR [--preview-only]]
Scene types: cover, chart, stat, table, bars, note, outro.  See SPEC notes at the bottom of this file.
"""
import importlib.util, json, math, os, re, shutil, subprocess, sys, textwrap
from multiprocessing import Pool

import numpy as np
import skia

_p = importlib.util.spec_from_file_location("base", os.path.join(os.path.dirname(os.path.abspath(__file__)), "make_explainer_video.py"))
base = importlib.util.module_from_spec(_p)
_p.loader.exec_module(base)

W, H, FPS, LEAD, TAIL = base.W, base.H, base.FPS, base.LEAD, base.TAIL
ease, clamp = base.ease, base.clamp

BG = (8, 11, 16)
PANEL = (15, 20, 29)
LINE = (34, 43, 58)
TXT = (230, 236, 244)
DIM = (122, 135, 154)
GREEN = (0, 214, 143)
RED = (255, 75, 92)
AMBER = (255, 176, 32)
CYAN = (56, 189, 248)
NAMED = {"green": GREEN, "red": RED, "amber": AMBER, "cyan": CYAN, "dim": DIM, "white": TXT, "gray": DIM}


def C(c, default=TXT):
    if c is None:
        return default
    if isinstance(c, str):
        if c in NAMED:
            return NAMED[c]
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(c)


P = base.paint
sk = base.sk
_F = {}


def F(kind, size):
    key = (kind, size)
    if key not in _F:
        names = {"mono": ["LiberationMono-Regular.ttf", "DejaVuSansMono.ttf"], "monob": ["LiberationMono-Bold.ttf", "DejaVuSansMono-Bold.ttf"],
                 "sans": ["LiberationSans-Regular.ttf", "DejaVuSans.ttf"], "sansb": ["LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"]}[kind]
        path = base.find_font(names)
        tf = skia.Typeface.MakeFromFile(path) if path else skia.Typeface.MakeDefault()
        f = skia.Font(tf, size)
        f.setSubpixel(True)
        _F[key] = f
    return _F[key]


def T(cv, s, x, y, kind, size, c, a=1.0, align="left"):
    f = F(kind, size)
    w = f.measureText(s)
    if align == "center":
        x -= w / 2
    elif align == "right":
        x -= w
    cv.drawString(s, x, y, f, P(c, a))
    return w


def rrect(cv, x, y, w, h, r, c, a=1.0, stroke=0):
    cv.drawRoundRect(skia.Rect.MakeXYWH(x, y, w, h), r, r, P(c, a, stroke))


def tri(cv, cx, cy, s, up, c, a=1.0):
    pa = skia.Path()
    if up:
        pa.moveTo(cx - s, cy + s * 0.7); pa.lineTo(cx + s, cy + s * 0.7); pa.lineTo(cx, cy - s * 0.8)
    else:
        pa.moveTo(cx - s, cy - s * 0.7); pa.lineTo(cx + s, cy - s * 0.7); pa.lineTo(cx, cy + s * 0.8)
    pa.close()
    cv.drawPath(pa, P(c, a))


def fmt(v, dec=0, prefix="", suffix=""):
    s = f"{abs(v):,.{dec}f}"
    return ("-" if v < 0 else "") + prefix + s + suffix


def parse_accent(s):
    out, acc = [], False
    for part in re.split(r"(\[\[|\]\])", s):
        if part == "[[":
            acc = True
        elif part == "]]":
            acc = False
        elif part:
            out.append((part, acc))
    return out


def wrap_rich(s, kind, size, maxw):
    """lines of words; a word is a list of (text, accent) segments (punctuation sticks to the word before it)."""
    f = F(kind, size)
    words, cur = [], None
    acc = False
    for part in re.split(r"(\[\[|\]\])", s):
        if part == "[[":
            acc = True
        elif part == "]]":
            acc = False
        elif part:
            toks = re.split(r"( +)", part)
            for tk in toks:
                if tk == "":
                    continue
                if tk.strip() == "":
                    cur = None
                else:
                    if cur is None:
                        cur = []
                        words.append(cur)
                    cur.append((tk, acc))
    wl = lambda w: sum(f.measureText(t) for t, _ in w)
    lines, line, cw = [], [], 0
    sp = f.measureText(" ")
    for w in words:
        ww = wl(w)
        if line and cw + sp + ww > maxw:
            lines.append(line); line, cw = [], 0
        cw += (sp if line else 0) + ww
        line.append(w)
    if line:
        lines.append(line)
    return lines


def draw_rich(cv, s, x, y, kind, size, maxw, c, accent, a=1.0, lh=1.18, align="left", reveal=1.0):
    lines = wrap_rich(s, kind, size, maxw)
    f = F(kind, size)
    sp = f.measureText(" ")
    total_words = sum(len(l) for l in lines)
    shown = 0
    for li, l in enumerate(lines):
        lw = sum(sum(f.measureText(t) for t, _ in w) for w in l) + sp * (len(l) - 1)
        cx = x + (maxw - lw) / 2 if align == "center" else x
        for w in l:
            shown += 1
            wa = clamp(reveal * (total_words + 1) - (shown - 1)) * a
            for t, acc in w:
                if wa > 0:
                    cv.drawString(t, cx, y + li * size * lh, f, P(accent if acc else c, wa))
                cx += f.measureText(t)
            cx += sp
    return y + len(lines) * size * lh, len(lines)


# ---------------------------------------------------------------- backgrounds / chrome
_BGI = None


def bg_image():
    global _BGI
    if _BGI is None:
        s = skia.Surface(W, H)
        c = s.getCanvas()
        c.clear(sk(BG))
        for (cx, cy, r, col, a) in ((W * 0.85, 250, 760, GREEN, 0.10), (W * 0.1, 1500, 820, CYAN, 0.08)):
            sh = skia.GradientShader.MakeRadial((cx, cy), r, [sk(col, a), sk(col, 0.0)])
            pp = skia.Paint(AntiAlias=True)
            pp.setShader(sh)
            c.drawRect(skia.Rect.MakeWH(W, H), pp)
        gp = P(LINE, 0.55, 1.5)
        for x in range(0, W + 1, 90):
            c.drawLine(x, 0, x, H, gp)
        for y in range(0, H + 1, 90):
            c.drawLine(0, y, W, y, gp)
        _BGI = s.makeImageSnapshot()
    return _BGI


def chrome(cv, gt, meta):
    # brand bar
    rrect(cv, 70, 218, 12, 40, 3, AMBER)
    T(cv, "MARKET LEDGER", 98, 252, "monob", 34, AMBER)
    T(cv, "TERMINAL", 98 + F("monob", 34).measureText("MARKET LEDGER ") + 2, 252, "mono", 34, DIM)
    live = 0.5 + 0.5 * math.sin(gt * 5)
    cv.drawCircle(W - 500, 238, 8, P(RED, 0.4 + 0.6 * live))
    T(cv, "LIVE", W - 480, 248, "monob", 28, TXT)
    T(cv, meta.get("date", ""), W - 70, 248, "mono", 28, DIM, align="right")
    # ticker tape
    rrect(cv, 0, 284, W, 58, 0, PANEL)
    cv.drawLine(0, 284, W, 284, P(LINE, 1, 2))
    cv.drawLine(0, 342, W, 342, P(LINE, 1, 2))
    items = meta.get("ticker") or []
    if not items:
        return
    segs, tot = [], 0
    for it in items:
        s1, s2 = it["s"], it["v"]
        pct = it["c"]
        s3 = f"{pct:+.2f}%"
        w = F("monob", 28).measureText(s1) + 14 + F("mono", 28).measureText(s2) + 14 + 22 + F("monob", 28).measureText(s3) + 60
        segs.append((it, s1, s2, s3, w)); tot += w
    off = (gt * 110) % tot
    cv.save()
    cv.clipRect(skia.Rect.MakeXYWH(0, 285, W, 56))
    x = -off
    for rep in range(3):
        for (it, s1, s2, s3, w) in segs:
            if -w < x < W:
                col = GREEN if it["c"] >= 0 else RED
                xx = x + T(cv, s1, x, 322, "monob", 28, TXT) + 14
                xx += T(cv, s2, xx, 322, "mono", 28, DIM) + 14
                tri(cv, xx + 9, 312, 8, it["c"] >= 0, col)
                T(cv, s3, xx + 26, 322, "monob", 28, col)
            x += w
    cv.restore()


def head(cv, sc, t, y=462):
    h = sc.get("h")
    if not h:
        return y
    a = ease((t - 0.1) / 0.4)
    rrect(cv, 70, y - 54, 8, 150 if len(wrap_rich(h, "sansb", 64, 880)) > 1 else 78, 3, AMBER, a)
    yb, n = draw_rich(cv, h, 100, y, "sansb", 64, 880, TXT, AMBER, a, lh=1.16, reveal=ease((t - 0.1) / 0.6))
    return yb


# ---------------------------------------------------------------- scene types
def panel(cv, x, y, w, h, a=1.0):
    rrect(cv, x, y, w, h, 18, PANEL, a)
    rrect(cv, x, y, w, h, 18, LINE, a, 2)


def inv_ease(y):
    lo, hi = 0.0, 1.0
    for _ in range(30):
        m = (lo + hi) / 2
        if ease(m) < y:
            lo = m
        else:
            hi = m
    return lo


def d_chart(cv, sc, t, da):
    pts = sc["points"]
    n = len(pts)
    ytop = sc.get("panel_y", 630)
    px, pw, ph = 60, W - 120, 720
    panel(cv, px, ytop, pw, ph)
    up = pts[-1] >= pts[0]
    col = C(sc.get("color")) if sc.get("color") else (GREEN if up else RED)
    draw_t = max(2.6, da * 0.78)
    q = ease(clamp((t - 0.45) / draw_t))
    hi = q * (n - 1)
    i0 = int(hi)
    fr = hi - i0
    cur = pts[i0] + (pts[min(n - 1, i0 + 1)] - pts[i0]) * fr
    dec = sc.get("decimals", 2)
    pre = sc.get("prefix", "$")
    # header
    T(cv, sc.get("symbol", ""), px + 34, ytop + 62, "monob", 40, AMBER)
    T(cv, sc.get("name", ""), px + 34, ytop + 100, "sans", 26, DIM)
    T(cv, fmt(cur, dec, pre), px + pw - 34, ytop + 78, "sansb", 74, TXT, align="right")
    pct = (cur / pts[0] - 1) * 100
    pc = GREEN if pct >= 0 else RED
    ptxt = f"{pct:+.1f}%" if abs(pct) < 1000 else f"{pct:+,.0f}%"
    pw2 = F("monob", 32).measureText(ptxt) + 70
    rrect(cv, px + pw - 34 - pw2, ytop + 100, pw2, 48, 24, pc, 0.18)
    tri(cv, px + pw - 34 - pw2 + 28, ytop + 124, 9, pct >= 0, pc)
    T(cv, ptxt, px + pw - 34 - pw2 + 48, ytop + 135, "monob", 32, pc)
    T(cv, sc.get("since", ""), px + 34, ytop + 140, "mono", 24, DIM)
    # plot
    gx0, gx1 = px + 36, px + pw - 120
    gy0, gy1 = ytop + 200, ytop + ph - 90
    lo = sc.get("min", min(pts)); hi_v = sc.get("max", max(pts))
    span = (hi_v - lo) or 1
    lo -= span * 0.06; hi_v += span * 0.10; span = hi_v - lo
    X = lambda i: gx0 + (gx1 - gx0) * i / max(1, n - 1)
    Y = lambda v: gy1 - (gy1 - gy0) * (v - lo) / span
    for k in range(5):
        yy = gy0 + (gy1 - gy0) * k / 4
        cv.drawLine(gx0, yy, gx1 + 10, yy, P(LINE, 0.9, 1.5))
        T(cv, fmt(hi_v - span * k / 4, 0 if span > 20 else 1, pre), gx0 + 6, yy - 10, "mono", 22, DIM, 0.8)
    xl = sc.get("xlabels") or []
    for k, lab in enumerate(xl):
        T(cv, lab, gx0 + (gx1 - gx0) * k / max(1, len(xl) - 1), gy1 + 50, "mono", 24, DIM,
          align="left" if k == 0 else ("right" if k == len(xl) - 1 else "center"))
    path = skia.Path()
    path.moveTo(X(0), Y(pts[0]))
    for i in range(1, i0 + 1):
        path.lineTo(X(i), Y(pts[i]))
    hx = X(hi)
    hy = Y(cur)
    path.lineTo(hx, hy)
    fill = skia.Path(path)
    fill.lineTo(hx, gy1); fill.lineTo(X(0), gy1); fill.close()
    pp = skia.Paint(AntiAlias=True)
    pp.setShader(skia.GradientShader.MakeLinear([(0, gy0), (0, gy1)], [sk(col, 0.34), sk(col, 0.0)]))
    cv.drawPath(fill, pp)
    for wgt, al in ((16, 0.07), (9, 0.14), (4.5, 1.0)):
        cv.drawPath(path, P(col, al, wgt))
    # annotations
    for k, an in enumerate(sc.get("annotations", [])):
        ai = an["i"]
        reach = 0.45 + draw_t * inv_ease(ai / max(1, n - 1))
        if t >= reach:
            ap = ease((t - reach) / 0.4)
            ax, ay = X(ai), Y(pts[ai])
            ac = C(an.get("color"), AMBER)
            lvl = k % 2
            by = gy0 + 6 + lvl * 64
            for yy in range(int(by + 48), int(ay), 14):
                cv.drawLine(ax, yy, ax, min(yy + 7, ay), P(ac, 0.55 * ap, 2))
            cv.drawCircle(ax, ay, 9 * ap, P(ac, ap))
            tw = F("monob", 26).measureText(an["text"]) + 36
            bx = clamp(ax - tw / 2, gx0, gx1 + 60 - tw)
            rrect(cv, bx, by + (1 - ap) * 14, tw, 48, 10, BG, ap)
            rrect(cv, bx, by + (1 - ap) * 14, tw, 48, 10, ac, ap, 2.5)
            T(cv, an["text"], bx + 18, by + 33 + (1 - ap) * 14, "monob", 26, ac, ap)
    # head marker + price tag
    pulse = 0.5 + 0.5 * math.sin(t * 7)
    cv.drawCircle(hx, hy, 18 + 8 * pulse, P(col, 0.18))
    cv.drawCircle(hx, hy, 9, P(col))
    cv.drawCircle(hx, hy, 4, P(BG))
    for xx in range(int(hx), int(gx1 + 6), 16):
        cv.drawLine(xx, hy, min(xx + 8, gx1 + 6), hy, P(col, 0.5, 1.5))
    rrect(cv, gx1 + 8, hy - 20, 104, 40, 8, col)
    T(cv, fmt(cur, 0 if cur > 99 else 1), gx1 + 60, hy + 8, "monob", 24, BG, align="center")


def d_stat(cv, sc, t, da):
    ytop = sc.get("panel_y", 630)
    panel(cv, 60, ytop, W - 120, 700)
    col = C(sc.get("color"), GREEN)
    T(cv, sc.get("label", "").upper(), W / 2, ytop + 90, "monob", 32, DIM, align="center")
    q = ease(clamp((t - 0.4) / 1.8))
    v0 = sc.get("from", 0)
    v = v0 + (sc["value"] - v0) * q
    s = fmt(v, sc.get("decimals", 0), sc.get("prefix", ""), sc.get("suffix", ""))
    size = sc.get("size", 210)
    while F("sansb", size).measureText(s) > W - 200 and size > 60:
        size -= 6
    T(cv, s, W / 2, ytop + 340, "sansb", size, col, align="center")
    cv.drawLine(150, ytop + 400, W - 150, ytop + 400, P(LINE, 1, 2))
    if sc.get("sub"):
        sa = ease((t - 1.6) / 0.5)
        yb, _ = draw_rich(cv, sc["sub"], 120, ytop + 480, "sans", 40, W - 240, TXT, AMBER, sa, align="center")
    if sc.get("from_label"):
        T(cv, sc["from_label"], W / 2, ytop + 640, "mono", 28, DIM, ease((t - 1.0) / 0.5), "center")


def pill(cv, x, y, text, col, a=1.0, size=28):
    w = F("monob", size).measureText(text) + 40
    rrect(cv, x, y, w, size + 22, (size + 22) / 2, col, 0.18 * a)
    T(cv, text, x + 20, y + size + 4, "monob", size, col, a)
    return w


def d_table(cv, sc, t, da):
    rows = sc["rows"]
    ytop = sc.get("panel_y", 630)
    rh = 168
    for i, r in enumerate(rows):
        st = 0.45 + i * max(0.7, (da * 0.62) / max(1, len(rows)))
        p = ease((t - st) / 0.45)
        if p <= 0:
            continue
        y = ytop + i * (rh + 18) + (1 - p) * 40
        col = C(r.get("color"), DIM)
        panel(cv, 60, y, W - 120, rh, p)
        rrect(cv, 60, y + 16, 10, rh - 32, 4, col, p)
        T(cv, r["s"], 110, y + 78, "monob", 44, TXT, p)
        T(cv, r.get("n", ""), 110, y + 128, "mono", 28, DIM, p)
        T(cv, r["v"], W - 100, y + 92, "sansb", 64, col if r.get("color") else TXT, p, "right")
        flash = clamp(1 - (t - st) / 0.5) * p
        if flash > 0:
            rrect(cv, 60, y, W - 120, rh, 18, col, 0.22 * flash)
        if r.get("tag"):
            T(cv, r["tag"], W - 100, y + 138, "monob", 28, col, p, "right")


def d_bars(cv, sc, t, da):
    items = sc["items"]
    ytop = sc.get("panel_y", 630)
    panel(cv, 60, ytop, W - 120, 120 + len(items) * 200)
    mx = sc.get("max") or max(abs(i["value"]) for i in items)
    for k, it in enumerate(items):
        st = 0.5 + k * 0.7
        p = ease((t - st) / 1.1)
        y = ytop + 70 + k * 200
        col = C(it.get("color"), GREEN)
        T(cv, it["label"], 110, y + 20, "monob", 34, TXT, clamp(p * 3))
        bw = (W - 340) * abs(it["value"]) / mx * p
        rrect(cv, 110, y + 44, W - 340, 54, 10, LINE, 0.7)
        if bw > 1:
            rrect(cv, 110, y + 44, bw, 54, 10, col, 0.9)
        T(cv, it["display"], W - 100, y + 20, "sansb", 54, col, clamp(p * 2), "right")


def d_note(cv, sc, t, da, numbered=False):
    ytop = sc.get("panel_y", 630)
    lines = sc["lines"]
    wrapped = []
    for ln in lines:
        wr = textwrap.wrap(ln["text"], 31) or [""]
        wrapped.append((ln, wr))
    rows = sum(len(w) for _, w in wrapped)
    hh = 150 + rows * 58 + len(lines) * 34
    panel(cv, 60, ytop, W - 120, hh)
    cv.drawLine(60, ytop + 74, W - 60, ytop + 74, P(LINE, 1, 2))
    for k, cc in enumerate((RED, AMBER, GREEN)):
        cv.drawCircle(104 + k * 36, ytop + 37, 10, P(cc, 0.9))
    T(cv, sc.get("title", "NOTE.TXT"), W - 94, ytop + 47, "mono", 26, DIM, align="right")
    total = sum(len(l["text"]) for l in lines)
    typed = int(total * clamp((t - 0.4) / max(1.5, da * 0.75)))
    y = ytop + 140
    count = 0
    for li, (ln, wr) in enumerate(wrapped):
        col = C(ln.get("color"), TXT)
        full = len(ln["text"])
        shown_in_line = clamp(typed - count, 0, full)
        count += full
        if shown_in_line <= 0 and li > 0:
            break
        prefix = f"{li + 1:02d}" if numbered else ">"
        T(cv, prefix, 100, y, "monob", 38, AMBER)
        used = 0
        for r_i, seg in enumerate(wr):
            take = int(clamp(shown_in_line - used, 0, len(seg)))
            T(cv, seg[:take], 100 + (70 if numbered else 44), y, "mono", 38, col)
            if take > 0 and take < len(seg) or (r_i == len(wr) - 1 and shown_in_line < full and take == len(seg)):
                cx = 100 + (70 if numbered else 44) + F("mono", 38).measureText(seg[:take])
                if int(t * 3) % 2 == 0:
                    rrect(cv, cx + 2, y - 30, 20, 38, 2, AMBER)
            used += len(seg)
            y += 58
        y += 34
    if typed >= total and int(t * 2.5) % 2 == 0 and not numbered:
        rrect(cv, 100, y - 20, 20, 38, 2, AMBER, 0.9)


def d_cover(cv, sc, t, da):
    say = sc["say"].lower()
    cue = sc.get("title_cue", "").lower()
    frac = say.index(cue) / max(1, len(say)) if cue and cue in say else 0.5
    tcard = LEAD + frac * da
    # faint chart behind
    pts = sc.get("points")
    if pts:
        n = len(pts)
        lo, hi = min(pts), max(pts)
        q = ease(clamp((t - 0.2) / max(3.0, tcard * 1.2)))
        path = skia.Path()
        for i in range(int(q * (n - 1)) + 1):
            x = 40 + (W - 80) * i / (n - 1)
            y = 1280 - 700 * (pts[i] - lo) / ((hi - lo) or 1)
            (path.lineTo if i else path.moveTo)(x, y)
        colr = GREEN if pts[-1] >= pts[0] else RED
        for wgt, al in ((18, 0.05), (9, 0.1), (4, 0.55)):
            cv.drawPath(path, P(colr, al, wgt))
    k = ease((t - tcard + 0.25) / 0.5)
    ha = 1 - 0.78 * k
    # hook
    pa_ = 1 - k
    rrect(cv, 70, 450, 300, 50, 25, RED, 0.18 * pa_)
    cv.drawCircle(104, 475, 8, P(RED, pa_))
    T(cv, "MARKET MOVER", 126, 486, "monob", 28, RED, pa_)
    yb, _ = draw_rich(cv, sc["hook"], 70, 640 - 190 * k, "sansb", 82 - 24 * k, 940, TXT, AMBER, ha, lh=1.14,
                      reveal=clamp((t - 0.1) / max(1.4, tcard * 0.8)))
    if k > 0:
        ty = 900
        cv.save()
        cv.translate((1 - k) * 90, 0)
        panel(cv, 60, ty, W - 120, 470, k)
        T(cv, "TODAY'S EXPLAINER", 100, ty + 70, "monob", 28, AMBER, k)
        yb, _ = draw_rich(cv, sc["h"], 100, ty + 170, "sansb", 78, 880, TXT, AMBER, k, lh=1.12, reveal=k)
        T(cv, sc.get("sub", ""), 100, ty + 430, "mono", 24, DIM, k)
        cv.restore()


def d_outro(cv, sc, t, da):
    sc2 = dict(sc)
    sc2["title"] = "TAKEAWAYS.TXT"
    sc2["lines"] = sc["lines"]
    d_note(cv, sc2, t, da * 0.8, numbered=True)
    p = ease((t - da * 0.7) / 0.5)
    pulse = 0.85 + 0.15 * math.sin(t * 6)
    y = 1120
    rrect(cv, 60, y, W - 120, 120, 60, AMBER, p * pulse)
    T(cv, "FOLLOW MARKET LEDGER", W / 2, y + 56, "sansb", 44, BG, p, "center")
    T(cv, "ONE EXPLAINER A DAY", W / 2, y + 97, "monob", 28, BG, p, "center")


DRAW = {"chart": d_chart, "stat": d_stat, "table": d_table, "bars": d_bars, "note": d_note, "cover": d_cover, "outro": d_outro}


# ---------------------------------------------------------------- captions + frame
def captions(cv, sc, t, da):
    text = sc.get("cap") or sc["say"]
    words = text.split()
    if not words:
        return
    wts = [len(w) + 2 + (7 if w[-1] in ".?!" else 2 if w[-1] in ",;:" else 0) for w in words]
    tot = sum(wts)
    acc, starts = 0, []
    for w in wts:
        starts.append(LEAD + da * acc / tot)
        acc += w
    cur = 0
    for i, s in enumerate(starts):
        if t >= s:
            cur = i
    if t < LEAD - 0.05 or t > LEAD + da + 0.4:
        return
    chunks, c0, cl = [], 0, 0
    for i, w in enumerate(words):
        if cl and cl + 1 + len(w) > 24:
            chunks.append((c0, i)); c0, cl = i, 0
        cl += len(w) + (1 if cl else 0)
    chunks.append((c0, len(words)))
    for (a, b) in chunks:
        if a <= cur < b:
            seg = words[a:b]
            f = F("monob", 54)
            line = " ".join(seg)
            lw = f.measureText(line)
            x0 = W / 2 - lw / 2
            rrect(cv, x0 - 28, 1392, lw + 56, 96, 20, BG, 0.8)
            rrect(cv, x0 - 28, 1392, lw + 56, 96, 20, LINE, 1, 2)
            x = x0
            for j, w in enumerate(seg):
                gi = a + j
                c = AMBER if gi == cur else (TXT if gi < cur else DIM)
                cv.drawString(w, x, 1458, f, P(c))
                x += f.measureText(w + " ")
            break


def draw_frame(cv, sc, idx, t, da, meta, gstart):
    cv.drawImage(bg_image(), 0, 0)
    gt = gstart + t
    # moving scan line
    sy = (gt * 260) % (H + 400) - 200
    sh = skia.GradientShader.MakeLinear([(0, sy - 120), (0, sy)], [sk(GREEN, 0.0), sk(GREEN, 0.05)])
    pp = skia.Paint(); pp.setShader(sh)
    cv.drawRect(skia.Rect.MakeXYWH(0, sy - 120, W, 120), pp)
    chrome(cv, gt, meta)
    slide = 1 - ease(t / 0.38)
    cv.save()
    z = 1 + 0.025 * clamp(t / (da + 1))
    cv.translate(W / 2, 900); cv.scale(z, z); cv.translate(-W / 2, -900)
    cv.translate(slide * 140, 0)
    ky = sc["type"]
    if ky != "cover":
        head(cv, sc, t)
    DRAW[ky](cv, sc, t, da)
    cv.restore()
    if slide > 0.02:   # transition flash bar
        cv.drawRect(skia.Rect.MakeXYWH(0, 345, W, 6), P(AMBER, slide))
    captions(cv, sc, t, da)
    if sc.get("note"):
        ns = 23
        while F("mono", ns).measureText(sc["note"]) > W - 140 and ns > 14:
            ns -= 1
        T(cv, sc["note"], 70, 1542, "mono", ns, DIM, ease(t / 0.8))
    # progress bar
    T(cv, f"{idx + 1:02d}", W - 70, 1600, "monob", 26, DIM, align="right")


def render_scene(args):
    sc, idx, dur, da, out, meta, gstart = args
    surface = skia.Surface(W, H)
    cv = surface.getCanvas()
    n = int(round(dur * FPS))
    tmp = out + ".tmp.mp4"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-g", "60", "-r", str(FPS), tmp]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(n):
        draw_frame(cv, sc, idx, f / FPS, da, meta, gstart)
        pr.stdin.write(surface.makeImageSnapshot().tobytes())
    pr.stdin.close()
    if pr.wait() != 0:
        raise RuntimeError(f"ffmpeg failed on scene {idx}")
    os.replace(tmp, out)
    return out


def png_preview(sc, idx, t, da, path, meta, gstart):
    surface = skia.Surface(W, H)
    draw_frame(surface.getCanvas(), sc, idx, t, da, meta, gstart)
    surface.makeImageSnapshot().save(path, skia.kPNG)




# ---- original house-style backing track (piano stabs, four-on-the-floor, off-beat hats) ----
def house_build(bars=32, bpm=124):
    SR = base.SR
    rng = np.random.default_rng(11)
    beat = 60.0 / bpm
    total = bars * 4 * beat + 4
    out = np.zeros(int(SR * total))

    def add(y, start_beat):
        s0 = int(start_beat * beat * SR)
        e = min(len(out), s0 + len(y))
        if e > s0:
            out[s0:e] += y[: e - s0]

    t = np.arange(int(SR * 0.4)) / SR
    kick = np.sin(2 * np.pi * (45 * t + 75 * (1 - np.exp(-t * 30)) / 30 * 30 / 30 * 0 + 0)) * 0
    f = 48 + 90 * np.exp(-t * 28)
    kick = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 11) * 0.95
    n = int(SR * 0.12)
    tt = np.arange(n) / SR
    hat = rng.standard_normal(n) * np.exp(-tt * 55)
    hat = np.diff(hat, prepend=0) * 0.30
    nc = int(SR * 0.22)
    tc = np.arange(nc) / SR
    clap = rng.standard_normal(nc) * (np.exp(-tc * 24) + 0.6 * np.exp(-((tc - 0.012) * 90) ** 2))
    clap = np.diff(clap, prepend=0) * 0.22
    prog = [(45, [57, 60, 64, 67]), (41, [57, 60, 65, 69]), (48, [55, 60, 64, 67]), (43, [55, 59, 62, 67])]  # Am7 Fmaj7 C G
    stab = [0.0, 0.75, 1.5, 2.5, 3.0]       # syncopated stab positions inside a bar (beats)
    for b in range(bars):
        bt = b * 4
        root, chord = prog[(b // 2) % 4]
        for k in range(4):
            if b >= 1 or k >= 0:
                add(kick, bt + k)
            add(hat, bt + k + 0.5)
            if k in (1, 3) and b >= 2:
                add(clap, bt + k)
        # off-beat bass pulses
        for k in range(4):
            nb = base._note(root, 0.42 * beat * 2, 0.55, rng)
            add(nb, bt + k + 0.5)
        # piano stabs, a little sparser in the first bars
        if b >= 2:
            for j, pos in enumerate(stab):
                for nn in chord:
                    add(base._note(nn + 12 * (1 if j % 2 else 0), 0.9 * beat, 0.16, rng), bt + pos)
        if b % 8 >= 4 and b >= 8:      # simple top line
            for j, nn in enumerate([chord[3] + 12, chord[2] + 12, chord[3] + 12, chord[1] + 12]):
                add(base._note(nn, 0.7 * beat, 0.2, rng), bt + j)
    rev = out.copy()
    for d, g in [(0.083, 0.3), (0.131, 0.26), (0.197, 0.2)]:
        k = int(d * SR)
        rev[k:] += out[:-k] * g
    out = out * 0.8 + rev * 0.4
    out /= np.max(np.abs(out)) + 1e-9
    return (out * 0.9).astype(np.float32)


# ---------------------------------------------------------------- expressive voice-over
def synth_expressive(spec, wd, models):
    """More human delivery: phrase-level synthesis, varied pace, natural pauses, warm polish."""
    from kokoro_onnx import Kokoro
    import soundfile as sf
    m, v = base.ensure_models(models)
    k = Kokoro(m, v)
    voice = spec.get("voice", "af_heart")
    lang = "en-gb" if voice.startswith("b") else "en-us"
    speed = spec.get("speed", 1.0)
    n_sc = len(spec["scenes"])
    durs = []
    sr = 24000
    for i, sc in enumerate(spec["scenes"]):
        text = sc.get("tts") or sc["say"]
        sents = [x.strip() for x in re.findall(r"[^.!?]+[.!?]+|[^.!?]+$", text) if x.strip()]
        parts = []
        for j, snt in enumerate(sents):
            first, last_s = (i == 0 and j == 0), (i == n_sc - 1 and j == len(sents) - 1)
            # split long sentences into phrases at commas / dashes so the voice breathes
            phrases = [p.strip() for p in re.split(r"(?<=[,;:])\s+", snt) if p.strip()]
            for q, ph in enumerate(phrases):
                sp = speed
                if first:
                    sp *= 0.93                       # the hook: weighty
                elif i == 0:
                    sp *= 1.02
                elif snt.endswith("?"):
                    sp *= 0.97
                elif last_s:
                    sp *= 0.95                       # warm call to action
                else:
                    sp *= 1.04 if (j % 2 == 0) else 1.0
                if re.search(r"\d|percent|dollar", ph):
                    sp *= 0.96                       # numbers: a touch slower, clearer
                if q == len(phrases) - 1 and len(phrases) > 1:
                    sp *= 0.97                       # land the end of a sentence
                x, sr = k.create(ph, voice=voice, speed=sp, lang=lang)
                x = base._trim_silence(x, sr, keep=0.045)
                ramp = int(0.012 * sr)
                x[:ramp] *= np.linspace(0, 1, ramp)
                x[-ramp:] *= np.linspace(1, 0, ramp)
                parts.append(x)
                if q < len(phrases) - 1:
                    parts.append(np.zeros(int(0.13 * sr), dtype=x.dtype))      # comma breath
            if j < len(sents) - 1:
                pause = 0.5 if first else (0.36 if snt.endswith("?") else 0.26)
                parts.append(np.zeros(int(pause * sr), dtype=parts[-1].dtype))
        samples = np.concatenate(parts)
        raw = os.path.join(wd, f"raw{i}.wav")
        sf.write(raw, samples, sr)
        subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", raw, "-af",
                               "highpass=f=80,equalizer=f=180:t=q:w=1:g=1.5,equalizer=f=3500:t=q:w=1:g=2,equalizer=f=9000:t=h:w=1:g=1.5,"
                               "acompressor=threshold=-21dB:ratio=2.5:attack=10:release=140:makeup=1.8,alimiter=limit=0.95",
                               os.path.join(wd, f"a{i}.wav")])
        y, sr2 = sf.read(os.path.join(wd, f"a{i}.wav"))
        durs.append(len(y) / sr2)
    return durs, sr2


# ---------------------------------------------------------------- deep, slow background music
def build_deep(bars=26, bpm=50):
    """Low, slow, dark underscore: sub bass, warm pad, soft low piano. Original; same in every video."""
    SR = base.SR
    rng = np.random.default_rng(11)
    beat = 60.0 / bpm
    total = bars * 4 * beat + 8
    out = np.zeros(int(SR * total))
    midi = lambda n: 440.0 * 2 ** ((n - 69) / 12)

    def add(y, start_beat):
        st = int(start_beat * beat * SR)
        e = min(len(out), st + len(y))
        if st < len(out):
            out[st:e] += y[: e - st]

    def pad(n, dur, vel):
        t = np.arange(int(SR * dur)) / SR
        f = midi(n)
        y = (np.sin(2 * np.pi * f * t) + 0.6 * np.sin(2 * np.pi * (f + 0.7) * t) + 0.25 * np.sin(2 * np.pi * 2 * f * t) + 0.08 * np.sin(2 * np.pi * 3 * f * t))
        env = np.minimum(1, t / 1.6) * np.minimum(1, (dur - t) / 1.8)
        return y * env * vel

    def sub(n, dur, vel):
        t = np.arange(int(SR * dur)) / SR
        f = midi(n)
        y = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t)
        env = np.minimum(1, t / 0.25) * np.exp(-t * 0.18) * np.minimum(1, (dur - t) / 1.0)
        return y * env * vel

    prog = [(36, [48, 51, 55, 60]), (32, [48, 51, 56, 60]), (29, [48, 53, 56, 60]), (31, [47, 50, 55, 59])]  # Cm | Ab | Fm | G
    mel = [[(0, 67, 3), (3, 63, 1)], [(0, 65, 2), (2, 63, 2)], [(0, 60, 2), (2, 63, 2)], [(0, 62, 3), (3, 59, 1)]]
    for b in range(bars):
        bass, chord = prog[b % 4]
        bt = b * 4
        add(sub(bass, 4 * beat + 1.5, 0.9), bt)
        for n in chord[:3]:
            add(pad(n, 4 * beat + 2.0, 0.16), bt)
        for i, p in enumerate([0, 1, 2, 1]):                       # slow low arpeggio, one note per beat
            add(base._note(chord[p] - 12 + 12 * 0, 2.5 * beat, 0.30 + 0.05 * (i == 0), rng), bt + i)
        if b >= 4:
            for (bb, nn, dd) in mel[b % 4]:
                add(base._note(nn, dd * beat + 2.0, 0.30, rng), bt + bb)
    rev = out.copy()
    for d, g in [(0.11, 0.40), (0.19, 0.34), (0.29, 0.28), (0.43, 0.22), (0.61, 0.16)]:
        k = int(d * SR)
        rev[k:] += out[:-k] * g
    out = out * 0.65 + rev * 0.6
    out /= np.max(np.abs(out)) + 1e-9
    import soundfile as sf
    tmp = "/tmp/deep_raw.wav"
    sf.write(tmp, (out * 0.9).astype(np.float32), SR)
    subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-af", "lowpass=f=1500:p=2,highshelf=f=900:g=-6,volume=1.3,alimiter=limit=0.95", "/tmp/deep_lp.wav"])
    y, _ = sf.read("/tmp/deep_lp.wav")
    return y.astype(np.float32)


base.build = build_deep
base.MUSIC_VOL = 0.20


def main():
    a = sys.argv[1:]
    spec_path, out = a[0], a[1]
    models = a[a.index("--models") + 1] if "--models" in a else "/tmp/kokoro"
    prev = a[a.index("--preview") + 1] if "--preview" in a else None
    spec = json.load(open(spec_path))
    meta = {"date": spec.get("date", ""), "ticker": spec.get("ticker", [])}
    if spec.get("music", "house") == "house":
        base.build = house_build
        base.MUSIC_VOL = 0.2
    wd = "/tmp/mlv_work_term"
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(wd)
    if prev:
        os.makedirs(prev, exist_ok=True)
    da, sr = synth_expressive(spec, wd, models)
    durs = [LEAD + d + TAIL for d in da]
    total = sum(durs)
    starts = [sum(durs[:i]) for i in range(len(durs))]
    print(f"voice-over {sum(da):.1f}s, video {total:.1f}s, scenes: " + ", ".join(f"{d:.1f}" for d in durs))
    if total > 80:
        print(f"WARNING: video is {total:.0f}s, target is 60-75s - shorten the script")
    if prev:
        for i, sc in enumerate(spec["scenes"]):
            png_preview(sc, i, durs[i] - 0.9, da[i], os.path.join(prev, f"scene{i + 1}.png"), meta, starts[i])
        png_preview(spec["scenes"][0], 0, 1.4, da[0], os.path.join(prev, "cover.png"), meta, 0)
        if "--preview-only" in a:
            return
    if total < 60:
        sys.exit(f"ERROR: video is {total:.0f}s, must be at least 60s - write a longer script")
    for i in range(len(durs)):
        base.write_scene_audio(i, da[i], sr, durs[i], wd)
    jobs = [(sc, i, durs[i], da[i], os.path.join(wd, f"v{i}.mp4"), meta, starts[i]) for i, sc in enumerate(spec["scenes"])]
    with Pool(max(1, min(2, os.cpu_count() or 1))) as pool:
        files = pool.map(render_scene, jobs)
    with open(os.path.join(wd, "list.txt"), "w") as f:
        for p in files:
            f.write(f"file '{p}'\n")
    with open(os.path.join(wd, "wl.txt"), "w") as f:
        for i in range(len(durs)):
            f.write(f"file '{os.path.join(wd, f's{i}.wav')}'\n")
    subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(wd, "wl.txt"),
                           "-c:a", "aac", "-b:a", "192k", os.path.join(wd, "audio.m4a")])
    subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(wd, "list.txt"),
                           "-i", os.path.join(wd, "audio.m4a"), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy",
                           "-movflags", "+faststart", "-shortest", out + ".tmp.mp4"])
    os.replace(out + ".tmp.mp4", out)
    base.add_music(out, wd, total)
    print("OK", out, f"{total:.1f}s")


if __name__ == "__main__":
    main()

# SPEC (terminal style)
# {"voice":"am_liam","speed":0.9,"date":"29 DEC 2026","ticker":[{"s":"MRNA","v":"234.82","c":-6.39},...],
#  "story":..., "category":..., "scenes":[
#   {"type":"cover","hook":"... [[accent]] ...","title_cue":"In the next minute","h":"... [[explained.]]","sub":"source line","points":[...],"say":"...","cap":"optional caption text with digits"},
#   {"type":"chart","h":..., "symbol":"MRNA","name":"Moderna","points":[...],"xlabels":["Dec 2025","Dec 2026"],"since":"since Dec 31, 2025",
#    "annotations":[{"i":160,"text":"AUG 19  +177%","color":"green"}],"prefix":"$","decimals":2,"say":"..."},
#   {"type":"stat","h":...,"label":"...","value":696,"prefix":"+","suffix":"%","decimals":0,"color":"green","sub":"...","say":"..."},
#   {"type":"table","h":...,"rows":[{"s":"AUG 18","n":"close","v":"$62.96","color":"dim","tag":"..."}],"say":"..."},
#   {"type":"bars","h":...,"items":[{"label":"..","value":62.96,"display":"$62.96","color":"gray"}],"say":"..."},
#   {"type":"note","h":...,"title":"NOTE.TXT","lines":[{"text":"...","color":"amber"}],"say":"..."},
#   {"type":"outro","h":"The [[takeaway.]]","lines":[{"text":"..."}],"say":"... Follow Market Ledger for one explainer a day."}]}
# Every scene may carry "note" (small source line, max ~90 chars). Keep content between y=380 and y=1340; captions sit at y=1370-1466.
