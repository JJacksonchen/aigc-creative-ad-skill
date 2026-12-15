#!/usr/bin/env python3
"""
V18 Humanizer Deterministic Script & Dialogue AI-Smell Linter (`humanizer_lint.py`)

Scans Chinese/bilingual AIGC ad scripts (Markdown, plain text, HappyWan prompts,
or .srt/.ass subtitle files) to catch residual AI-writing tells (blader/humanizer
24 patterns × humanizer-zh × V18 HM-01..12 spoken dialogue rules) and V17
breathing-density violations before Stage 1 delivery or Stage 2 video rendering.

Usage:
  python3 scripts/humanizer_lint.py <script_or_prompt_or_srt> [--duration 135] [--strict]
"""

import argparse
import re
import sys
from pathlib import Path
from typing import List, Tuple

# HM-01: Negative parallelism shells ("不是X，而是Y", "是X，不是Y", "不仅...更...")
NEG_PARALLEL_PATTERNS = [
    ("HM-01 二分对照(不是…而是/是…)", re.compile(r"不是[^，。！？\n]{1,18}[，,]?(?:而)?是")),
    ("HM-01 二分对照(是…不是…)", re.compile(r"是[^，。！？\n]{2,18}[，,]?不是")),
    ("HM-01 二分对照(哪叫…是…)", re.compile(r"哪叫[^，。！？\n]{1,12}[，,]?是")),
    ("HM-01 二分对照(不仅…而且/更…)", re.compile(r"不仅(?:仅)?[^，。！？\n]{1,18}[，,]?(?:而且|更|还)")),
    ("HM-01 二分对照(与其…不如…)", re.compile(r"与其[^，。！？\n]{1,18}[，,]?不如")),
]

# HM-02: Rule-of-three & symmetric couplets
SYMMETRY_PATTERNS = [
    ("HM-02 对仗金句(少X少Y)", re.compile(r"少[^，。！？\n]{2,8}[，,]\s*少[^，。！？\n]{2,8}")),
    ("HM-02 对仗金句(多X多Y)", re.compile(r"多[^，。！？\n]{2,8}[，,]\s*多[^，。！？\n]{2,8}")),
    ("HM-02 排比句式(负责×重复)", re.compile(r"负责[^，。！？\n]{1,10}.*负责[^，。！？\n]{1,10}")),
]

# HM-04 / HM-10: Overused AI buzzwords, translationese & stiff spoken connectors
AI_VOCAB_TERMS = [
    "赋能", "底层逻辑", "本质上", "值得注意的是", "不可否认", "总而言之",
    "换句话说", "不仅如此", "由此可见", "某种意义上", "从某种角度",
    "恰恰", "堪称", "赋予", "重塑", "全方位", "无缝衔接", "深刻揭示",
    "免死金牌", "仪式感", "透支", "但是记住", "但记住", "首先", "其次",
    "然而", "格局", "终极答案", "真正重要的是", "这或许就是",
]

# HM-12: Forced cringe internet slang guardrail
CRINGE_SLANG_TERMS = [
    "咱就是说", "绝绝子", "家人们谁懂", "宝子们", "栓Q", "拿捏了", "爱你老己", "YYDS",
]


def extract_dialogue_segments(text: str, ext: str) -> List[Tuple[int, str]]:
    """Extract ONLY actual spoken dialogue lines with 1-based line numbers."""
    segs: List[Tuple[int, str]] = []
    lines = text.splitlines()

    if ext == ".srt":
        for idx, ln in enumerate(lines, 1):
            s = ln.strip()
            if not s or s.isdigit() or "-->" in s:
                continue
            segs.append((idx, s))
        return segs

    if ext == ".ass":
        for idx, ln in enumerate(lines, 1):
            if ln.startswith("Dialogue:"):
                parts = ln.split(",", 9)
                if len(parts) >= 10:
                    clean = re.sub(r"\{[^}]*\}", "", parts[9]).strip()
                    if clean:
                        segs.append((idx, clean))
        return segs

    # Markdown scripts / HappyWan prompts:
    # Only scan spoken utterances (colon-introduced speech like 角色：“...” or 喊：“...”),
    # and stop before any Humanizer Before->After audit section to avoid double-counting!
    speech_re = re.compile(r"[：:]\s*[“\"]([^”\"\n]{2,220})[”\"]")
    in_audit_section = False
    for idx, ln in enumerate(lines, 1):
        stripped = ln.lstrip()
        if stripped.startswith("#"):
            is_h1 = stripped.startswith("# ") and not stripped.startswith("##")
            if not is_h1 and any(k in stripped for k in ["Humanizer", "精修对照表", "去 AI 味", "去AI味", "自检摘要", "门禁", "映射表", "参考原片", "人物灵魂"]):
                in_audit_section = True
            else:
                in_audit_section = False
            continue
        if in_audit_section:
            continue

        # If this is a Markdown storyboard table row, inspect ONLY cells that look like dialogue (contain speaker: “...”)
        target_str = ln
        if stripped.startswith("|") and ln.count("|") >= 4:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            # Keep cells containing spoken quotes introduced by colon (e.g. **老马**：“...”)
            target_str = " ".join(c for c in cells if speech_re.search(c))
            if not target_str:
                continue

        for m in speech_re.finditer(target_str):
            snippet = m.group(1).strip()
            if any(k in snippet for k in ["http", ".mp4", ".png", "42g", "1080P", "普通食品（压片糖果）"]):
                continue
            pure_zh = re.findall(r"[\u4e00-\u9fff]", snippet)
            if len(pure_zh) <= 2 and any(sfx in snippet for sfx in ["啪", "咚", "叮", "咔", "滋", "咕", "嗒", "嘀", "笃", "哗"]):
                continue
            segs.append((idx, snippet))
    return segs


def lint_segments(segs: List[Tuple[int, str]], duration: float = 0.0):
    findings = {
        "HM-01": [],
        "HM-02": [],
        "HM-03": [],
        "HM-04/10": [],
        "HM-12": [],
    }
    full_joined = " ".join(s for _, s in segs)

    # Global check for repeated "负责" across separate lines (Rule of Three spread across lines)
    fuze_lines = [(ln, s) for ln, s in segs if "负责" in s]
    if len(fuze_lines) >= 2:
        findings["HM-02"].append((
            fuze_lines[0][0],
            f"跨句三连/对称排比('负责'出现 {len(fuze_lines)} 次)",
            " / ".join(s for _, s in fuze_lines[:3]),
        ))

    # Global check for consecutive identical-length sentences (robotic cadence)
    zh_counts = []
    for ln, s in segs:
        zh_n = len(re.findall(r"[\u4e00-\u9fff0-9A-Za-z]", s))
        zh_counts.append((ln, zh_n, s))

        # HM-01 Negative parallelisms
        for label, pat in NEG_PARALLEL_PATTERNS:
            if pat.search(s):
                findings["HM-01"].append((ln, label, s))

        # HM-02 Inline symmetry
        for label, pat in SYMMETRY_PATTERNS:
            if pat.search(s):
                findings["HM-02"].append((ln, label, s))

        # HM-03 Em-dash inside dialogue
        if "——" in s or "--" in s:
            findings["HM-03"].append((ln, "HM-03 台词内禁用破折号(——)", s))

        # HM-04/10 AI buzzwords & formal connectors
        for term in AI_VOCAB_TERMS:
            if term in s:
                findings["HM-04/10"].append((ln, f"HM-04/10 AI书面词/连接词('{term}')", s))

        # HM-12 Forced cringe slang
        for term in CRINGE_SLANG_TERMS:
            if term in s:
                findings["HM-12"].append((ln, f"HM-12 伪人味油腻网梗('{term}')", s))

    total_chars = sum(n for _, n, _ in zh_counts)
    return findings, total_chars, len(segs)


def main():
    ap = argparse.ArgumentParser(description="V18 Humanizer Script/Dialogue De-AI Linter")
    ap.add_argument("path", help="Path to script (.md/.txt), HappyWan prompt, or subtitle (.srt/.ass)")
    ap.add_argument("--duration", type=float, default=0.0, help="Total film duration in seconds (enables V17 <=2.8 chars/s check)")
    ap.add_argument("--strict", action="store_true", help="Exit with code 1 if any hard redline fails")
    args = ap.parse_args()

    p = Path(args.path)
    if not p.exists():
        print(f"ERROR: File not found: {p}", file=sys.stderr)
        sys.exit(2)

    text = p.read_text(encoding="utf-8")
    segs = extract_dialogue_segments(text, p.suffix.lower())
    findings, total_chars, n_lines = lint_segments(segs, args.duration)

    print("=" * 68)
    print(f"V18 HUMANIZER DE-AI LINT REPORT  |  {p.name}")
    print("=" * 68)
    print(f"Extracted spoken lines : {n_lines}")
    print(f"Total spoken chars     : {total_chars}")
    if args.duration > 0:
        cps = total_chars / args.duration
        brd_status = "PASS (V17 gold <=2.8)" if cps <= 2.8 else "FAIL (>2.8 chars/s — too rushed!)"
        print(f"Full-film speech rate  : {cps:.2f} chars/s  ->  {brd_status}")

    hard_fails = 0
    # Hard limits: HM-03 == 0, HM-01 <= 1, HM-02 == 0, HM-04/10 == 0, HM-12 == 0
    rules = [
        ("HM-01", "二分对照壳(<=1)", 1),
        ("HM-02", "三连排比/对仗金句(0)", 0),
        ("HM-03", "台词破折号(0)", 0),
        ("HM-04/10", "AI书面虚词/机械垫步(0)", 0),
        ("HM-12", "油腻伪人味网梗(0)", 0),
    ]
    print("-" * 68)
    for code, desc, limit in rules:
        hits = findings[code]
        ok = len(hits) <= limit
        tag = "PASS" if ok else "FAIL"
        if not ok:
            hard_fails += 1
        print(f"[{tag}] {code:8s} {desc:22s} | hits = {len(hits)}")
        for ln, label, snippet in hits:
            print(f"       L{ln:<4d} {label}: 「{snippet}」")

    if args.duration > 0 and (total_chars / args.duration) > 2.8:
        hard_fails += 1

    print("=" * 68)
    if hard_fails == 0:
        print("OVERALL VERDICT: PASS — Ready for V18 Pass-2 aloud review & delivery!")
    else:
        print(f"OVERALL VERDICT: FAIL ({hard_fails} redline group(s) violated — run V18 Humanizer surgery!)")
    print("=" * 68)

    if args.strict and hard_fails > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
