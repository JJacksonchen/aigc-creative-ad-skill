#!/usr/bin/env python3
"""
Cross-platform environment & capability auto-discovery for `AIGC创意广告`.
Works seamlessly across macOS, Linux containers (E-Mate / WorkBuddy / Docker), and Windows.
Security: Checks boolean presence of API keys ONLY — NEVER reads or prints secret values!
"""
import glob
import json
import os
import platform
import shutil
import subprocess
import sys


def find_ffmpeg():
    candidates = [
        shutil.which("ffmpeg"),
        os.path.expanduser("~/.local/share/cut-motion/bin/ffmpeg"),
        "/opt/homebrew/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
        "/usr/bin/ffmpeg",
    ]
    # Check system/user Python imageio_ffmpeg installations across macOS / Linux / Windows
    try:
        import imageio_ffmpeg  # type: ignore
        candidates.insert(0, imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        pass
    for pat in (
        "~/Library/Python/*/lib/python/site-packages/imageio_ffmpeg/binaries/ffmpeg-*",
        "~/.local/lib/python*/site-packages/imageio_ffmpeg/binaries/ffmpeg-*",
        "~/.local/share/uv/tools/*/lib/python*/site-packages/imageio_ffmpeg/binaries/ffmpeg-*",
    ):
        candidates.extend(glob.glob(os.path.expanduser(pat)))

    seen = set()
    for c in candidates:
        if not c or c in seen:
            continue
        seen.add(c)
        if os.path.isfile(c) and os.access(c, os.X_OK):
            try:
                out = subprocess.check_output([c, "-encoders"], stderr=subprocess.DEVNULL, text=True, timeout=5)
                if "libx264" in out or "h264_videotoolbox" in out:
                    return c
            except Exception:
                continue
    return None


def find_ffprobe(ffmpeg_path=None):
    candidates = [
        shutil.which("ffprobe"),
        os.path.join(os.path.dirname(ffmpeg_path), "ffprobe") if ffmpeg_path else None,
        os.path.expanduser("~/.local/share/cut-motion/bin/ffprobe"),
        "/opt/homebrew/bin/ffprobe",
        "/usr/local/bin/ffprobe",
        "/usr/bin/ffprobe",
    ]
    for c in candidates:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def find_zh_font():
    """Return an existing CJK TTF/TTC/OTF font file path across macOS, Linux, and Windows."""
    candidates = []
    # macOS modern MobileAsset PingFang + standard system CJK fonts
    candidates.extend(
        sorted(glob.glob("/System/Library/AssetsV2/com_apple_MobileAsset_Font*/*.asset/AssetData/PingFang.ttc"))
    )
    candidates.extend([
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/Library/Fonts/Arial Unicode.ttf",
        # Linux (Ubuntu / Debian / CentOS / Alpine / Docker)
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/arphic/uming.ttc",
        "/usr/share/fonts/opentype/adobe-source-han-sans/SourceHanSansCN-Bold.otf",
        # Windows
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    ])
    # Also scan user font dirs & glob common Linux Noto paths
    candidates.extend(sorted(glob.glob("/usr/share/fonts/**/*CJK*.tt*", recursive=True)))
    candidates.extend(sorted(glob.glob("/usr/share/fonts/**/*SourceHan*.*", recursive=True)))
    candidates.extend(sorted(glob.glob(os.path.expanduser("~/.local/share/fonts/**/*.[ot]t*"), recursive=True)))

    for p in candidates:
        if p and os.path.isfile(p):
            return p
    return None


def find_zh_font_name(font_path=None):
    """Return a clean ASS Fontname matching the discovered platform font."""
    p = (font_path or find_zh_font() or "").lower()
    if "pingfang" in p:
        return "PingFang SC"
    if "hiragino" in p:
        return "Hiragino Sans GB"
    if "stheiti" in p:
        return "Heiti SC"
    if "noto" in p:
        return "Noto Sans CJK SC"
    if "sourcehan" in p:
        return "Source Han Sans CN"
    if "zenhei" in p:
        return "WenQuanYi Zen Hei"
    if "microhei" in p:
        return "WenQuanYi Micro Hei"
    if "msyh" in p:
        return "Microsoft YaHei"
    if "simhei" in p:
        return "SimHei"
    sys_name = platform.system()
    if sys_name == "Darwin":
        return "PingFang SC"
    if sys_name == "Windows":
        return "Microsoft YaHei"
    return "Noto Sans CJK SC"


def load_pil_zh_font(size: int, weight: str = "regular"):
    """Cross-platform Pillow font loader with PingFang weight index support + safe fallback."""
    from PIL import ImageFont  # local import so check_env works even if Pillow missing
    p = find_zh_font()
    if p and os.path.isfile(p):
        if p.lower().endswith("pingfang.ttc"):
            idx = {"regular": 3, "medium": 7, "semibold": 11, "bold": 11}.get(weight, 3)
            try:
                return ImageFont.truetype(p, size, index=idx)
            except Exception:
                pass
        try:
            return ImageFont.truetype(p, size, index=0)
        except Exception:
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def detect_douyin_clis():
    found = {}
    for name in ("dy", "douyin-dl", "douyin-dl-cli", "yt-dlp"):
        p = shutil.which(name)
        if p:
            found[name] = p
    return found


def has_pkg(mod_name: str) -> bool:
    try:
        __import__(mod_name)
        return True
    except Exception:
        return False


def main():
    ffmpeg = find_ffmpeg()
    ffprobe = find_ffprobe(ffmpeg)
    zh_font = find_zh_font()
    zh_font_name = find_zh_font_name(zh_font)
    dy_clis = detect_douyin_clis()

    has_hw_vt = False
    if ffmpeg:
        try:
            enc = subprocess.check_output([ffmpeg, "-hide_banner", "-encoders"], stderr=subprocess.DEVNULL, text=True, timeout=5)
            has_hw_vt = "h264_videotoolbox" in enc
        except Exception:
            pass

    has_happywan_key = bool(os.environ.get("HAPPYWAN_API_KEY") or os.environ.get("DASHSCOPE_API_KEY"))
    has_seedance_key = bool(os.environ.get("ARK_API_KEY") or os.environ.get("SEEDANCE_API_KEY"))
    has_pil = has_pkg("PIL")
    has_numpy = has_pkg("numpy")

    video_engines = []
    if has_happywan_key:
        video_engines.append("happywan-prime (default 720P, up to 45s/act)")
    if has_seedance_key:
        video_engines.append("seedance (default 720P, 10-15s/segment)")
    if not video_engines:
        video_engines.append("host-agent native video tool OR Phase 3 Storyboard + Prompt Pack handoff")

    report = {
        "os": f"{platform.system()} {platform.machine()}",
        "python": sys.version.split()[0],
        "ffmpeg": ffmpeg,
        "ffprobe": ffprobe,
        "hw_h264_videotoolbox": has_hw_vt,
        "zh_font_path": zh_font,
        "zh_font_name": zh_font_name,
        "python_deps": {"pillow": has_pil, "numpy": has_numpy},
        "video_api_keys_configured": {
            "happywan_or_dashscope": has_happywan_key,
            "seedance_or_ark": has_seedance_key,
        },
        "recommended_video_engines": video_engines,
        "trend_research_fallback": {
            "tier_1_preferred": "Host Agent connected RedFox MCP/external connector (if available)",
            "tier_2_personal_douyin_cli": dy_clis if dy_clis else "Not installed (optional: install dy / douyin-dl)",
            "tier_3_builtin": "Bundled transcribed viral vaults (references/v24, v25, v27) + Host Web Search",
        },
        "ready_for_storyboard_and_post": bool(ffmpeg and has_pil and has_numpy),
        "default_video_model": "happywan-prime",
        "default_video_resolution": "720P",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["ready_for_storyboard_and_post"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
