"""Turn product photos of a cylindrical can into a flat 360-degree label and a lid texture.

Each photo shows the can upright on a plain light background, seen from the side, as in
online shop photos. The visible half of the cylinder is unwrapped with an inverse
cylindrical projection (orthographic camera assumed). Several photos taken around the
can are aligned on their overlaps and blended; angles that no photo covers are filled
with the label's main colour, row by row.

usage: python unwrap_label.py OUT_DIR NAME PHOTO [PHOTO ...] [--lid-bgr B,G,R]
(--lid-bgr: paint the lid with this colour instead of the label's main colour)
writes OUT_DIR/NAME_label.png, OUT_DIR/NAME_lid.png and OUT_DIR/NAME_label.json
(the first photo becomes the middle of the label: put the main face first)
"""
from __future__ import annotations

import argparse
import json
import pathlib

import cv2
import numpy as np

THETA_MAX = np.radians(80)  # unwrap this far from the photo's centre line


def measure(img: np.ndarray) -> dict:
    """Silhouette of the can: centre x, radius, rows of the printed label and of the whole can."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    solid = ((img.min(axis=2) < 200) | (hsv[..., 1] > 50)).astype(np.uint8)
    solid = cv2.morphologyEx(solid, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))  # drops watermark text
    n, lab, stats, _ = cv2.connectedComponentsWithStats(solid)
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x, y, w, h = (int(v) for v in stats[k, :4])
    can = lab == k
    sat = np.median(hsv[y:y + h, x + w // 4:x + 3 * w // 4, 1], axis=1)
    rows = np.where(sat > 80)[0]
    top, bottom = y + int(rows.min()), y + int(rows.max())
    lefts, rights = [], []
    for yy in range(top, bottom + 1, 2):
        xs = np.where(can[yy])[0]
        if xs.size:
            lefts.append(xs.min())
            rights.append(xs.max())
    left, right = float(np.median(lefts)), float(np.median(rights))
    # whole can including the pale lid and metal bottom: anything not near-white in the can's columns
    band = img[:, int(left):int(right) + 1].min(axis=2) < 235
    full_rows = np.where(band.mean(axis=1) > 0.5)[0]
    return {"cx": (left + right) / 2, "r": (right - left) / 2, "top": top, "bottom": bottom,
            "can_top": int(full_rows.min()), "can_bottom": int(full_rows.max())}


def unwrap(img: np.ndarray, m: dict, r_out: float, h_out: int) -> tuple[np.ndarray, np.ndarray]:
    """Columns at equal arc length around the visible half; returns (pixels, cos^2 weight per column)."""
    w = int(round(2 * THETA_MAX * r_out))
    theta = (np.arange(w) - (w - 1) / 2) / r_out
    scale = m["r"] / r_out
    ys = m["top"] + np.arange(h_out) * scale
    map_x = np.tile((m["cx"] + m["r"] * np.sin(theta)).astype(np.float32), (h_out, 1))
    map_y = np.tile(ys.astype(np.float32)[:, None], (1, w))
    seg = cv2.remap(img, map_x, map_y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return seg.astype(np.float32), (np.cos(theta) ** 2).astype(np.float32)


def place(seg: np.ndarray, wcol: np.ndarray, centre: int, circ: int) -> tuple[np.ndarray, np.ndarray]:
    """Put a segment on the full circumference with its centre at column `centre` (wrapping)."""
    h, w = seg.shape[:2]
    full = np.zeros((h, circ, 3), np.float32)
    weight = np.zeros(circ, np.float32)
    cols = (centre + np.arange(w) - w // 2) % circ
    full[:, cols] = seg
    weight[cols] = wcol
    return full, weight


MIN_APART_DEG = 40  # shop photos show different faces; closer offsets are repeated artwork (two logos)
MIN_INLIERS = 6


def pair_offset(seg_a: np.ndarray, w_a: np.ndarray, seg_b: np.ndarray, w_b: np.ndarray,
                r_out: float) -> tuple[float | None, int]:
    """Offset (px along the circumference) of b's centre from a's centre, from SIFT matches.

    Unwrapped views differ only by a horizontal shift, so every true match votes for the
    same shift; the densest vote at least MIN_APART_DEG away from zero wins.
    """
    sift = cv2.SIFT_create(nfeatures=5000)

    def features(seg: np.ndarray, wcol: np.ndarray):
        g = cv2.cvtColor(seg.astype(np.uint8), cv2.COLOR_BGR2GRAY)
        mask = np.zeros(g.shape, np.uint8)
        mask[:, wcol > 0.1] = 255
        return sift.detectAndCompute(g, mask)

    ka, da = features(seg_a, w_a)
    kb, db = features(seg_b, w_b)
    if da is None or db is None or len(ka) < 2 or len(kb) < 2:
        return None, 0
    min_apart = np.radians(MIN_APART_DEG) * r_out
    votes = []
    for pair in cv2.BFMatcher(cv2.NORM_L2).knnMatch(da, db, k=2):
        if len(pair) < 2 or pair[0].distance > 0.75 * pair[1].distance:
            continue
        pa, pb = ka[pair[0].queryIdx].pt, kb[pair[0].trainIdx].pt
        if abs(pa[1] - pb[1]) > 12:
            continue
        delta = (pa[0] - seg_a.shape[1] / 2) - (pb[0] - seg_b.shape[1] / 2)
        if abs(delta) >= min_apart:
            votes.append(delta)
    if not votes:
        return None, 0
    votes = np.array(votes)
    centre = max(votes, key=lambda d: int(np.sum(np.abs(votes - d) < 6)))
    inliers = votes[np.abs(votes - centre) < 6]
    return float(np.median(inliers)), int(inliers.size)


def arrange(segs: list[tuple[np.ndarray, np.ndarray]], r_out: float, circ: int) -> tuple[list[float], list[dict]]:
    """Angle (px) of every view's centre, view 0 at 0, chaining through the best-supported pairs."""
    n = len(segs)
    edges = []
    for i in range(n):
        for j in range(i + 1, n):
            delta, inl = pair_offset(segs[i][0], segs[i][1], segs[j][0], segs[j][1], r_out)
            edges.append({"a": i, "b": j, "delta_deg": None if delta is None else round(360 * delta / circ, 1),
                          "inliers": inl, "_delta": delta})
    pos: dict[int, float] = {0: 0.0}
    while len(pos) < n:
        cands = [e for e in edges if e["_delta"] is not None and e["inliers"] >= MIN_INLIERS
                 and ((e["a"] in pos) != (e["b"] in pos))]
        if not cands:
            break
        e = max(cands, key=lambda e: e["inliers"])
        if e["a"] in pos:
            pos[e["b"]] = pos[e["a"]] + e["_delta"]
        else:
            pos[e["a"]] = pos[e["b"]] - e["_delta"]
    how = {k: "matched" if k else "first" for k in pos}

    def apart(a: float, b: float) -> float:
        d = abs(a - b) % circ
        return min(d, circ - d)

    for k in range(n):  # views without a solid match: a weak match that lands in free space, else the largest gap
        if k in pos:
            continue
        weak = sorted((e for e in edges if e["_delta"] is not None and e["inliers"] >= 2
                       and k in (e["a"], e["b"]) and (e["b"] if e["a"] == k else e["a"]) in pos),
                      key=lambda e: -e["inliers"])
        for e in weak:
            cand = pos[e["a"]] + e["_delta"] if e["b"] == k else pos[e["b"]] - e["_delta"]
            if all(apart(cand, p) > np.radians(60) * r_out for p in pos.values()):
                pos[k], how[k] = cand, f"weak match ({e['inliers']} features)"
                break
        else:
            ring = sorted(p % circ for p in pos.values())
            gaps = [((ring[(i + 1) % len(ring)] - ring[i]) % circ or circ, ring[i]) for i in range(len(ring))]
            size, start = max(gaps)
            pos[k], how[k] = start + size / 2, "middle of the largest gap"
    edge_list = [{k: v for k, v in e.items() if k != "_delta"} for e in edges]
    return [pos[k] for k in range(n)], edge_list + [{"placed": {k: how[k] for k in range(n)}}]


def lid_texture(label: np.ndarray, main_colour: np.ndarray, size: int = 512, seed: int = 0) -> np.ndarray:
    """Lid seen from above, as on the cans in the store: the flavour colour all over, a little duller than
    on the label, with lighter chip shapes, and in the middle the white oval logo cut from the label front."""
    rng = np.random.default_rng(seed)
    colour = np.asarray(main_colour, np.float32)
    colour = (colour * 0.85 + colour.mean() * 0.15) * 0.92
    canvas = np.empty((size, size, 3), np.float32)
    canvas[:] = colour
    for _ in range(70):  # potato-chip shapes printed round the logo
        cx, cy = (int(v) for v in rng.uniform(0, size, 2))
        ax = rng.uniform(0.03, 0.07) * size
        shade = colour + (255 - colour) * rng.uniform(0.25, 0.5)
        cv2.ellipse(canvas, (cx, cy), (int(ax), int(ax * rng.uniform(0.4, 0.8))), float(rng.uniform(0, 180)), 0, 360,
                    shade.tolist(), -1, cv2.LINE_AA)
    lid = canvas.astype(np.uint8)
    c = size // 2
    h, w = label.shape[:2]
    front = label[: h // 2, w // 2 - w // 6: w // 2 + w // 6]
    hsv = cv2.cvtColor(front, cv2.COLOR_BGR2HSV)
    white = ((hsv[..., 2] > 215) & (hsv[..., 1] < 45)).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(white)
    if n > 1:
        k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        x, y, bw, bh = (int(v) for v in stats[k, :4])
        logo = front[y:y + bh, x:x + bw]
        # keep only the white oval and what is printed inside it (its convex hull)
        hull = cv2.convexHull(cv2.findNonZero((lab[y:y + bh, x:x + bw] == k).astype(np.uint8)))
        oval = np.zeros((bh, bw), np.uint8)
        cv2.fillConvexPoly(oval, hull, 255)
        scale = size * 0.62 / max(bw, bh)
        dsize = (max(1, int(bw * scale)), max(1, int(bh * scale)))
        logo = cv2.resize(logo, dsize, interpolation=cv2.INTER_AREA)
        oval = cv2.resize(oval, dsize, interpolation=cv2.INTER_NEAREST) > 127
        lh, lw = logo.shape[:2]
        top, left = c - lh // 2, c - lw // 2
        outline = np.zeros((size, size), np.uint8)  # the dark blue edge round the oval
        outline[top:top + lh, left:left + lw][oval] = 255
        outline = cv2.dilate(outline, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(size * 0.035),) * 2))
        lid[outline > 0] = (70, 25, 20)
        spot = lid[top:top + lh, left:left + lw]
        spot[oval] = logo[oval]
    return lid


def parse_bgr(text: str) -> tuple[int, int, int]:
    parts = [int(v) for v in text.split(",")]
    if len(parts) != 3 or not all(0 <= v <= 255 for v in parts):
        raise ValueError(f"expected B,G,R with three values 0-255, got {text!r}")
    return parts[0], parts[1], parts[2]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="unwrap_label")
    ap.add_argument("out_dir")
    ap.add_argument("name")
    ap.add_argument("photos", nargs="+")
    ap.add_argument("--lid-bgr", type=parse_bgr, default=None, help="lid colour B,G,R (default: the label's main colour)")
    args = ap.parse_args(argv)
    out_dir, name, photos = pathlib.Path(args.out_dir), args.name, args.photos
    out_dir.mkdir(parents=True, exist_ok=True)
    imgs = [cv2.imread(p) for p in photos]
    ms = [measure(im) for im in imgs]
    r_out = float(np.median([m["r"] for m in ms]))
    h_out = int(min((m["bottom"] - m["top"] + 1) * r_out / m["r"] for m in ms))
    circ = int(round(2 * np.pi * r_out))

    segs = [unwrap(im, m, r_out, h_out) for im, m in zip(imgs, ms)]
    offsets, pairs = arrange(segs, r_out, circ)
    acc = np.zeros((h_out, circ, 3), np.float32)
    acc_w = np.zeros(circ, np.float32)
    report = []
    for i, ((seg, wcol), m, off) in enumerate(zip(segs, ms, offsets)):
        centre = int(round(circ // 2 + off)) % circ
        full, weight = place(seg, wcol, centre, circ)
        acc += full * weight[None, :, None]
        acc_w += weight
        report.append({"photo": pathlib.Path(photos[i]).name, "centre_deg": round(360 * off / circ, 1),
                       **{k: round(v, 1) for k, v in m.items()}})

    covered = acc_w > 0.05  # closer than about 77 degrees to some photo's centre line
    filled_note = None
    if covered.mean() < 300 / 360:
        # Only one face photographed: these cans carry two similar faces (English and Vietnamese),
        # so stand in a copy of the first photo on the opposite side until real photos exist.
        seg, wcol = segs[0]
        full, weight = place(seg, wcol, int(round(circ // 2 + offsets[0] + circ / 2)) % circ, circ)
        free = weight * (acc_w < 0.05)
        acc += full * free[None, :, None]
        acc_w += free
        covered = acc_w > 0.05
        filled_note = "opposite side is a copy of the first photo (placeholder)"
    label = np.zeros_like(acc)
    label[:, covered] = acc[:, covered] / acc_w[None, covered, None]
    # main colour: the commonest hue among saturated pixels (the logo's blue is a minority)
    hsv = cv2.cvtColor(label.astype(np.uint8), cv2.COLOR_BGR2HSV)
    sat_mask = (hsv[..., 1] > 80) & covered[None, :]
    hist = np.bincount(hsv[..., 0][sat_mask].ravel(), minlength=180)
    peak = int(np.argmax(np.convolve(np.r_[hist[-5:], hist, hist[:5]], np.ones(11), "valid")))
    hue_dist = np.minimum(np.abs(hsv[..., 0].astype(int) - peak), 180 - np.abs(hsv[..., 0].astype(int) - peak))
    main_mask = sat_mask & (hue_dist <= 8)
    main_colour = np.median(label[main_mask], axis=0)
    row_colour = np.array([np.median(label[y, main_mask[y]], axis=0) if main_mask[y].sum() > 10 else main_colour
                           for y in range(h_out)], np.float32)
    if not covered.all():
        # uncovered columns: continue the nearest covered column, fading to the row's main colour over 24 px
        cols = np.arange(circ)
        cov_cols = np.where(covered)[0]
        d = np.abs(cols[:, None] - cov_cols[None, :])
        d = np.minimum(d, circ - d)
        nearest = cov_cols[np.argmin(d, axis=1)]
        a = np.clip(d.min(axis=1) / 24.0, 0, 1)[None, :, None]
        fill = label[:, nearest] * (1 - a) + row_colour[:, None, :] * a
        label = np.where(covered[None, :, None], label, fill)
    label = np.clip(label, 0, 255).astype(np.uint8)

    cv2.imwrite(str(out_dir / f"{name}_label.png"), label)
    lid_colour = np.array(args.lid_bgr, np.uint8) if args.lid_bgr else main_colour.astype(np.uint8)
    cv2.imwrite(str(out_dir / f"{name}_lid.png"), lid_texture(label, lid_colour))
    m0 = ms[0]
    info = {
        "name": name,
        "label_px": [int(circ), int(h_out)],
        "coverage_deg": round(360 * float(covered.mean()), 1),
        "label_height_over_diameter": round((m0["bottom"] - m0["top"] + 1) / (2 * m0["r"]), 3),
        "can_height_over_diameter": round((m0["can_bottom"] - m0["can_top"] + 1) / (2 * m0["r"]), 3),
        "label_top_frac": round((m0["top"] - m0["can_top"]) / (m0["can_bottom"] - m0["can_top"] + 1), 3),
        "label_bottom_frac": round((m0["can_bottom"] - m0["bottom"]) / (m0["can_bottom"] - m0["can_top"] + 1), 3),
        "main_colour_bgr": [int(v) for v in main_colour],
        "lid_bgr": list(args.lid_bgr) if args.lid_bgr else None,
        "filled": filled_note,
        "photos": report,
        "pairs": pairs,
    }
    (out_dir / f"{name}_label.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in info.items() if k not in ("photos", "pairs")}, ensure_ascii=False))
    for r in report:
        print(f"  {r['photo']}: centre {r['centre_deg']} deg, r {r['r']} px")
    for p in pairs:
        if "placed" in p:
            print("  placed:", p["placed"])
        else:
            print(f"  pair {p['a']}-{p['b']}: offset {p['delta_deg']} deg, {p['inliers']} matching features")


if __name__ == "__main__":
    main()
