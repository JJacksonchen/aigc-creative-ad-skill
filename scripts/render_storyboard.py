#!/usr/bin/env python3
"""
V28 4A-Grade Zero-Truncation Visual Storyboard PNG Renderer (`render_storyboard.py`)
Global Mobile-First 1080P Resolution Standard:
  - Default canvas width: 1080px (native 1080P mobile scroll readability, fast & lightweight!)
  - Supports BOTH 9:16 portrait & 16:9 widescreen productions with:
    * Dynamic zero-truncation Masthead (Title, Brand/Product, Reference Viral URL, Selling Points, Art-Style DNA + Hex Swatches)
    * Multi-row smart Asset Lock Strip (Cast + Scene + V28 1:1 Product Anchors — head-safe crop, crisp large mobile tiles!)
    * Dynamic zero-truncation 2-Column (1080P mobile) / 3-Column (optional wider) Storyboard Shot Grid
    * V23 Bespoke Anti-Template Ending & Compliance Approval Footer (ZERO V1 fixed-template wording)

Usage:
  python3 render_storyboard.py --manifest storyboard_manifest.json --out storyboard_preview.png [--theme dark|light] [--width 1080]
"""
import argparse
import json
import math
import os
import statistics
import sys
from PIL import Image, ImageDraw, ImageFont

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
try:
    from check_env import find_zh_font, load_pil_zh_font  # noqa: E402
except Exception:
    def find_zh_font():
        return None
    def load_pil_zh_font(size: int, weight: str = "regular"):
        return ImageFont.load_default()


def load_font_weight(size: int, weight: str = "regular", fallback_path=None):
    """Cross-platform CJK font loader (macOS PingFang / Linux Noto-WenQuanYi / Windows YaHei)."""
    f = load_pil_zh_font(size, weight=weight)
    if f is not None:
        return f
    if fallback_path and os.path.isfile(fallback_path):
        try:
            return ImageFont.truetype(fallback_path, size)
        except Exception:
            pass
    return ImageFont.load_default()


def wrap_text(draw, text, font, max_width):
    if not text:
        return []
    lines = []
    for para in str(text).split("\n"):
        if not para:
            lines.append("")
            continue
        cur = ""
        for ch in para:
            cand = cur + ch
            bbox = draw.textbbox((0, 0), cand, font=font)
            if (bbox[2] - bbox[0]) <= max_width or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
    return lines


def fit_cover_smart(img, target_w, target_h, top_bias=0.22):
    """Aspect-preserving cover crop with slight top bias so portraits never cut heads & products never cut tops."""
    iw, ih = img.size
    scale = max(target_w / max(iw, 1), target_h / max(ih, 1))
    nw, nh = max(target_w, int(round(iw * scale))), max(target_h, int(round(ih * scale)))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    left = max(0, (nw - target_w) // 2)
    extra_y = max(0, nh - target_h)
    top = int(round(extra_y * top_bias))
    return resized.crop((left, top, left + target_w, top + target_h))


def placeholder_frame(w, h, label, font, palette):
    img = Image.new("RGB", (w, h), palette["placeholder_bg"])
    d = ImageDraw.Draw(img)
    d.rectangle([2, 2, w - 3, h - 3], outline=palette["border"], width=2)
    lines = wrap_text(d, label, font, w - 24)
    y = max(16, (h - len(lines) * 24) // 2)
    for ln in lines:
        bw = d.textbbox((0, 0), ln, font=font)[2]
        d.text(((w - bw) // 2, y), ln, fill=palette["muted"], font=font)
        y += 24
    return img


def resolve_path(base_dir, p):
    if not p:
        return None
    if os.path.isabs(p):
        return p
    return os.path.normpath(os.path.join(base_dir, p))


def parse_hex_color(s, default=(120, 140, 180)):
    try:
        h = str(s).strip().lstrip("#")
        if len(h) == 6:
            return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))
    except Exception:
        pass
    return default


def get_theme(theme_name: str, is_track_b: bool):
    if theme_name == "light":
        return {
            "bg": (248, 247, 244),
            "card": (255, 255, 255),
            "panel": (242, 240, 235),
            "border": (214, 210, 202),
            "text": (24, 26, 32),
            "subtext": (72, 78, 90),
            "muted": (118, 124, 136),
            "accent": (14, 124, 186) if is_track_b else (188, 118, 18),
            "dlg": (152, 74, 12),
            "aud": (22, 124, 92),
            "cam": (42, 96, 174),
            "pill_bg": (235, 232, 224),
            "placeholder_bg": (236, 234, 228),
        }
    return {
        "bg": (13, 16, 22),
        "card": (21, 25, 34),
        "panel": (18, 22, 30),
        "border": (46, 55, 74),
        "text": (244, 247, 252),
        "subtext": (196, 206, 224),
        "muted": (134, 146, 168),
        "accent": (72, 202, 245) if is_track_b else (0, 204, 142),
        "dlg": (255, 226, 138),
        "aud": (122, 226, 182),
        "cam": (136, 182, 252),
        "pill_bg": (36, 44, 62),
        "placeholder_bg": (28, 33, 45),
    }


def main():
    ap = argparse.ArgumentParser(description="Render V28 mobile-first 1080P zero-truncation 4A visual storyboard PNG")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--theme", choices=["dark", "light"], default="dark")
    ap.add_argument("--width", type=int, default=1080, help="Canvas width in px (default: 1080 mobile-first 1080P)")
    args = ap.parse_args()

    with open(args.manifest, "r", encoding="utf-8") as f:
        m = json.load(f)
    base_dir = os.path.dirname(os.path.abspath(args.manifest))
    zh_fallback = find_zh_font()

    canvas_w = max(900, min(int(args.width), 1920))
    is_mobile = canvas_w <= 1280
    # Crisp, highly legible typography tuned specifically for 1080P mobile viewing (no tiny squint text!)
    if is_mobile:
        sz_title, sz_sec, sz_sub, sz_card_h, sz_body, sz_small = 25, 19, 15, 16, 15, 13
        lh_sub, lh_body, lh_small = 23, 22, 19
        margin, gutter, pad = 24, 18, 16
    else:
        sz_title, sz_sec, sz_sub, sz_card_h, sz_body, sz_small = 32, 22, 18, 18, 16, 14
        lh_sub, lh_body, lh_small = 26, 24, 21
        margin, gutter, pad = 36, 22, 22

    f_title = load_font_weight(sz_title, "semibold", zh_fallback)
    f_sec = load_font_weight(sz_sec, "semibold", zh_fallback)
    f_sub = load_font_weight(sz_sub, "medium", zh_fallback)
    f_card_h = load_font_weight(sz_card_h, "semibold", zh_fallback)
    f_body = load_font_weight(sz_body, "regular", zh_fallback)
    f_body_m = load_font_weight(sz_body, "medium", zh_fallback)
    f_small = load_font_weight(sz_small, "regular", zh_fallback)

    project = m.get("project") or {}
    shots = m.get("shots") or []
    assets = m.get("assets") or {}
    ending_spec = m.get("ending_spec") or m.get("packshot") or {}
    aspect = str(project.get("aspect_ratio", "9:16"))
    is_portrait = "9:16" in aspect or "3:4" in aspect
    track = str(project.get("track", "Track A"))
    pal = get_theme(args.theme, ("B" in track and "Track" in track) or "alien" in track.lower())
    # Allow per-project accent color override from first vibrant swatch if specified
    if project.get("accent_hex"):
        pal["accent"] = parse_hex_color(project.get("accent_hex"), pal["accent"])

    inner_w = canvas_w - margin * 2
    dummy = ImageDraw.Draw(Image.new("RGB", (10, 10)))

    # 1) Measure Masthead dynamically (ZERO truncation!)
    durs = [float(s.get("duration_s", 3.0)) for s in shots]
    total_dur = sum(durs)
    med_shot = round(statistics.median(durs), 2) if durs else 0.0

    title_str = f"AIGC创意广告 · 导演分镜故事板 | {project.get('title', '未命名创意广告')}"
    meta_str = (
        f"品牌/产品：{project.get('brand', '')} {project.get('product_name', '-')}  ·  "
        f"画幅：{aspect}  ·  总时长：{total_dur:.1f}s（{len(shots)} 拍 · 中位 {med_shot}s）  ·  "
        f"引擎：{project.get('engine', 'V28 1080P')}  ·  母带：-14.0 LUFS / TP<-1.0dBTP"
    )
    ref_str = ""
    if project.get("reference_title") or project.get("reference_url"):
        ref_str = f"参考爆款原片：{project.get('reference_title', '')}  {project.get('reference_url', '')}".strip()
    target_aud_str = f"目标人群（给谁看）：{project.get('target_audience')}" if project.get("target_audience") else ""
    benefits_str = f"核心利益点与卖法：{project.get('selling_points', project.get('atomic_hook', '-'))}"
    style_str = f"画风与视听 DNA（V22）：{project.get('style_dna', '电影实拍质感')}"
    if project.get("pronunciation_locks"):
        style_str += f"  |  读音锁：{project.get('pronunciation_locks')}"

    swatches = project.get("style_palette") or []
    hdr_text_w = inner_w - pad * 2 - 14
    title_lines = wrap_text(dummy, title_str, f_title, hdr_text_w)
    meta_lines = wrap_text(dummy, meta_str, f_sub, hdr_text_w)
    target_aud_lines = wrap_text(dummy, target_aud_str, f_body_m, hdr_text_w) if target_aud_str else []
    ref_lines = wrap_text(dummy, ref_str, f_small, hdr_text_w) if ref_str else []
    ben_lines = wrap_text(dummy, benefits_str, f_body, hdr_text_w)
    swatch_row_w = (len(swatches) * 32 + 12) if (swatches and not is_mobile) else 0
    sty_lines = wrap_text(dummy, style_str, f_body, hdr_text_w - swatch_row_w)

    header_h = (
        pad + len(title_lines) * (sz_title + 8) + 8
        + len(meta_lines) * lh_sub + 6
        + (len(target_aud_lines) * lh_body + 6 if target_aud_lines else 0)
        + (len(ref_lines) * lh_small + 6 if ref_lines else 0)
        + len(ben_lines) * lh_body + 6
        + len(sty_lines) * lh_body
        + ((34 if swatches else 0) if is_mobile else 0)
        + pad
    )

    # 2) Build Asset Lock Cards (Cast + Scene + V28 1:1 Product Anchors) — wraps cleanly on 1080P mobile!
    asset_cards = []
    if isinstance(assets.get("items"), list):
        for it in assets["items"]:
            asset_cards.append({
                "role": it.get("role", "资产"),
                "note": it.get("note", ""),
                "path": resolve_path(base_dir, it.get("path")),
            })
    else:
        if assets.get("product_hero"):
            asset_cards.append({"role": "1:1 真品实尺锚定", "note": assets.get("product_note", "PC-09/PC-10 400%验字"), "path": resolve_path(base_dir, assets.get("product_hero"))})
        for role, val in (assets.get("cast_refs") or {}).items():
            if isinstance(val, dict):
                asset_cards.append({"role": f"人物：{role}", "note": val.get("note", ""), "path": resolve_path(base_dir, val.get("path"))})
            else:
                asset_cards.append({"role": f"人物：{role}", "note": "", "path": resolve_path(base_dir, val)})
        for env_k, val in (assets.get("env_refs") or {}).items():
            if isinstance(val, dict):
                asset_cards.append({"role": f"场景/道具：{env_k}", "note": val.get("note", ""), "path": resolve_path(base_dir, val.get("path"))})
            else:
                asset_cards.append({"role": f"场景/道具：{env_k}", "note": "", "path": resolve_path(base_dir, val)})

    asset_cards = asset_cards[:6]
    asset_rows = []
    asset_row_heights = []
    asset_tile_w, asset_tile_h = 0, 0
    asset_strip_h = 0
    a_gap = 14 if is_mobile else 18
    if asset_cards:
        # On 1080P mobile: max 3 per row so every character/UI card is >=310px wide and crystal sharp!
        max_per_row = 3 if is_mobile else min(len(asset_cards), 6)
        cols_a = min(len(asset_cards), max_per_row)
        asset_tile_w = (inner_w - pad * 2 - a_gap * (cols_a - 1)) // cols_a
        asset_tile_h = int(asset_tile_w * 1.48) if is_portrait else int(asset_tile_w * 0.62)
        for i in range(0, len(asset_cards), cols_a):
            asset_rows.append(asset_cards[i : i + cols_a])
        for ar in asset_rows:
            max_cap_h = 0
            for ac in ar:
                ac["role_lines"] = wrap_text(dummy, ac["role"], f_body_m, asset_tile_w)
                ac["note_lines"] = wrap_text(dummy, ac["note"], f_small, asset_tile_w) if ac["note"] else []
                ch = len(ac["role_lines"]) * lh_body + (len(ac["note_lines"]) * lh_small + 4 if ac["note_lines"] else 0)
                max_cap_h = max(max_cap_h, ch)
            asset_row_heights.append(asset_tile_h + 10 + max_cap_h)
        asset_strip_h = pad + sz_sec + 16 + sum(asset_row_heights) + a_gap * max(0, len(asset_rows) - 1) + pad

    # 3) Pre-measure every Storyboard Shot Card dynamically (2-col big crisp cards on 1080P mobile!)
    if is_mobile:
        cols = 2
    else:
        cols = (3 if len(shots) in (3, 6) else 4) if is_portrait else 3
    card_w = (inner_w - gutter * (cols - 1)) // cols
    card_pad = 12 if is_mobile else 14
    thumb_w = card_w - card_pad * 2
    thumb_h = int(thumb_w * 16 / 9) if is_portrait else int(thumb_w * 9 / 16)

    shot_layouts = []
    cur_t = 0.0
    for idx, s in enumerate(shots, 1):
        dur = float(s.get("duration_s", 3.0))
        t_start = float(s["t_start"]) if "t_start" in s else cur_t
        t_end = float(s["t_end"]) if "t_end" in s else (t_start + dur)
        cur_t = t_end

        cam_txt = f"景别/运镜：{s.get('shot_size', '')} · {s.get('camera_move', '')}".strip(" ·")
        vis_txt = f"画面：{s.get('visual_summary', s.get('prompt', ''))}"
        spk = s.get("speaker") or ""
        dlg = s.get("dialogue") or ""
        dlg_txt = f"台词 [{spk}]：{dlg}" if dlg else "台词：（纯视觉动作 / 呼吸留白）"
        sfx_list = s.get("sfx") or []
        sfx_names = [x.get("cue") if isinstance(x, dict) else str(x) for x in sfx_list]
        aud_parts = []
        if sfx_names:
            aud_parts.append("声效：" + "、".join(sfx_names))
        if s.get("bgm_state"):
            aud_parts.append("配乐：" + str(s.get("bgm_state")))
        if s.get("pc_lock"):
            aud_parts.append("防呆：" + str(s.get("pc_lock")))
        aud_txt = "  |  ".join(aud_parts) if aud_parts else "声音：自然环境底噪"

        tw = card_w - card_pad * 2
        cam_lines = wrap_text(dummy, cam_txt, f_small, tw)
        vis_lines = wrap_text(dummy, vis_txt, f_body, tw)
        dlg_lines = wrap_text(dummy, dlg_txt, f_body_m, tw)
        aud_lines = wrap_text(dummy, aud_txt, f_small, tw)

        top_bar_h = 42 if is_mobile else 50
        body_h = (
            12
            + len(cam_lines) * lh_small + 6
            + len(vis_lines) * lh_body + 8
            + len(dlg_lines) * lh_body + 8
            + len(aud_lines) * lh_small + 14
        )
        shot_layouts.append({
            "idx": idx,
            "shot": s,
            "t_start": t_start,
            "t_end": t_end,
            "dur": t_end - t_start,
            "cam_lines": cam_lines,
            "vis_lines": vis_lines,
            "dlg_lines": dlg_lines,
            "aud_lines": aud_lines,
            "top_bar_h": top_bar_h,
            "card_h": top_bar_h + thumb_h + body_h,
        })

    rows = [shot_layouts[i : i + cols] for i in range(0, len(shot_layouts), cols)]
    row_heights = [max(item["card_h"] for item in r) for r in rows] if rows else []

    # 4) Measure V23 Bespoke Ending & Approval Footer dynamically
    end_route = ending_spec.get("ending_route", ending_spec.get("headline", "V23 剧情原生自然收束（0黑框模板）"))
    sub_font = ending_spec.get("subtitle_style", "零黑底胶囊定制无框字幕")
    comp_txt = ending_spec.get("compliance_notice", project.get("disclaimer", "遵守广告合规底线"))
    ftr_l1 = f"V23 定制视觉与原生结局方案：{end_route}  ·  字幕风格：{sub_font}"
    ftr_l2 = f"合规与审批门禁：{comp_txt}  |  Phase 3 审定确认：请核验人物画风、真品 UI 与分镜节奏后回复「确认产出」启动 Phase 4 视频生成！"
    f1_lines = wrap_text(dummy, ftr_l1, f_sub, inner_w - pad * 2)
    f2_lines = wrap_text(dummy, ftr_l2, f_body, inner_w - pad * 2)
    footer_h = pad + len(f1_lines) * lh_sub + 8 + len(f2_lines) * lh_body + pad

    # Total canvas height
    canvas_h = (
        margin
        + header_h + gutter
        + (asset_strip_h + gutter if asset_strip_h else 0)
        + sz_sec + 16
        + sum(row_heights)
        + gutter * max(0, len(row_heights) - 1)
        + gutter
        + footer_h
        + margin
    )

    img = Image.new("RGB", (canvas_w, canvas_h), pal["bg"])
    draw = ImageDraw.Draw(img)

    # --- Render Masthead ---
    y = margin
    draw.rounded_rectangle([margin, y, canvas_w - margin, y + header_h], radius=16, fill=pal["card"], outline=pal["border"], width=2)
    draw.rectangle([margin, y + 16, margin + 7, y + header_h - 16], fill=pal["accent"])

    cy = y + pad
    tx0 = margin + pad + 10
    for ln in title_lines:
        draw.text((tx0, cy), ln, fill=pal["text"], font=f_title)
        cy += sz_title + 8
    cy += 4
    for ln in meta_lines:
        draw.text((tx0, cy), ln, fill=pal["accent"], font=f_sub)
        cy += lh_sub
    cy += 4
    for ln in target_aud_lines:
        draw.text((tx0, cy), ln, fill=pal["dlg"], font=f_body_m)
        cy += lh_body
    if target_aud_lines:
        cy += 4
    for ln in ref_lines:
        draw.text((tx0, cy), ln, fill=pal["cam"], font=f_small)
        cy += lh_small
    if ref_lines:
        cy += 4
    for ln in ben_lines:
        draw.text((tx0, cy), ln, fill=pal["subtext"], font=f_body)
        cy += lh_body
    cy += 4
    sty_start_y = cy
    for ln in sty_lines:
        draw.text((tx0, cy), ln, fill=pal["muted"], font=f_body)
        cy += lh_body
    if swatches:
        if is_mobile:
            sx = tx0
            sy = cy + 6
            for hx in swatches:
                rgb = parse_hex_color(hx)
                draw.rounded_rectangle([sx, sy, sx + 22, sy + 22], radius=5, fill=rgb, outline=pal["border"], width=1)
                draw.text((sx + 28, sy + 2), str(hx), fill=pal["muted"], font=f_small)
                sx += 108
        else:
            sx = canvas_w - margin - pad - len(swatches) * 32
            for hx in swatches:
                rgb = parse_hex_color(hx)
                draw.rounded_rectangle([sx, sty_start_y, sx + 24, sty_start_y + 24], radius=5, fill=rgb, outline=pal["border"], width=1)
                sx += 32

    y += header_h + gutter

    # --- Render Asset Lock Strip ---
    if asset_cards:
        draw.rounded_rectangle([margin, y, canvas_w - margin, y + asset_strip_h], radius=14, fill=pal["panel"], outline=pal["border"], width=1)
        draw.text((margin + pad, y + pad - 2), "人物定妆 × 场景画风 × V28 1080P 真品锚定栏（Phase 4 直接复用 · 所见即所得）", fill=pal["text"], font=f_sec)
        ay = y + pad + sz_sec + 14
        for ar, arh in zip(asset_rows, asset_row_heights):
            ax = margin + pad
            for ac in ar:
                apath = ac["path"]
                if apath and os.path.isfile(apath):
                    try:
                        tile = fit_cover_smart(Image.open(apath).convert("RGB"), asset_tile_w, asset_tile_h, top_bias=0.16)
                    except Exception:
                        tile = placeholder_frame(asset_tile_w, asset_tile_h, ac["role"], f_small, pal)
                else:
                    tile = placeholder_frame(asset_tile_w, asset_tile_h, ac["role"], f_small, pal)
                img.paste(tile, (ax, ay))
                draw.rectangle([ax, ay, ax + asset_tile_w, ay + asset_tile_h], outline=pal["border"], width=1)
                ty = ay + asset_tile_h + 8
                for ln in ac["role_lines"]:
                    draw.text((ax, ty), ln, fill=pal["text"], font=f_body_m)
                    ty += lh_body
                for ln in ac["note_lines"]:
                    draw.text((ax, ty), ln, fill=pal["muted"], font=f_small)
                    ty += lh_small
                ax += asset_tile_w + a_gap
            ay += arh + a_gap
        y += asset_strip_h + gutter

    # --- Render Shot Grid ---
    draw.text((margin + 2, y), f"逐拍可视化分镜故事板（共 {len(shots)} 拍 · 零截断全量台词与声画调度）", fill=pal["text"], font=f_sec)
    y += sz_sec + 16

    for row, rh in zip(rows, row_heights):
        x = margin
        for item in row:
            s = item["shot"]
            top_bar_h = item["top_bar_h"]
            draw.rounded_rectangle([x, y, x + card_w, y + rh], radius=12, fill=pal["card"], outline=pal["border"], width=2)
            shot_hdr = f"#{item['idx']:02d}  {item['t_start']:04.1f}s–{item['t_end']:04.1f}s ({item['dur']:.1f}s)"
            draw.text((x + card_pad, y + 11), shot_hdr, fill=pal["accent"], font=f_card_h)
            beat_tag = s.get("beat", "")
            if beat_tag:
                bw = draw.textbbox((0, 0), beat_tag, font=f_small)[2]
                max_pill_w = card_w - 220
                if bw <= max_pill_w:
                    draw.rounded_rectangle([x + card_w - bw - card_pad - 14, y + 9, x + card_w - card_pad, y + 32], radius=7, fill=pal["pill_bg"])
                    draw.text((x + card_w - bw - card_pad - 7, y + 12), beat_tag, fill=pal["text"], font=f_small)

            kf_path = resolve_path(base_dir, s.get("keyframe") or s.get("frame_path") or s.get("image"))
            if kf_path and os.path.isfile(kf_path):
                try:
                    kf = fit_cover_smart(Image.open(kf_path).convert("RGB"), thumb_w, thumb_h, top_bias=0.20)
                except Exception:
                    kf = placeholder_frame(thumb_w, thumb_h, f"Shot #{item['idx']:02d}", f_body, pal)
            else:
                kf = placeholder_frame(thumb_w, thumb_h, f"分镜关键帧 #{item['idx']:02d}", f_body, pal)
            img.paste(kf, (x + card_pad, y + top_bar_h))
            draw.rectangle([x + card_pad, y + top_bar_h, x + card_pad + thumb_w, y + top_bar_h + thumb_h], outline=pal["border"], width=1)

            ty = y + top_bar_h + thumb_h + 12
            for ln in item["cam_lines"]:
                draw.text((x + card_pad, ty), ln, fill=pal["cam"], font=f_small)
                ty += lh_small
            ty += 6
            for ln in item["vis_lines"]:
                draw.text((x + card_pad, ty), ln, fill=pal["text"], font=f_body)
                ty += lh_body
            ty += 8
            dlg_color = pal["dlg"] if s.get("dialogue") else pal["muted"]
            for ln in item["dlg_lines"]:
                draw.text((x + card_pad, ty), ln, fill=dlg_color, font=f_body_m)
                ty += lh_body
            ty += 8
            for ln in item["aud_lines"]:
                draw.text((x + card_pad, ty), ln, fill=pal["aud"], font=f_small)
                ty += lh_small
            x += card_w + gutter
        y += rh + gutter

    # --- Render V23 Ending & Client Approval Footer ---
    draw.rounded_rectangle([margin, y, canvas_w - margin, y + footer_h], radius=12, fill=pal["panel"], outline=pal["accent"], width=2)
    fy = y + pad
    for ln in f1_lines:
        draw.text((margin + pad, fy), ln, fill=pal["text"], font=f_sub)
        fy += lh_sub
    fy += 8
    for ln in f2_lines:
        draw.text((margin + pad, fy), ln, fill=pal["subtext"], font=f_body)
        fy += lh_body

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    img.save(args.out, format="PNG", optimize=True)
    print(f"[V28 STORYBOARD 1080P] Saved {canvas_w}x{canvas_h} PNG -> {args.out}")


if __name__ == "__main__":
    main()
