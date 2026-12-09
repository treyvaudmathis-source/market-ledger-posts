# Adaptive style for the daily explainer

Goal: no two videos look, sound or read alike. Everything adapts to the subject.

## Workflow
1. Choose the story and its category as usual.
2. Run `python3 tools/pick_style.py "<category and topic words>" YYYY-MM-DD --repo .`
   It returns voice, speed, theme, background effect (`fx`), trend indicator (`arrow`), music mood, a shuffled
   list of scene transitions, zoom styles and a `script_pattern`. It reads recent `spec*.json` files and avoids
   what the latest videos used (voice: last 6, effect / indicator / music: last 2, script pattern: last 3).
3. Merge the JSON into spec.json (keep `story` and `category` at the top level) and write the script in the
   chosen `script_pattern` (hints below). Add a `ticker` list and a per-scene `trend` ("up" or "down").
4. Render with `tools/make_explainer_video.py` as usual.

## Spec keys
- `theme: "terminal"` black trading look. `vivid: true` zoom, transitions, progress bar. `music: true` music bed.
- `style.fx`: candles | curve | bars | book | pie | glyphs | burst (background motion matched to the subject:
  curve = bonds and rates, bars = commodities and volume, book = market mechanics and volatility,
  pie = funds and indices, glyphs = currencies, burst = IPOs and events, candles = stocks).
- `style.arrow`: arrow | chevrons | gauge | badge | none. Per scene `trend` sets direction and colour
  (green up, red down; use the direction of the metric, not whether it is good news).
- `style.music`: bright | calm | tense | upbeat | sleek | drive (tempo, key, chords, pattern, drums all differ).
- `style.transitions`: one per scene (wipe | slide | flash | blinds | iris). `style.zooms`: in | out | drift.
- Voice: `voice` / `speed` at top level, optional per-scene override (`voice`, `speed` inside a scene).
- `ticker`: [{"t": "10Y AUCTION  4.977%", "d": -1}, ...] d = direction triangle (1 up, -1 down), computed values only.
- `script_pattern`: store the pattern used so the next run avoids it.

## Script patterns
question: every heading is a question, hook is a question. analogy: one everyday analogy carries the video.
myth: common belief, then the facts. three_numbers: three numbers, one per scene. timeline: step by step in order.
before_after: contrast two states, then explain the change. character: follow one imaginary person through it.
Facts, sources and the accuracy rules do not change with the style.

## Piano drama, expressive voice, no arrows (owner request, Dec 9 2026)
- `style.music: "piano_drama"`: original dark piano piece in C minor over a heavy trap-style beat. Not any existing theme.
- `prosody`: {"speeds": [...], "pitch": [...], "gain": [...], "gap": 0.2} varies speed, pitch and loudness sentence by
  sentence (questions rise), so the voice is livelier. Use a warm voice such as af_heart. Keep `speed` at 0.95 max.
- `style.arrow: "none"` removes every arrow and triangle (round dots are used instead). Owner prefers no arrows.
