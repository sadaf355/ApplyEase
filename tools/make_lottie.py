#!/usr/bin/env python3
"""Writes the three small state animations (src/assets/lottie/*.json) with only the Python standard library.

    python3 tools/make_lottie.py

save    - a circle draws, then a check mark (one shot)
success - a filled badge pops in, its ring draws, then the check (one shot)
empty   - an open box that gently bobs over a soft shadow (loops)
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src" / "assets" / "lottie"
FPS = 30
GREEN = [0.129, 0.502, 0.392, 1]      # #218064
SOFT = [0.898, 0.953, 0.933, 1]       # #e5f3ee
MUTED = [0.302, 0.349, 0.325, 1]      # #4d5953
SHADOW = [0.882, 0.898, 0.875, 1]     # #e1e5df


def still(value):
    return {"a": 0, "k": value}


def tween(frames):
    """frames: [(time, value), ...] with ease-in-out between them. Values are lists, as Lottie expects."""
    keys = []
    for i, (t, v) in enumerate(frames):
        key = {"t": t, "s": v}
        if i < len(frames) - 1:
            key.update({"i": {"x": [0.4] * len(v), "y": [1] * len(v)}, "o": {"x": [0.6] * len(v), "y": [0] * len(v)}})
        keys.append(key)
    return {"a": 1, "k": keys}


def transform(position=(0, 0), scale=(100, 100), opacity=100):
    return {"ty": "tr", "p": still(list(position)), "a": still([0, 0]), "s": scale if isinstance(scale, dict) else still(list(scale)),
            "r": still(0), "o": still(opacity), "sk": still(0), "sa": still(0)}


def stroke(rgba, width):
    return {"ty": "st", "c": still(rgba), "o": still(100), "w": still(width), "lc": 2, "lj": 2, "ml": 4}


def fill(rgba):
    return {"ty": "fl", "c": still(rgba), "o": still(100), "r": 1}


def trim(start_frame, end_frame):
    return {"ty": "tm", "s": still(0), "e": tween([(start_frame, [0]), (end_frame, [100])]), "o": still(0), "m": 1}


def ellipse(size):
    return {"ty": "el", "p": still([0, 0]), "s": still([size, size]), "d": 1}


def check_path():
    return {"ty": "sh", "ks": still({"i": [[0, 0]] * 3, "o": [[0, 0]] * 3, "v": [[-14, 1], [-4, 11], [15, -10]], "c": False})}


def group(items, name):
    return {"ty": "gr", "it": items + [transform()], "nm": name}


def layer(index, name, shapes, total, position=(48, 48), scale=None, position_anim=None):
    ks = {
        "o": still(100), "r": still(0),
        "p": position_anim if position_anim else still([position[0], position[1], 0]),
        "a": still([0, 0, 0]),
        "s": scale if scale else still([100, 100, 100]),
    }
    return {"ddd": 0, "ind": index, "ty": 4, "nm": name, "sr": 1, "ks": ks, "ao": 0, "shapes": shapes, "ip": 0, "op": total, "st": 0, "bm": 0}


def animation(name, total, layers):
    return {"v": "5.7.4", "fr": FPS, "ip": 0, "op": total, "w": 96, "h": 96, "nm": name, "ddd": 0, "assets": [], "layers": layers}


def save():
    total = 48
    ring = layer(1, "ring", [group([ellipse(60), trim(0, 20), stroke(GREEN, 5)], "ring")], total)
    tick = layer(2, "check", [group([check_path(), trim(16, 32), stroke(GREEN, 6)], "check")], total)
    return animation("save", total, [tick, ring])


def success():
    total = 64
    pop = {"a": 1, "k": [
        {"t": 0, "s": [0, 0, 100], "i": {"x": [0.3, 0.3, 0.3], "y": [1.4, 1.4, 1]}, "o": {"x": [0.6, 0.6, 0.6], "y": [0, 0, 0]}},
        {"t": 14, "s": [100, 100, 100]},
    ]}
    badge = layer(1, "badge", [group([ellipse(66), fill(SOFT)], "badge")], total, scale=pop)
    ring = layer(2, "ring", [group([ellipse(66), trim(8, 26), stroke(GREEN, 4)], "ring")], total)
    tick = layer(3, "check", [group([check_path(), trim(24, 40), stroke(GREEN, 7)], "check")], total)
    return animation("success", total, [tick, ring, badge])


def empty():
    total = 72
    bob = tween([(0, [48, 46, 0]), (36, [48, 40, 0]), (72, [48, 46, 0])])
    box = {"ty": "rc", "p": still([0, 0]), "s": still([44, 32]), "r": still(7), "d": 1}
    lid = {"ty": "sh", "ks": still({"i": [[0, 0]] * 2, "o": [[0, 0]] * 2, "v": [[-22, -6], [22, -6]], "c": False})}
    body = layer(1, "box", [group([box, stroke(MUTED, 4)], "box"), group([lid, stroke(MUTED, 4)], "lid")], total, position_anim=bob)
    squash = tween([(0, [100, 100, 100]), (36, [72, 100, 100]), (72, [100, 100, 100])])
    shadow = layer(2, "shadow", [group([{"ty": "el", "p": still([0, 0]), "s": still([40, 8]), "d": 1}, fill(SHADOW)], "shadow")], total, position=(48, 76), scale=squash)
    return animation("empty", total, [body, shadow])


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for filename, build in (("save.json", save), ("success.json", success), ("empty.json", empty)):
        data = build()
        (OUT / filename).write_text(json.dumps(data, separators=(",", ":")))
        print(f"{filename}: {len(json.dumps(data)):,} bytes")
