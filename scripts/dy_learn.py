#!/usr/bin/env python3
"""
Continuous Douyin CLI (`dy`) learning & FFmpeg forensic reverse-engineering tool.
- Searches Douyin safely via `dy search --json-output` (human-paced; stops immediately on `verify_check`).
- Downloads top viral reference videos (no watermark) OR ingests a `--local-dir` of MP4s.
- Runs FFmpeg scene-cut cadence & EBU R128 loudness forensics.
- Extracts a 12-frame keyframe contact sheet PNG per video for direct multimodal visual study.
- Appends discoveries into `references/viral-benchmarks.json`.
"""
import argparse
import glob
import json
import os
import re
import statistics
import subprocess
import sys
import time
import urllib.request
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(SCRIPT_DIR)
BENCH_PATH = os.path.join(SKILL_DIR, "references", "viral-benchmarks.json")

sys.path.insert(0, SCRIPT_DIR)
from check_env import find_ffmpeg, find_ffprobe  # noqa: E402


def probe_video(ffprobe, path):
    out = subprocess.check_output(
        [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
        text=True,
    )
    d = json.loads(out)
    vs = next((s for s in d["streams"] if s["codec_type"] == "video"), {})
    dur = float(d["format"].get("duration", 0))
    fps_raw = vs.get("r_frame_rate", "30/1")
    num, den = fps_raw.split("/")
    return {
        "duration_s": round(dur, 2),
        "width": int(vs.get("width", 0)),
        "height": int(vs.get("height", 0)),
        "fps": round(float(num) / max(float(den), 1.0), 2),
    }


def analyze_video_forensics(ffmpeg, ffprobe, mp4_path, contact_out=None):
    info = probe_video(ffprobe, mp4_path)
    dur = info["duration_s"]

    # Scene cut detection
    p_cut = subprocess.run(
        [ffmpeg, "-i", mp4_path, "-vf", "select='gt(scene,0.28)',showinfo", "-f", "null", "-"],
        stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True,
    )
    cuts = [0.0]
    for m in re.finditer(r"pts_time:([0-9.]+)", p_cut.stderr):
        t = float(m.group(1))
        if t - cuts[-1] >= 0.35:
            cuts.append(round(t, 2))
    if dur - cuts[-1] >= 0.35:
        cuts.append(round(dur, 2))
    shot_durs = [round(cuts[i + 1] - cuts[i], 2) for i in range(len(cuts) - 1)]

    # EBU R128 loudness + silence drops
    p_aud = subprocess.run(
        [ffmpeg, "-i", mp4_path, "-af", "ebur128=peak=true,silencedetect=noise=-35dB:d=0.3", "-f", "null", "-"],
        stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True,
    )
    m_i = re.search(r"Integrated loudness:.*?I:\s*(-?[0-9.]+)\s*LUFS", p_aud.stderr, re.S)
    m_lra = re.search(r"Loudness range:.*?LRA:\s*([0-9.]+)\s*LU", p_aud.stderr, re.S)
    m_pk = re.search(r"True peak:.*?Peak:\s*(-?[0-9.]+)\s*dBFS", p_aud.stderr, re.S)
    silences = re.findall(r"silence_duration:\s*([0-9.]+)", p_aud.stderr)

    # Extract 12-frame tiled contact sheet for visual review
    if contact_out and dur > 1.0:
        fps_sample = 12.0 / dur
        scale_w = 320 if info["width"] >= info["height"] else 216
        subprocess.run(
            [
                ffmpeg, "-y", "-v", "error", "-i", mp4_path,
                "-vf", f"fps={fps_sample:.4f},scale={scale_w}:-2,tile=4x3",
                "-frames:v", "1", contact_out,
            ],
            check=False,
        )

    return {
        **info,
        "shot_count": len(shot_durs),
        "median_shot_s": round(statistics.median(shot_durs), 2) if shot_durs else 0.0,
        "mean_shot_s": round(statistics.mean(shot_durs), 2) if shot_durs else 0.0,
        "cut_timestamps": cuts,
        "lufs": float(m_i.group(1)) if m_i else None,
        "lra": float(m_lra.group(1)) if m_lra else None,
        "true_peak_dbfs": float(m_pk.group(1)) if m_pk else None,
        "silence_drops": len(silences),
        "contact_sheet": contact_out if (contact_out and os.path.isfile(contact_out)) else None,
    }


def search_douyin_cli(keyword, sort="最多点赞", count=15):
    cmd = ["dy", "search", keyword, "--sort", sort, "--count", str(count), "--json-output"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
    raw = proc.stdout
    idx = raw.find("{")
    if idx < 0:
        raise RuntimeError(f"dy search returned no JSON. stderr={proc.stderr[:300]}")
    payload = json.loads(raw[idx:])
    data = payload.get("data") or {}
    nil_info = data.get("search_nil_info") or {}
    if nil_info.get("search_nil_type") == "verify_check" or "verify_check" in proc.stdout or "verify_check" in proc.stderr:
        print(
            "[BLOCKED] Douyin returned `verify_check` (anti-bot verification gate). "
            "Stopping immediately without retrying. Please complete verification in Douyin web/browser "
            "and refresh `dy` cookies, or pass local MP4 files via `--local-dir`.",
            file=sys.stderr,
        )
        sys.exit(2)

    records = []
    for it in data.get("data") or []:
        info = it.get("aweme_info")
        if not isinstance(info, dict):
            continue
        vid = str(info.get("aweme_id") or "")
        if not vid:
            continue
        video = info.get("video") or {}
        urls = (video.get("play_addr") or {}).get("url_list") or []
        br = video.get("bit_rate") or []
        best_url = urls[0] if urls else ""
        if br:
            br_ok = [b for b in br if isinstance(b, dict) and (b.get("play_addr") or {}).get("url_list")]
            br_ok.sort(key=lambda b: b.get("bit_rate", 0), reverse=True)
            if br_ok:
                best_url = br_ok[0]["play_addr"]["url_list"][0]
        stats = info.get("statistics") or {}
        author = info.get("author") or {}
        digg = int(stats.get("digg_count") or 0)
        share = int(stats.get("share_count") or 0)
        records.append({
            "aweme_id": vid,
            "author": author.get("nickname") or "",
            "desc": (info.get("desc") or "").replace("\n", " ").strip(),
            "likes": digg,
            "shares": share,
            "share_to_like": round(share / max(digg, 1), 3),
            "engagement_score": digg + share * 3,
            "play_url": best_url,
            "fallback_urls": urls[:3],
        })
    records.sort(key=lambda r: r["engagement_score"], reverse=True)
    return records


def download_mp4(record, out_path):
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": "https://www.douyin.com/",
    }
    for u in [record.get("play_url")] + (record.get("fallback_urls") or []):
        if not u:
            continue
        try:
            req = urllib.request.Request(u, headers=headers)
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = resp.read()
                if len(data) > 50000:
                    with open(out_path, "wb") as f:
                        f.write(data)
                    return True
        except Exception:
            continue
    return False


def update_benchmarks(track, learned_items):
    if not os.path.isfile(BENCH_PATH):
        return
    with open(BENCH_PATH, "r", encoding="utf-8") as f:
        bench = json.load(f)
    key = "track_a_creative_twist_benchmarks" if track == "creative_ad" else "track_b_alien_selling_benchmarks"
    cases = bench.setdefault(key, {}).setdefault("top_case_studies", [])
    existing_ids = {str(c.get("aweme_id")) for c in cases}
    added = 0
    for item in learned_items:
        aid = str(item.get("aweme_id") or "")
        if not aid or aid in existing_ids:
            continue
        cases.append({
            "aweme_id": aid,
            "author": item.get("author", "local_reference"),
            "desc": item.get("desc", ""),
            "likes": item.get("likes", 0),
            "shares": item.get("shares", 0),
            "duration_s": item.get("duration_s", 0),
            "shots": item.get("shot_count", 0),
            "median_shot_s": item.get("median_shot_s", 0),
            "lufs": item.get("lufs"),
            "lra": item.get("lra"),
            "learned_at": datetime.now().strftime("%Y-%m-%d"),
        })
        existing_ids.add(aid)
        added += 1
    bench["last_updated"] = datetime.now().strftime("%Y-%m-%d")
    with open(BENCH_PATH, "w", encoding="utf-8") as f:
        json.dump(bench, f, ensure_ascii=False, indent=2)
    print(f"[BENCH] Updated {BENCH_PATH} (+{added} new entries).")


def main():
    ap = argparse.ArgumentParser(description="Continuous Douyin CLI learning & FFmpeg video forensics")
    ap.add_argument("--keyword", help="Douyin search keyword via `dy search`")
    ap.add_argument("--sort", default="最多点赞", choices=["综合", "最多点赞", "最新发布"])
    ap.add_argument("--count", type=int, default=15)
    ap.add_argument("--download-top", type=int, default=3)
    ap.add_argument("--track", default="creative_ad", choices=["creative_ad", "alien_ad"])
    ap.add_argument("--local-dir", help="Analyze local MP4 files instead of searching Douyin")
    ap.add_argument("--out-dir", default="./learned_refs")
    ap.add_argument("--update-benchmarks", action="store_true")
    args = ap.parse_args()

    ffmpeg = find_ffmpeg()
    ffprobe = find_ffprobe(ffmpeg)
    if not ffmpeg or not ffprobe:
        print("[ERR] Full ffmpeg/ffprobe not found.", file=sys.stderr)
        sys.exit(1)

    os.makedirs(args.out_dir, exist_ok=True)
    learned = []

    if args.local_dir:
        mp4s = sorted(glob.glob(os.path.join(args.local_dir, "*.mp4")))
        for mp4 in mp4s:
            stem = os.path.splitext(os.path.basename(mp4))[0]
            cs = os.path.join(args.out_dir, f"{stem}_contact.png")
            fstats = analyze_video_forensics(ffmpeg, ffprobe, mp4, contact_out=cs)
            fstats["aweme_id"] = stem
            fstats["file"] = mp4
            learned.append(fstats)
            print(f"[LOCAL] {stem}: {fstats['width']}x{fstats['height']} {fstats['duration_s']}s shots={fstats['shot_count']} med={fstats['median_shot_s']}s LUFS={fstats['lufs']} LRA={fstats['lra']}")
    elif args.keyword:
        recs = search_douyin_cli(args.keyword, sort=args.sort, count=args.count)
        print(f"[DY] Found {len(recs)} results for '{args.keyword}'. Downloading top {args.download_top}...")
        for idx, r in enumerate(recs[: args.download_top], 1):
            mp4_path = os.path.join(args.out_dir, f"{idx:02d}_{r['aweme_id']}.mp4")
            if download_mp4(r, mp4_path):
                cs = os.path.join(args.out_dir, f"{idx:02d}_{r['aweme_id']}_contact.png")
                fstats = analyze_video_forensics(ffmpeg, ffprobe, mp4_path, contact_out=cs)
                merged = {**r, **fstats, "file": mp4_path}
                learned.append(merged)
                print(f"  [{idx}] {r['aweme_id']} @{r['author']} ({r['likes']} likes/{r['shares']} shares) -> {fstats['duration_s']}s shots={fstats['shot_count']} med={fstats['median_shot_s']}s LUFS={fstats['lufs']}")
                time.sleep(0.5)
    else:
        ap.error("Provide either --keyword or --local-dir")

    report_path = os.path.join(args.out_dir, "learning_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(learned, f, ensure_ascii=False, indent=2)
    print(f"[DONE] Saved forensic report -> {report_path}")

    if args.update_benchmarks and learned:
        update_benchmarks(args.track, learned)


if __name__ == "__main__":
    main()
