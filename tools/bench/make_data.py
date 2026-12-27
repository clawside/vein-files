#!/usr/bin/env python3
"""Create deterministic benchmark data for Vein Files vs Thunar.

Layout under --root (default: $VEIN_BENCH_DATA_ROOT or ~/bench-data):
  txt-100, txt-1000, txt-10000, txt-50000    plain tiny .txt files
  images                                     800 valid PNG/JPEG images (10 PNG +
                                             10 JPEG bases, copied 40x each)
  smoke                                      tiny 5-file folder used for UI calibration

Generation is deterministic; existing folders are skipped unless --force.
"""
import argparse
import os
import shutil
import sys

TXT_COUNTS = [100, 1000, 10000, 50000]
IMAGE_COUNT = 800


def make_txt(root, n, force=False):
    d = os.path.join(root, f"txt-{n}")
    if os.path.isdir(d) and not force:
        existing = len(os.listdir(d))
        if existing == n:
            print(f"skip {d} ({existing} files)")
            return
    if os.path.isdir(d) and force:
        shutil.rmtree(d)
    os.makedirs(d, exist_ok=True)
    for i in range(n):
        with open(os.path.join(d, f"file_{i:05d}.txt"), "w") as f:
            f.write(f"plain text file {i}\n")
    print(f"created {d} ({n} files)")


def make_images(root, count=IMAGE_COUNT, force=False):
    d = os.path.join(root, "images")
    if os.path.isdir(d) and not force:
        existing = [x for x in os.listdir(d) if x.lower().endswith((".png", ".jpg", ".jpeg"))]
        if len(existing) == count:
            print(f"skip {d} ({len(existing)} images)")
            return
    if os.path.isdir(d) and force:
        shutil.rmtree(d)
    os.makedirs(d, exist_ok=True)
    from PIL import Image, ImageDraw

    bases = []
    w, h = 640, 480
    for i in range(10):
        # Gradient + geometric shapes + text -> non-trivial real images.
        img = Image.new("RGB", (w, h))
        px = img.load()
        r0, g0, b0 = (i * 37) % 256, (i * 73 + 40) % 256, (i * 113 + 80) % 256
        r1, g1, b1 = (255 - i * 19) % 256, (120 + i * 11) % 256, (200 - i * 13) % 256
        for y in range(h):
            for x in range(w):
                t = (x + 2 * y) / (w + 2 * h)
                px[x, y] = (
                    int(r0 + (r1 - r0) * t),
                    int(g0 + (g1 - g0) * t),
                    int(b0 + (b1 - b0) * t),
                )
        dr = ImageDraw.Draw(img)
        dr.ellipse((40 + i * 25, 50 + i * 12, 260 + i * 25, 270 + i * 12), outline=(255, 255, 255), width=5)
        dr.rectangle((300 + i * 15, 180 + i * 8, 580 - i * 5, 420 - i * 6), outline=(20, 20, 20), width=6)
        dr.line((0, 420 - i * 20, w, 60 + i * 20), fill=(250, 220, 40), width=4)
        dr.text((20, 20), f"Vein bench image base {i}", fill=(255, 255, 255))
        bases.append(img)

    for idx in range(count):
        base = bases[idx % len(bases)]
        if idx % 2 == 0:
            name = f"img_{idx:04d}.png"
            base.save(os.path.join(d, name), format="PNG", optimize=False, compress_level=6)
        else:
            name = f"img_{idx:04d}.jpg"
            base.save(os.path.join(d, name), format="JPEG", quality=82)
    print(f"created {d} ({count} images)")


def make_smoke(root):
    d = os.path.join(root, "smoke")
    os.makedirs(d, exist_ok=True)
    for i in range(1, 6):
        with open(os.path.join(d, f"f{i}.txt"), "w") as f:
            f.write(f"hello {i}\n")
    print(f"created {d} (5 files)")


def main():
    ap = argparse.ArgumentParser()
    default_root = os.environ.get("VEIN_BENCH_DATA_ROOT") or os.path.expanduser("~/bench-data")
    ap.add_argument("--root", default=default_root,
                    help="data root (default: $VEIN_BENCH_DATA_ROOT or ~/bench-data)")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    os.makedirs(args.root, exist_ok=True)
    make_smoke(args.root)
    for n in TXT_COUNTS:
        make_txt(args.root, n, args.force)
    make_images(args.root, IMAGE_COUNT, args.force)
    print("done")


if __name__ == "__main__":
    main()
