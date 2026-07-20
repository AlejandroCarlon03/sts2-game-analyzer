"""Generate assets/icon.ico -- a gold spire on the app's dark ground.

Drawn rather than shipped as a binary so the repo stays text-only and the icon
can be regenerated at any size. Run: python tools/make_icon.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

BG = (13, 13, 18, 255)
GOLD = (200, 160, 96, 255)
GOLD_DIM = (160, 120, 64, 255)
PURPLE = (58, 42, 80, 255)

SIZES = [16, 24, 32, 48, 64, 128, 256]


def draw(size: int) -> Image.Image:
    # Draw oversized, then downsample -- cheap antialiasing.
    scale = 8
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    pad = s * 0.04
    d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=s * 0.18, fill=BG,
                        outline=PURPLE, width=max(1, int(s * 0.02)))

    # Stepped spire, wide base to narrow peak.
    cx = s / 2
    base_y = s * 0.80
    peak_y = s * 0.17
    steps = 5
    for i in range(steps):
        t0 = i / steps
        t1 = (i + 1) / steps
        y0 = base_y + (peak_y - base_y) * t0
        y1 = base_y + (peak_y - base_y) * t1
        half0 = s * 0.30 * (1 - t0) + s * 0.05
        half1 = s * 0.30 * (1 - t1) + s * 0.05
        d.polygon(
            [(cx - half0, y0), (cx + half0, y0), (cx + half1, y1), (cx - half1, y1)],
            fill=GOLD if i % 2 == 0 else GOLD_DIM,
        )

    # Peak.
    d.polygon([(cx, s * 0.09), (cx + s * 0.075, peak_y), (cx - s * 0.075, peak_y)], fill=GOLD)
    # Ground line.
    d.rectangle([s * 0.16, base_y, s * 0.84, base_y + s * 0.028], fill=GOLD_DIM)

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    out = Path(__file__).resolve().parents[1] / "assets"
    out.mkdir(parents=True, exist_ok=True)

    frames = [draw(n) for n in SIZES]
    target = out / "icon.ico"
    frames[-1].save(target, format="ICO", sizes=[(n, n) for n in SIZES])
    frames[-1].save(out / "icon.png", format="PNG")
    print(f"wrote {target} ({target.stat().st_size:,} bytes) at sizes {SIZES}")


if __name__ == "__main__":
    main()
