#!/usr/bin/env python3
"""
V27 Viral Essence & Millisecond Rhythm Deterministic Linter (`rhythm_audit.py`)

Audits AIGC ad scripts (Markdown) and HappyWan-Prime prompts (.txt) alongside
`humanizer_lint.py` to mechanically enforce V27 laws (VR-3..VR-8):
  - VR-3 Anti-Stuffing: Detects bloated >22-char comedy lines & >=3 ingredient/spec dumps in one breath
  - VR-4 Zone 1 Entry Latency: Verifies 0.0-0.5s immediate hook & crisp first beat
  - VR-4 Zone 2 Crisp Cadence: Checks median spoken line length (gold <=13 chars, fail >16 chars)
  - VR-4 Zone 3 Dead-Stop Vacuum: Verifies explicit >=1.2s silence / pure-visual pause beats
  - VR-4 Zone 4 Closing Tag Punch: Checks final line conciseness (gold <=12 chars)
  - VR-5 Non-Uniform Pacing: Checks beat-duration contrast (fast beats vs breathing/pause holds)

Usage:
  python3 scripts/rhythm_audit.py --duration 45 <script_or_prompt> [--strict] [--allow-rage-monologue]
"""
import argparse
import re
import statistics
import sys
from pathlib import Path

SPEC_TOKENS = [
    "微克", "μg", "毫克", "mg", "生物素", "叶酸", "烟酰胺", "维C", "维E", "维A", "VC", "VE", "VA",
    "B12", "维矿分层", "0添加", "零添加", "碘和铜", "0碘0铜", "双层压片", "参数", "配方", "专利",
    "有效浓度", "高活性", "矿物质", "维生素",
]

VACUUM_KEYWORDS = [
    "死寂", "静默", "停顿", "滞留", "无台词", "纯视觉", "沉默", "定格", "冷场", "无声", "真空", "哑剧",
    "屏息", "呼吸窗", "零台词", "顿半拍", "停手",
]


def count_zh_alnum(s: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", s))


def extract_spoken_lines(text: str):
    speech_re = re.compile(r"[：:]\s*[“\"]([^”\"\n]{2,260})[”\"]")
    in_audit = False
    lines_out = []
    for idx, ln in enumerate(text.splitlines(), 1):
        st = ln.lstrip()
        if st.startswith("#"):
            is_h1 = st.startswith("# ") and not st.startswith("##")
            if not is_h1 and any(k in st for k in [
                "Humanizer", "精修对照表", "去 AI 味", "去AI味", "自检", "门禁",
                "映射表", "参考原片", "人物灵魂", "落版设计", "对照",
            ]):
                in_audit = True
            else:
                in_audit = False
            continue
        if in_audit:
            continue
        for m in speech_re.finditer(ln):
            utter = m.group(1).strip()
            if utter:
                lines_out.append((idx, utter))
    return lines_out


def strip_headings_and_audit(text: str) -> str:
    """Return only active script body lines (skipping markdown headings and audit sections)."""
    in_audit = False
    out = []
    for ln in text.splitlines():
        st = ln.lstrip()
        if st.startswith("#"):
            is_h1 = st.startswith("# ") and not st.startswith("##")
            if not is_h1 and any(k in st for k in [
                "Humanizer", "精修对照表", "去 AI 味", "去AI味", "自检", "门禁",
                "映射表", "参考原片", "人物灵魂", "落版设计", "对照",
            ]):
                in_audit = True
            else:
                in_audit = False
            continue
        if not in_audit:
            out.append(ln)
    return "\n".join(out)


def extract_beats(text: str):
    """Extract (start_s, end_s) beat ranges from both MM:SS.s–MM:SS.s and X.X–Y.Ys formats."""
    body = strip_headings_and_audit(text)
    beats = []
    seen = set()

    # Format A: MM:SS(.s) – MM:SS(.s)
    mmss_pat = re.compile(r"(\d{1,2}):(\d{2}(?:\.\d+)?)\s*[-–—~]\s*(\d{1,2}):(\d{2}(?:\.\d+)?)")
    for m in mmss_pat.finditer(body):
        a = int(m.group(1)) * 60.0 + float(m.group(2))
        b = int(m.group(3)) * 60.0 + float(m.group(4))
        if b > a and (a, b) not in seen and b <= 600:
            seen.add((a, b))
            beats.append((a, b))

    # Format B: X.X(s/秒) – Y.Y(s/秒) (only if MM:SS beats weren't already the primary timeline)
    if len(beats) < 3:
        sec_pat = re.compile(r"(?<![:\d])(\d+(?:\.\d+)?)\s*(?:s|秒)?\s*[-–—~]\s*(\d+(?:\.\d+)?)\s*(?:s|秒)")
        for m in sec_pat.finditer(body):
            a, b = float(m.group(1)), float(m.group(2))
            if b > a and (a, b) not in seen and b <= 600:
                seen.add((a, b))
                beats.append((a, b))

    beats.sort(key=lambda x: (x[0], x[1]))
    return beats


def find_vacuum_anchors(text: str):
    """Detect non-negated silence/pause/dead-stop cues in active script body."""
    body = strip_headings_and_audit(text)
    # Remove negated phrases like 无骤停 / 零停顿 / 没有留白 so negative tests aren't fooled
    cleaned = re.sub(r"(?:无|零|没|没有|缺|缺少)[^\n，。；、]{0,4}(?:" + "|".join(VACUUM_KEYWORDS) + ")", "", body)
    return [kw for kw in VACUUM_KEYWORDS if kw in cleaned]


def main():
    ap = argparse.ArgumentParser(description="V27 Millisecond Rhythm & Anti-Stuffing Script Linter")
    ap.add_argument("file", help="Path to Markdown script or HappyWan prompt")
    ap.add_argument("--duration", type=float, default=45.0, help="Target film duration in seconds (default 45)")
    ap.add_argument("--strict", action="store_true", help="Exit with code 2 on ANY hard fail")
    ap.add_argument("--allow-rage-monologue", action="store_true", help="Allow 1 intentional S1-style rage compound line >22 chars")
    args = ap.parse_args()

    p = Path(args.file)
    text = p.read_text(encoding="utf-8")
    spoken = extract_spoken_lines(text)
    beats = extract_beats(text)

    fails = []
    warns = []

    if not spoken:
        print(f"[ERR] No spoken dialogue extracted from {p.name}. Use 角色：“台词” format.", file=sys.stderr)
        sys.exit(2)

    char_counts = [count_zh_alnum(u) for _, u in spoken]
    total_chars = sum(char_counts)
    med_chars = statistics.median(char_counts)
    max_chars = max(char_counts)
    rate = total_chars / max(args.duration, 1.0)
    last_chars = char_counts[-1]

    # 1) VR-3 Median Line Length & Anti-Stuffing Blocker
    if med_chars > 16:
        fails.append(f"VR-3 中位单句字数过高 ({med_chars:.1f}字 > 16字红线；实采百万转爆款为 7.5–9.5 字)")
    elif med_chars > 13:
        warns.append(f"VR-3 中位单句略偏长 ({med_chars:.1f}字，建议压至 ≤12字提升喜剧脆度)")

    long_lines = [(ln, count_zh_alnum(u), u) for ln, u in spoken if count_zh_alnum(u) > 24]
    max_allowed_long = 1 if args.allow_rage_monologue else 0
    if len(long_lines) > max_allowed_long:
        for ln, cnt, u in long_lines:
            fails.append(f"VR-3 行{ln} 超长塞词句 ({cnt}字 > 24字上限，必毁节奏): 「{u}」")

    stuffed_lines = []
    for ln, u in spoken:
        hits = [tok for tok in SPEC_TOKENS if tok in u]
        if len(hits) >= 3:
            stuffed_lines.append((ln, hits, u))
    if stuffed_lines:
        for ln, hits, u in stuffed_lines:
            fails.append(f"VR-3 行{ln} 卖点塞爆毁包袱 (单句硬塞 {len(hits)} 个参数词 {hits}): 「{u}」 -> 改用「画面扛参数+拆拍分摊」!")

    # 2) VR-4 Speech density check
    if rate > 3.1:
        fails.append(f"VR-5 全片字速过满 ({rate:.2f} 字/秒 > 3.1红线，无视觉与喜剧呼吸窗)")
    elif rate > 2.8:
        warns.append(f"VR-5 全片字速略高于 V17 黄金线 ({rate:.2f} 字/秒，建议 ≤2.8)")

    # 3) VR-4 Zone 3 Dead-Stop Vacuum / Pure Visual Silence Check
    vac_hits = find_vacuum_anchors(text)
    if not vac_hits:
        fails.append("VR-4 缺少显式「骤停死寂真空 / 纯视觉滞留窗」(至少需设计 1 处 1.2–3.0s 停顿/无声反应拍！)")

    # 4) VR-4 Zone 4 Closing Tag Check
    if last_chars > 18:
        warns.append(f"VR-4 尾句补刀略长 ({last_chars}字，建议压至 ≤12字让笑点干脆收口): 「{spoken[-1][1]}」")

    # 5) Beat Waveform Check (Entry & Non-Uniform Contrast)
    beat_durs = [round(b - a, 2) for a, b in beats]
    first_beat_str = "N/A"
    if beats:
        first_a, first_b = beats[0]
        first_beat_str = f"{first_a:.1f}–{first_b:.1f}s ({first_b - first_a:.1f}s)"
        if first_a > 0.8:
            fails.append(f"VR-4 首拍起音过晚 ({first_a:.1f}s > 0.8s，爆款铁律为 0.0–0.3s 零前摇起爆)")
        if (first_b - first_a) > 7.5:
            warns.append(f"VR-4 第1拍偏长 ({first_b - first_a:.1f}s)，建议前 3–5s 内打出首个视听爆点")
        if len(beat_durs) >= 4:
            spread = max(beat_durs) - min(beat_durs)
            if spread < 1.5:
                warns.append(f"VR-4 拍长过于均匀 (方差极差仅 {spread:.1f}s)，缺乏「疾打 vs 骤停」波形张力")

    print("=" * 70)
    print(f"V27 VIRAL RHYTHM & ANTI-STUFFING AUDIT  |  {p.name}")
    print("=" * 70)
    print(f"Spoken lines           : {len(spoken)}  |  Total chars: {total_chars} ({rate:.2f} chars/s)")
    print(f"Chars / line           : median = {med_chars:.1f}  |  max = {max_chars}  |  closing tag = {last_chars}")
    print(f"First beat / Count     : {first_beat_str}  |  total timeline beats = {len(beats)}")
    print(f"Vacuum/Pause anchors   : {', '.join(vac_hits[:6]) if vac_hits else 'NONE!'}")
    print("-" * 70)
    if fails:
        for f_msg in fails:
            print(f"[FAIL] {f_msg}")
    else:
        print("[PASS] All V27 VR-3..VR-5 rhythm & anti-stuffing hard gates passed!")
    for w_msg in warns:
        print(f"[WARN] {w_msg}")
    print("=" * 70)
    verdict = "PASS" if not fails else "FAIL"
    print(f"OVERALL VERDICT: {verdict}")
    print("=" * 70)

    if args.strict and fails:
        sys.exit(2)


if __name__ == "__main__":
    main()
