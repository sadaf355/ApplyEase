#!/usr/bin/env python3
"""Print WCAG contrast ratios for every ApplyEase light, dark, and high-contrast token pair."""

def srgb_to_lin(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 0.2126 * srgb_to_lin(r) + 0.7152 * srgb_to_lin(g) + 0.0722 * srgb_to_lin(b)


def contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = luminance(fg), luminance(bg)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


PAIRS = [
    ("light: ink on bg", "#17201c", "#f6f7f3", 4.5),
    ("light: ink on surface", "#17201c", "#ffffff", 4.5),
    ("light: muted on surface", "#4d5953", "#ffffff", 4.5),
    ("light: action-dark on orange-soft", "#9e540c", "#fff0dd", 4.5),
    ("light: ai-dark on purple-soft", "#40359d", "#eeeaff", 4.5),
    ("light: success on success-soft", "#218064", "#e5f3ee", 3.0),
    ("light: focus-ring on surface", "#005fcc", "#ffffff", 3.0),
    ("light: status-danger on surface", "#9d4d47", "#ffffff", 4.5),
    ("dark: ink on bg", "#eef3ef", "#0f1613", 4.5),
    ("dark: ink on surface", "#eef3ef", "#17211d", 4.5),
    ("dark: muted on surface", "#b4c0b9", "#17211d", 4.5),
    ("dark: green on surface", "#38a883", "#17211d", 3.0),
    ("dark: action-dark on orange-soft", "#f4a64c", "#332211", 4.5),
    ("dark: ai-dark on purple-soft", "#b9b1ff", "#232042", 4.5),
    ("dark: success on success-soft", "#48c79e", "#152e25", 4.5),
    ("dark: focus-ring on surface", "#6cb6ff", "#17211d", 3.0),
    ("dark: status-danger on surface", "#f28b82", "#17211d", 4.5),
    ("high-contrast: ink on bg", "#000000", "#ffffff", 4.5),
    ("high-contrast: muted on bg", "#303830", "#ffffff", 4.5),
    ("high-contrast: orange on bg", "#8a4300", "#ffffff", 4.5),
    ("high-contrast: purple on bg", "#3b2fa8", "#ffffff", 4.5),
    ("high-contrast: success on bg", "#075c43", "#ffffff", 4.5),
]


def main() -> int:
    failed = 0
    for label, fg, bg, minimum in PAIRS:
        ratio = contrast_ratio(fg, bg)
        status = "PASS" if ratio >= minimum else "FAIL"
        if status == "FAIL":
            failed += 1
        print(f"{status} | {label:36s} | {fg} on {bg} | {ratio:5.2f}:1 (min {minimum:.1f}:1)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
