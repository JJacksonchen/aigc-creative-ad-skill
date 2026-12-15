#!/usr/bin/env python3
"""
Portable Volcengine Ark Seedance (`doubao-seedance-2-0` / `seedance`) video generator.
Default resolution: 720p (supports 720p & 1080p on demand), native synchronized audio.
Security: Reads `ARK_API_KEY` or `SEEDANCE_API_KEY` from environment or optional `--env-file`.
          NEVER hardcodes or prints credentials!

Seedance 2.0 Empirical Guardrail:
  Never mix `first_frame` and `reference_image` in the same request! For multi-segment
  tail-frame continuity, pass the previous segment's last frame as the 1st `--refs` image
  (`role: "reference_image"` -> referenced in prompt as `图片1` / `图1`) alongside locked
  character & product reference anchors.

Usage:
  python3 seedance_gen.py --prompt-file seg1.txt --out raw/seg1_12s.mp4 \
    --duration 12 --ratio 9:16 --resolution 720p \
    --refs cast1.jpg cast2.jpg prod_pack/prod_ref_A_macro_front.png
"""
import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from PIL import Image

DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"
DEFAULT_MODEL = "doubao-seedance-2-0-260128"


def load_key(env_file=None):
    for k in ("ARK_API_KEY", "SEEDANCE_API_KEY", "VOLC_ARK_API_KEY"):
        if os.environ.get(k):
            return os.environ[k].strip()
    if env_file and os.path.isfile(env_file):
        for ln in open(env_file, encoding="utf-8"):
            ln = ln.strip()
            if not ln or ln.startswith("#"):
                continue
            for k in ("ARK_API_KEY=", "SEEDANCE_API_KEY=", "VOLC_ARK_API_KEY="):
                if ln.startswith(k):
                    v = ln.split("=", 1)[1].strip().strip('"').strip("'")
                    if v:
                        return v
    raise RuntimeError(
        "未检测到 Seedance API Key！请先配置环境变量 ARK_API_KEY 或 SEEDANCE_API_KEY（或传入 --env-file），"
        "或改用宿主 Agent 内置生视频工具 / HappyWan（HAPPYWAN_API_KEY）。"
    )


def api_req(method, url, key, payload=None, retries=5):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Authorization": f"Bearer {key}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="ignore")
            if e.code >= 500 and attempt < retries - 1:
                time.sleep(3 * (attempt + 1))
                continue
            try:
                return e.code, json.loads(body)
            except Exception:
                return e.code, {"raw": body}
        except Exception:
            if attempt < retries - 1:
                time.sleep(3 * (attempt + 1))
                continue
            raise


def encode_ref_data_uri(local_path: str, lossless: bool = False, force_all_png: bool = False) -> str:
    """Convert local image (or pass-through http(s) URL) to crisp Data URI for Ark Seedance reference_image."""
    if local_path.startswith(("http://", "https://", "data:")):
        return local_path
    im = Image.open(local_path).convert("RGB")
    w, h = im.size
    if max(w, h) < 720:
        print(f"[WARN][PF-06] Reference '{os.path.basename(local_path)}' is low-res ({w}x{h} < 720px)", flush=True)
    if max(w, h) > 1920:
        s = 1920 / max(w, h)
        im = im.resize((int(w * s), int(h * s)), Image.Resampling.LANCZOS)
        w, h = im.size

    buf = BytesIO()
    use_png = force_all_png or local_path.lower().endswith(".png")
    if use_png:
        im.save(buf, format="PNG", optimize=False, compress_level=3)
        raw = buf.getvalue()
        if len(raw) <= 6 * 1024 * 1024:
            mime, tag = "image/png", "PNG-lossless"
        else:
            buf = BytesIO()
            im.save(buf, format="JPEG", quality=96, subsampling=0)
            raw = buf.getvalue()
            mime, tag = "image/jpeg", "JPEG-4:4:4-q96"
    else:
        im.save(buf, format="JPEG", quality=96 if lossless else 93, subsampling=0)
        raw = buf.getvalue()
        mime, tag = "image/jpeg", "JPEG-4:4:4"

    print(f"[SEEDANCE REF] {os.path.basename(local_path)} | {w}x{h} | {tag} | {len(raw)//1024} KB", flush=True)
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def main():
    ap = argparse.ArgumentParser(description="Generate 4-15s native audio-video via Volcengine Ark Seedance (default 720p)")
    ap.add_argument("--prompt-file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--refs", nargs="*", default=[], help="Reference image paths or URLs (all sent as role=reference_image)")
    ap.add_argument("--model", default=os.environ.get("SEEDANCE_MODEL", DEFAULT_MODEL))
    ap.add_argument("--base-url", default=os.environ.get("ARK_BASE_URL", DEFAULT_BASE_URL))
    ap.add_argument("--duration", type=int, default=12, help="Segment duration in seconds (default 12; supports 4-15)")
    ap.add_argument("--resolution", default="720p", help="Target resolution: 720p (default) or 1080p")
    ap.add_argument("--ratio", default="9:16", help="Aspect ratio: 9:16, 16:9, 1:1, etc.")
    ap.add_argument("--no-audio", action="store_true", help="Disable native synchronized audio generation")
    ap.add_argument("--lossless-refs", action="store_true", help="Smart lossless: PNG for .png product anchors + 4:4:4 JPEG for .jpg refs")
    ap.add_argument("--force-all-png", action="store_true")
    ap.add_argument("--env-file", default=None)
    ap.add_argument("--skip-preflight", action="store_true")
    args = ap.parse_args()

    key = load_key(args.env_file)
    prompt = open(args.prompt_file, encoding="utf-8").read().strip()

    if not args.skip_preflight:
        for pat in (r"涨红(?:了)?脸|满脸通红|气青(?:了)?脸|脸都绿了|脸色发绿",):
            m = re.search(pat, prompt)
            if m:
                print(f"[WARN][V29 PREFLIGHT] Prompt contains literal color-face idiom '{m.group(0)}' (risk of neon face dye!)", flush=True)

    # Normalize resolution casing for Ark API ('720p' / '1080p')
    res_norm = args.resolution.strip().lower()
    if res_norm in ("720", "720p"):
        res_norm = "720p"
    elif res_norm in ("1080", "1080p"):
        res_norm = "1080p"

    content = [{"type": "text", "text": prompt}]
    if args.refs:
        with ThreadPoolExecutor(max_workers=min(5, len(args.refs))) as ex:
            uris = list(ex.map(lambda rp: encode_ref_data_uri(rp, lossless=args.lossless_refs, force_all_png=args.force_all_png), args.refs))
        for u in uris:
            content.append({
                "type": "image_url",
                "image_url": {"url": u},
                "role": "reference_image",
            })

    payload = {
        "model": args.model,
        "content": content,
        "resolution": res_norm,
        "ratio": args.ratio,
        "duration": args.duration,
        "generate_audio": not args.no_audio,
        "watermark": False,
    }
    base = args.base_url.rstrip("/")
    st, res = api_req("POST", f"{base}/contents/generations/tasks", key, payload)
    tid = res.get("id") or (res.get("data") or {}).get("id")
    if st not in (200, 201) or not tid:
        raise RuntimeError(f"Seedance submit failed ({st}): {res}")
    print(f"Submitted model={args.model} resolution={res_norm} duration={args.duration}s task_id={tid}", flush=True)

    t0 = time.time()
    last_log = t0
    while time.time() - t0 < 2400:
        _, gres = api_req("GET", f"{base}/contents/generations/tasks/{tid}", key)
        status = str(gres.get("status", "unknown")).lower()
        if status in ("succeeded", "completed"):
            c = gres.get("content") or {}
            vurl = c.get("video_url") or gres.get("video_url")
            if not vurl:
                raise RuntimeError(f"Succeeded but missing video_url: {gres}")
            os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
            urllib.request.urlretrieve(vurl, args.out)
            print(f"SUCCEEDED -> {args.out} ({os.path.getsize(args.out)//1024} KB) in {int(time.time()-t0)}s", flush=True)
            return
        if status in ("failed", "canceled", "cancelled", "expired"):
            raise RuntimeError(f"Seedance task {status}: {gres}")
        if time.time() - last_log >= 120:
            print(f"[WAIT] task_id={tid} status={status} elapsed={int(time.time()-t0)}s", flush=True)
            last_log = time.time()
        time.sleep(8)
    raise TimeoutError(f"Timed out polling Seedance task {tid}")


if __name__ == "__main__":
    main()
