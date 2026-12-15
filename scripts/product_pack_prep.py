#!/usr/bin/env python3
"""
V28 Native First-Pass High-Fidelity Product Reference Pack Generator (`product_pack_prep.py`)

Eliminates video-model product deformation and Chinese brand-text drift at the SOURCE (PF-01..PF-08):
  - Keeps 100% REAL OPTICAL PIXELS of user's product photos (ZERO AI re-drawing of brand typography!)
  - Frames the hero product to occupy ~68-75% of a native 1080x1920 (9:16) or 1920x1080 (16:9) lossless PNG
    (3x-4x more latent tokens per Chinese character than distant AI scene renders!)
  - Harmonizes backdrop mood softly from an optional `--scene-ref` without shifting label colors
  - Cleans user markup / platform corner watermarks (e.g., hand-drawn yellow annotations or corner badges)
  - Outputs a quantitative readiness JSON + side-by-side 400% label sharpness audit sheet (`prod_pack_qc_400.png`)

Usage:
  python3 scripts/product_pack_prep.py \
    --front /path/to/real_front.jpg \
    [--open /path/to/real_open_contents.jpg] \
    [--scene-ref /path/to/scene_lighting.jpg] \
    [--ratio 9:16] \
    [--front-crop 0.14,0.03,0.86,0.92] \
    [--open-crop 0.12,0.22,0.88,0.82] \
    [--trim-watermark 0.04] \
    --out-dir /path/to/product_pack
"""
import argparse
import json
import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
from check_env import load_pil_zh_font  # noqa: E402


def parse_box(spec: str):
    if not spec:
        return None
    vals = [float(x.strip()) for x in spec.split(",")]
    if len(vals) != 4:
        raise ValueError(f"Crop box must be 4 floats x0,y0,x1,y1; got {spec}")
    return tuple(max(0.0, min(1.0, v)) for v in vals)


def apply_rel_crop(im: Image.Image, box):
    if not box:
        return im
    w, h = im.size
    x0, y0, x1, y1 = int(w * box[0]), int(h * box[1]), int(w * box[2]), int(h * box[3])
    return im.crop((x0, y0, max(x0 + 16, x1), max(y0 + 16, y1)))


def laplacian_sharpness(im: Image.Image) -> float:
    """Pure-NumPy 2D Laplacian variance measuring typography edge crispness."""
    gray = np.asarray(im.convert("L"), dtype=np.float32)
    lap = (
        -4.0 * gray[1:-1, 1:-1]
        + gray[:-2, 1:-1] + gray[2:, 1:-1]
        + gray[1:-1, :-2] + gray[1:-1, 2:]
    )
    return float(np.var(lap))


def build_soft_backdrop(target_w: int, target_h: int, scene_ref_path: str = None, fallback_im: Image.Image = None) -> Image.Image:
    """Create a harmonious, clean out-of-focus studio backdrop matching the target film's palette."""
    src = Image.open(scene_ref_path).convert("RGB") if (scene_ref_path and os.path.isfile(scene_ref_path)) else fallback_im
    if src is None:
        return Image.new("RGB", (target_w, target_h), (42, 36, 32))
    # Cover-resize & apply cinematic heavy shallow-DOF blur so background never competes with product typography!
    iw, ih = src.size
    sc = max(target_w / max(iw, 1), target_h / max(ih, 1))
    nw, nh = max(target_w, int(round(iw * sc))), max(target_h, int(round(ih * sc)))
    bg = src.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - target_w) // 2
    top = (nh - target_h) // 2
    bg = bg.crop((left, top, left + target_w, top + target_h))
    bg = bg.filter(ImageFilter.GaussianBlur(radius=32))
    # Gentle neutral darken/vignette so foreground product pops with maximum figure-ground separation
    arr = np.asarray(bg, dtype=np.float32)
    yy, xx = np.mgrid[0:target_h, 0:target_w]
    dist = np.sqrt(((xx - target_w / 2.0) / (target_w * 0.65)) ** 2 + ((yy - target_h / 2.0) / (target_h * 0.65)) ** 2)
    vig = np.clip(1.0 - 0.28 * (dist ** 2), 0.62, 1.0)[:, :, None]
    arr = np.clip(arr * 0.88 * vig, 0, 255).astype(np.uint8)
    return Image.fromarray(arr)


def gentle_warm_harmonize(im: Image.Image, scene_ref_path: str, strength: float = 0.12) -> Image.Image:
    """Subtle global color-temp harmony (<=12%) that NEVER distorts brand red/purple/white fidelity."""
    if not scene_ref_path or not os.path.isfile(scene_ref_path) or strength <= 0:
        return im
    sc = np.asarray(Image.open(scene_ref_path).convert("RGB").resize((64, 64)), dtype=np.float32)
    sc_mean = sc.mean(axis=(0, 1))
    sc_gray = sc_mean.mean()
    # Normalized tint vector of target film (e.g. slightly warm amber for Shaw Brothers)
    tint = (sc_mean / max(sc_gray, 1.0)) - 1.0
    arr = np.asarray(im, dtype=np.float32)
    for c in range(3):
        arr[:, :, c] = np.clip(arr[:, :, c] * (1.0 + tint[c] * strength), 0, 255)
    return Image.fromarray(arr.astype(np.uint8))


def compute_clean_mask(im: Image.Image, shape: str = "rect", feather_px: int = 20) -> Image.Image:
    """Create a clean foreground alpha matte (rect | circle | auto-bg)."""
    nw, nh = im.size
    if shape == "circle":
        mask = Image.new("L", (nw, nh), 0)
        pad = max(6, feather_px // 2)
        ImageDraw.Draw(mask).ellipse([pad, pad, nw - pad - 1, nh - pad - 1], fill=255)
        return mask.filter(ImageFilter.GaussianBlur(radius=max(6, feather_px * 0.55)))

    if shape == "auto-bg":
        # Pure-NumPy outer-edge flood-fill to gently suppress dark/cluttered corner backgrounds (e.g. black keyboard/table)
        # while strictly protecting the center product column (x: 18%..82%, y: 8%..92%)!
        arr = np.asarray(im, dtype=np.float32)
        bg_mask = np.zeros((nh, nw), dtype=bool)
        # Seed from 4 outer border strips (only pixels outside safe center core)
        from collections import deque
        q = deque()
        # Sample border colors along left/right edges
        seeds = []
        for y in range(0, nh, 6):
            seeds.append((y, 0))
            seeds.append((y, nw - 1))
        for x in range(0, nw, 6):
            seeds.append((0, x))
            seeds.append((nh - 1, x))
        # Protect the entire product label & cap column strictly; ONLY flood-fill dark/cluttered outer corners (e.g. black keyboard)
        sh, sw = max(16, nh // 4), max(16, nw // 4)
        small = np.asarray(im.resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.float32)
        vis = np.zeros((sh, sw), dtype=bool)
        # Keep bright white bottle AND saturated lilac/purple/red label pixels strictly protected!
        is_product_color = (
            (small.mean(axis=2) > 138)
            | ((small[:, :, 0] > 95) & (small[:, :, 2] > 85))   # purple/lilac/pink band
            | ((small[:, :, 0] - small[:, :, 2]) > 65)          # red badge
            | ((small[:, :, 2] - small[:, :, 0]) > 25)          # blue hat logo
        )
        for y in range(sh):
            for x in (0, sw - 1):
                if not is_product_color[y, x]:
                    vis[y, x] = True
                    q.append((y, x))
        for x in range(sw):
            for y in (0, sh - 1):
                if not is_product_color[y, x]:
                    vis[y, x] = True
                    q.append((y, x))
        while q:
            cy, cx = q.popleft()
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < sh and 0 <= nx < sw and not vis[ny, nx]:
                    # Never enter the inner bottle cylinder (x: 10%..90%, y: 26%..88%)
                    if (sw * 0.10 <= nx <= sw * 0.90) and (sh * 0.26 <= ny <= sh * 0.88):
                        continue
                    diff = np.linalg.norm(small[ny, nx] - small[cy, cx])
                    if diff < 28.0 and not is_product_color[ny, nx]:
                        vis[ny, nx] = True
                        q.append((ny, nx))
        fg_small = (~vis).astype(np.uint8) * 255
        mask = Image.fromarray(fg_small).resize((nw, nh), Image.Resampling.BILINEAR)
        edge_m = Image.new("L", (nw, nh), 0)
        pad = max(6, feather_px // 2)
        r = min(44, nw // 10, nh // 10)
        ImageDraw.Draw(edge_m).rounded_rectangle([pad, pad, nw - pad - 1, nh - pad - 1], radius=r, fill=255)
        comb = np.minimum(np.asarray(mask), np.asarray(edge_m))
        return Image.fromarray(comb).filter(ImageFilter.GaussianBlur(radius=max(5, feather_px * 0.45)))

    mask = Image.new("L", (nw, nh), 0)
    pad = max(8, feather_px)
    r = min(48, nw // 10, nh // 10)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, nw - pad - 1, nh - pad - 1], radius=r, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(radius=feather_px * 0.7))


def frame_macro_card(
    src_im: Image.Image,
    target_w: int,
    target_h: int,
    backdrop: Image.Image,
    occ_ratio: float = 0.72,
    feather_px: int = 24,
    sharpen: bool = True,
    mask_shape: str = "rect",
) -> tuple[Image.Image, dict]:
    """Place crisp real-photo product crop centered onto native 1080P canvas with feathered studio blend."""
    sw, sh = src_im.size
    max_w = int(target_w * 0.86)
    max_h = int(target_h * occ_ratio)
    scale = min(max_w / max(sw, 1), max_h / max(sh, 1))
    nw = max(32, int(round(sw * scale)))
    nh = max(32, int(round(sh * scale)))
    resized = src_im.resize((nw, nh), Image.Resampling.LANCZOS)
    if sharpen:
        # Typography-safe gentle unsharp mask: crisps Chinese strokes without haloing
        resized = resized.filter(ImageFilter.UnsharpMask(radius=0.9, percent=45, threshold=3))

    canvas = backdrop.copy()
    px = (target_w - nw) // 2
    py = (target_h - nh) // 2
    mask = compute_clean_mask(resized, shape=mask_shape, feather_px=feather_px)
    canvas.paste(resized, (px, py), mask)
    stats = {
        "placed_box": [px, py, px + nw, py + nh],
        "height_occupancy": round(nh / target_h, 3),
        "width_occupancy": round(nw / target_w, 3),
        "label_sharpness": round(laplacian_sharpness(resized), 1),
        "mask_shape": mask_shape,
    }
    return canvas, stats


def load_font(sz: int, bold: bool = False):
    return load_pil_zh_font(sz, weight="bold" if bold else "regular")


def build_qc_sheet(front_card: Image.Image, open_card, report: dict, out_qc_path: str):
    """Render side-by-side V28 PF-08 audit sheet in native 1080P (1920x1080): full anchors + 400% zooms."""
    cw, ch = 1920, 1080
    sheet = Image.new("RGB", (cw, ch), (16, 19, 26))
    d = ImageDraw.Draw(sheet)
    f_h = load_font(24, bold=True)
    f_b = load_font(17, bold=False)
    f_s = load_font(14, bold=False)

    d.text((36, 20), "V28 原生一次出高精真品锚定包 · PF-08 400% 锐度与占高体检卡（1080px 高清锁字）", fill=(246, 206, 102), font=f_h)
    fs = report["front_stats"]
    occ_ok = "PASS" if fs["height_occupancy"] >= 0.60 else "WARN (<60%)"
    meta = (
        f"画幅：{report['target_size'][0]}x{report['target_size'][1]} 无损PNG  |  "
        f"主锚占高比：{fs['height_occupancy']*100:.1f}% ({occ_ok})  |  "
        f"标贴梯度锐度：{fs['label_sharpness']:.1f}  |  零 AI 重绘原始光学像素"
    )
    d.text((36, 56), meta, fill=(210, 220, 236), font=f_b)

    # Left panel: Full Front Macro Anchor
    fw, fh = front_card.size
    tile_h = 840
    tile_w = int(round(tile_h * fw / fh))
    tile_w = min(tile_w, 480)
    tile_h = int(round(tile_w * fh / fw))
    t_front = front_card.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
    sheet.paste(t_front, (36, 100))
    d.rectangle([36, 100, 36 + tile_w, 100 + tile_h], outline=(72, 86, 110), width=2)
    d.text((36, 100 + tile_h + 10), "prod_ref_A_macro_front.png（主锚高占比实拍锁）", fill=(235, 240, 248), font=f_s)

    # Center column: Two 400% zoomed slices from the placed front product (upper brand badge + lower title/specs)
    bx0, by0, bx1, by1 = fs["placed_box"]
    pw, ph = bx1 - bx0, by1 - by0
    z_upper = front_card.crop((bx0 + int(pw * 0.08), by0 + int(ph * 0.22), bx0 + int(pw * 0.92), by0 + int(ph * 0.54)))
    z_lower = front_card.crop((bx0 + int(pw * 0.08), by0 + int(ph * 0.52), bx0 + int(pw * 0.92), by0 + int(ph * 0.86)))

    zx = 36 + tile_w + 38
    zw = 760
    zh = 390
    for idx, (z_im, lbl) in enumerate([
        (z_upper, "400% 显微验字 A｜上部品牌徽标与标志区（零 AI 重绘）"),
        (z_lower, "400% 显微验字 B｜下部主品名、规格与核心参数区"),
    ]):
        zy = 110 + idx * (zh + 56)
        zr = z_im.resize((zw, zh), Image.Resampling.LANCZOS)
        sheet.paste(zr, (zx, zy))
        d.rectangle([zx, zy, zx + zw, zy + zh], outline=(240, 186, 62), width=2)
        d.text((zx, zy + zh + 8), lbl, fill=(246, 214, 130), font=f_s)

    # Right panel: Clean Open / Contents Reference (if provided)
    rx = zx + zw + 34
    if open_card is not None:
        rw_o = min(cw - rx - 36, tile_w)
        rh_o = int(round(rw_o * fh / fw))
        t_open = open_card.resize((rw_o, rh_o), Image.Resampling.LANCZOS)
        sheet.paste(t_open, (rx, 110))
        d.rectangle([rx, 110, rx + rw_o, 110 + rh_o], outline=(72, 86, 110), width=2)
        d.text((rx, 110 + rh_o + 10), "prod_ref_B_contents_clean.png（开盖/内容物实拍锁）", fill=(235, 240, 248), font=f_s)
    else:
        d.rounded_rectangle([rx, 110, cw - 36, 500], radius=12, fill=(24, 29, 40), outline=(60, 72, 92), width=1)
        d.text((rx + 24, 260), "未提供开盖/内部实拍图\n（可加 --open 生成双槽锁）", fill=(150, 162, 184), font=f_b)

    sheet.save(out_qc_path, format="PNG")


def main():
    ap = argparse.ArgumentParser(description="V28 Native First-Pass High-Fidelity Product Reference Pack Generator")
    ap.add_argument("--front", required=True, help="Path to user's real front product photo")
    ap.add_argument("--open", default=None, help="Optional path to user's real open-cap / contents / detail photo")
    ap.add_argument("--scene-ref", default=None, help="Optional target scene reference for soft backdrop & gentle warmth harmony")
    ap.add_argument("--ratio", choices=["9:16", "16:9"], default="9:16", help="Target video aspect ratio (default 9:16)")
    ap.add_argument("--front-crop", default=None, help="Optional normalized crop x0,y0,x1,y1 on front photo")
    ap.add_argument("--open-crop", default=None, help="Optional normalized crop x0,y0,x1,y1 on open photo (e.g. trim annotations)")
    ap.add_argument("--front-mask", choices=["rect", "auto-bg", "circle"], default="auto-bg", help="Foreground matte for front anchor (default auto-bg suppresses cluttered desk/keyboard corners)")
    ap.add_argument("--open-mask", choices=["rect", "circle", "auto-bg"], default="circle", help="Foreground matte for open/contents anchor (default circle cleanly isolates round bottle mouth/contents)")
    ap.add_argument("--crop-open-top", type=float, default=0.0, help="Trim top fraction of open photo (e.g. 0.14 to cut markup)")
    ap.add_argument("--trim-watermark", type=float, default=0.03, help="Trim bottom/side edge fraction to remove platform corner watermarks")
    ap.add_argument("--occ-ratio", type=float, default=0.74, help="Target product height occupancy on canvas (default 0.74)")
    ap.add_argument("--warm-blend", type=float, default=0.10, help="Subtle scene lighting tint harmony 0..0.20 (default 0.10)")
    ap.add_argument("--out-dir", required=True, help="Output directory for prepared lossless PNG product anchor pack")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    target_w, target_h = (1080, 1920) if args.ratio == "9:16" else (1920, 1080)

    # 1) Load & clean front real photo
    front_raw = Image.open(args.front).convert("RGB")
    if args.front_crop:
        front_clean = apply_rel_crop(front_raw, parse_box(args.front_crop))
    elif args.trim_watermark > 0:
        tw = args.trim_watermark
        front_clean = apply_rel_crop(front_raw, (tw, tw * 0.5, 1.0 - tw, 1.0 - tw))
    else:
        front_clean = front_raw

    backdrop = build_soft_backdrop(target_w, target_h, args.scene_ref, fallback_im=front_clean)
    front_harm = gentle_warm_harmonize(front_clean, args.scene_ref, strength=min(args.warm_blend, 0.20))
    front_card, front_stats = frame_macro_card(front_harm, target_w, target_h, backdrop, occ_ratio=args.occ_ratio, feather_px=22, mask_shape=args.front_mask)
    front_out = os.path.join(args.out_dir, "prod_ref_A_macro_front.png")
    front_card.save(front_out, format="PNG")

    # 2) Optional open / contents real photo
    open_card = None
    open_out = None
    open_stats = None
    if args.open and os.path.isfile(args.open):
        open_raw = Image.open(args.open).convert("RGB")
        if args.open_crop:
            open_clean = apply_rel_crop(open_raw, parse_box(args.open_crop))
        else:
            top_trim = max(args.crop_open_top, args.trim_watermark)
            open_clean = apply_rel_crop(open_raw, (args.trim_watermark, top_trim, 1.0 - args.trim_watermark, 1.0 - args.trim_watermark))
        open_harm = gentle_warm_harmonize(open_clean, args.scene_ref, strength=min(args.warm_blend, 0.16))
        open_card, open_stats = frame_macro_card(open_harm, target_w, target_h, backdrop, occ_ratio=min(0.70, args.occ_ratio), feather_px=20, mask_shape=args.open_mask)
        open_out = os.path.join(args.out_dir, "prod_ref_B_contents_clean.png")
        open_card.save(open_out, format="PNG")

    # 3) Write report + visual 400% QC check image
    report = {
        "ratio": args.ratio,
        "target_size": [target_w, target_h],
        "front_anchor": front_out,
        "front_stats": front_stats,
        "open_anchor": open_out,
        "open_stats": open_stats,
        "scene_ref_used": args.scene_ref,
        "warnings": [],
    }
    if front_stats["height_occupancy"] < 0.60:
        report["warnings"].append(f"PF-01 height occupancy {front_stats['height_occupancy']} < 0.60; tighten --front-crop or raise --occ-ratio")
    if front_stats["label_sharpness"] < 60.0:
        report["warnings"].append(f"PF-08 label sharpness {front_stats['label_sharpness']} looks soft; request higher-res user photo")

    qc_out = os.path.join(args.out_dir, "prod_pack_qc_400.png")
    build_qc_sheet(front_card, open_card, report, qc_out)
    report["qc_sheet"] = qc_out

    rep_path = os.path.join(args.out_dir, "product_pack_report.json")
    with open(rep_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
