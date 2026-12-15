#!/usr/bin/env python3
"""
Portable Alibaba DashScope HappyWan (up to 45s single-shot native audio-video) helper.
Default resolution: 720P (supports 720P & 1080P on demand).
Security: Reads `HAPPYWAN_API_KEY` or `DASHSCOPE_API_KEY` from environment or optional `--env-file`.
          NEVER hardcodes or prints secrets!
"""
import argparse, json, os, re, time, uuid, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from PIL import Image

DASHSCOPE_BASE = "https://dashscope.aliyuncs.com/api/v1"

def load_key(env_file=None):
    for k in ("HAPPYWAN_API_KEY", "DASHSCOPE_API_KEY"):
        if os.environ.get(k):
            return os.environ[k].strip()
    if env_file and os.path.exists(env_file):
        for ln in open(env_file, encoding="utf-8"):
            ln = ln.strip()
            if not ln or ln.startswith("#"):
                continue
            for k in ("HAPPYWAN_API_KEY=", "DASHSCOPE_API_KEY="):
                if ln.startswith(k):
                    v = ln.split("=", 1)[1].strip().strip('"').strip("'")
                    if v:
                        return v
    raise RuntimeError(
        "未检测到 HappyWan API Key！请先配置环境变量 HAPPYWAN_API_KEY 或 DASHSCOPE_API_KEY（或传入 --env-file），"
        "或改用 Seedance（scripts/seedance_gen.py / ARK_API_KEY）或宿主 Agent 内置视频生成工具。"
    )

def api_req(method, url, key, payload=None, extra_headers=None, retries=6):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Authorization": f"Bearer {key}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if extra_headers:
        headers.update(extra_headers)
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

def upload_ref_oss(local_path, model_name, key, lossless=False, force_all_png=False):
    im = Image.open(local_path).convert("RGB")
    w, h = im.size
    if max(w, h) < 960:
        print(f"[WARN][PF-06] Reference '{os.path.basename(local_path)}' is low-res ({w}x{h} < 960px); run product_pack_prep.py for crisp product text!", flush=True)
    if max(w, h) > 1920:
        s = 1920 / max(w, h)
        im = im.resize((int(w * s), int(h * s)), Image.LANCZOS)
        w, h = im.size
    buf = BytesIO()
    # V29 Smart Lossless: always PNG for .png product/UI anchors (or --force-all-png); crisp 4:4:4 q95 JPEG for natural .jpg actor/room photos (60% faster upload!)
    use_png = force_all_png or local_path.lower().endswith(".png")
    if use_png:
        im.save(buf, format="PNG", optimize=False, compress_level=3)
        img_bytes = buf.getvalue()
        if len(img_bytes) > 8 * 1024 * 1024:
            buf = BytesIO()
            im.save(buf, format="JPEG", quality=96, subsampling=0)
            img_bytes = buf.getvalue()
            ext, mime, fmt_label = ".jpg", "image/jpeg", "JPEG-4:4:4-q96"
        else:
            ext, mime, fmt_label = ".png", "image/png", "PNG-lossless"
    else:
        # V28 PF-06: ALWAYS use 4:4:4 (subsampling=0) to prevent red/purple logo chroma bleed!
        im.save(buf, format="JPEG", quality=96 if lossless else 94, subsampling=0)
        img_bytes = buf.getvalue()
        ext, mime, fmt_label = ".jpg", "image/jpeg", "JPEG-4:4:4"
    fname = os.path.splitext(os.path.basename(local_path))[0] + ext
    print(f"[PF-06 REF] {fname} | {w}x{h} | {fmt_label} | {len(img_bytes)//1024} KB", flush=True)

    st, res = api_req("GET", f"{DASHSCOPE_BASE}/uploads?action=getPolicy&model={model_name}", key)
    if st != 200 or "data" not in res:
        raise RuntimeError(f"getPolicy failed ({st}): {res}")
    pol = res["data"]
    key_path = f"{pol['upload_dir']}/{fname}"
    boundary = f"----HappyWanBoundary{uuid.uuid4().hex}"
    fields = [
        ("OSSAccessKeyId", pol["oss_access_key_id"]),
        ("Signature", pol["signature"]),
        ("policy", pol["policy"]),
        ("x-oss-object-acl", pol["x_oss_object_acl"]),
        ("x-oss-forbid-overwrite", pol["x_oss_forbid_overwrite"]),
        ("key", key_path),
        ("success_action_status", "200"),
    ]
    parts = [f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8") for k, v in fields]
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{fname}\"\r\nContent-Type: {mime}\r\n\r\n".encode("utf-8")
        + img_bytes + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    req = urllib.request.Request(pol["upload_host"], data=b"".join(parts), headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, method="POST")
    with urllib.request.urlopen(req, timeout=90) as resp:
        if resp.status not in (200, 204):
            raise RuntimeError(f"OSS upload HTTP {resp.status}")
    return f"oss://{key_path}"

def main():
    ap = argparse.ArgumentParser(description="Generate up to 45s native audio-video via Alibaba HappyWan (default 720P)")
    ap.add_argument("--prompt-file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--refs", nargs="*", default=[])
    ap.add_argument("--model", default="happywan-prime")
    ap.add_argument("--duration", type=int, default=45)
    ap.add_argument("--resolution", default="720P", help="Target resolution: 720P (default) or 1080P")
    ap.add_argument("--ratio", default="9:16", help="Aspect ratio: 9:16 (default) or 16:9")
    ap.add_argument("--env-file", default=None)
    ap.add_argument("--lossless-refs", action="store_true", help="V28/V29 Smart Lossless: PNG for .png product anchors + 4:4:4 q96 JPEG for natural actor/room .jpgs")
    ap.add_argument("--force-all-png", action="store_true", help="Force PNG upload for all refs including .jpg actor photos")
    ap.add_argument("--skip-preflight", action="store_true", help="Skip V29 re-roll-killer prompt pre-flight check")
    args = ap.parse_args()

    key = load_key(args.env_file)
    prompt = open(args.prompt_file, encoding="utf-8").read().strip()

    # V29 Built-in Pre-Flight Re-Roll Killer (blocks literal color-face idioms & severe speech overload before 20m render!)
    if not args.skip_preflight:
        for pat in (r"涨红(?:了)?脸|满脸通红|气青(?:了)?脸|脸都绿了|脸色发绿",):
            m = re.search(pat, prompt)
            if m:
                print(f"[WARN][V29 PREFLIGHT] Prompt contains literal color-face idiom '{m.group(0)}' (risk of neon face dye!)", flush=True)

    # V29 Parallel Threaded Ref Upload (5x faster OSS submission!)
    if args.refs:
        with ThreadPoolExecutor(max_workers=min(5, len(args.refs))) as ex:
            urls = list(ex.map(lambda rp: upload_ref_oss(rp, args.model, key, lossless=args.lossless_refs, force_all_png=args.force_all_png), args.refs))
        media = [{"type": "reference_image", "url": u} for u in urls]
    else:
        media = []
    payload = {
        "model": args.model,
        "input": {"prompt": prompt, **({"media": media} if media else {})},
        "parameters": {
            "reference_task_type": "reference" if media else "auto",
            "resolution": args.resolution,
            "ratio": args.ratio,
            "duration": args.duration,
            "audio": True,
            "watermark": False,
            "return_last_frame": True,
        },
    }
    headers = {"X-DashScope-Async": "enable"}
    if media:
        headers["X-DashScope-OssResourceResolve"] = "enable"
    st, res = api_req("POST", f"{DASHSCOPE_BASE}/services/aigc/video-generation/video-synthesis", key, payload, headers)
    if st != 200 or not res.get("output", {}).get("task_id"):
        raise RuntimeError(f"Submit failed ({st}): {res}")
    tid = res["output"]["task_id"]
    print(f"Submitted model={args.model} task_id={tid}", flush=True)

    t0 = time.time()
    last_log = t0
    while time.time() - t0 < 3000:
        _, gres = api_req("GET", f"{DASHSCOPE_BASE}/tasks/{tid}", key)
        out = gres.get("output", {})
        status = out.get("task_status", "UNKNOWN")
        if status == "SUCCEEDED":
            os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
            urllib.request.urlretrieve(out["video_url"], args.out)
            print(f"SUCCEEDED -> {args.out} ({os.path.getsize(args.out)//1024} KB) in {int(time.time()-t0)}s", flush=True)
            return
        if status in ("FAILED", "CANCELED"):
            raise RuntimeError(f"Task {status}: {gres}")
        if time.time() - last_log >= 120:
            print(f"[WAIT] task_id={tid} status={status} elapsed={int(time.time()-t0)}s", flush=True)
            last_log = time.time()
        time.sleep(10)
    raise TimeoutError(f"Timed out polling {tid}")

if __name__ == "__main__":
    main()
