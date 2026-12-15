#!/usr/bin/env python3
"""
V29 High-Velocity Unified Pre-Flight Gate (`fast_preflight.py`) — runs in <0.3s!
Combines:
  1) Phase 3 Script Gate: V18 `humanizer_lint.py --strict` + V27 `rhythm_audit.py --strict`
  2) Phase 4 HappyWan Prompt Re-Roll Killer (`--prompt` mode):
     Catches the Top 4 empirical 20–40 min video re-roll traps BEFORE spending GPU time:
       - Trap A: Dialogue overload (>12 spoken turns or >135 spoken chars in a 45s act -> audio stutter / speaker swap!)
       - Trap B: Rapid consecutive ultra-short (<4 char) ping-pong turns without clear speaker cuts
       - Trap C: Literal face-color hallucination idioms ("涨红脸 / 气青了脸 / 脸色发绿" -> neon crimson/green dye on actors!)
       - Trap D: Missing zero-subtitle / rigid-body / five-finger anchors

Usage:
  python3 fast_preflight.py --script script.md --duration 90
  python3 fast_preflight.py --prompt act1_prompt.txt act2_prompt.txt --act-duration 45
"""
import argparse
import os
import re
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

COLOR_FACE_TRAPS = [
    (r"涨红(?:了)?脸|脸涨得通红|气红(?:了)?脸|红着脸|满脸通红", "模型会给演员额头涂洋红油漆！改用「眉头紧锁、青筋微起、眼神发急」"),
    (r"气青(?:了)?脸|脸色发青|铁青着脸|脸都绿了|脸色发绿", "模型会给演员脸涂绿/青色特效妆！改用「嘴角抽搐、僵住失神」"),
    (r"面如死灰|惨白如纸|脸色煞白", "模型易把肤色抽成恐怖片灰白！改用「眼神发直、喉结滚动吞口水」"),
]


def audit_happywan_prompt(path: str, act_dur: float) -> tuple[bool, list[str], list[str]]:
    txt = open(path, encoding="utf-8").read()
    fails, warns = [], []

    # Extract quoted spoken lines (“...” or "...")
    quotes = re.findall(r"[“\"]([^”\"\n]{1,120})[”\"]", txt)
    # Filter out UI screen quotes that contain WorkBuddy UI labels (heuristic: contains · or + or % or Token or Skill)
    spoken = []
    for q in quotes:
        if any(tok in q for tok in ("·", "+", "%", "Token", "Skill", "→", "08:30", "160片", "净含量")):
            continue
        spoken.append(q.strip())

    clean_chars = [len(re.sub(r"[\s，。！？、…,.!?;:：—\-（）()]", "", s)) for s in spoken]
    total_chars = sum(clean_chars)
    rate = total_chars / max(act_dur, 1.0)
    n_turns = len(spoken)

    # Trap A: Speech overload per 45s act (empirically >13 turns or >3.1 chars/s causes HappyWan audio echo/swap!)
    max_turns = max(4, int(round(act_dur * 0.29)))  # ~13 for 45s HappyWan, ~4 for 12s Seedance
    if n_turns > max_turns:
        fails.append(f"Trap-A 对话轮次过多 ({n_turns} 句 > {max_turns} 句/{act_dur:.0f}s)，极易触发视频模型抢话/串词！请合并相邻同人短句")
    if rate > 3.1:
        fails.append(f"Trap-A 单幕字速过密 ({total_chars} 字 / {act_dur:.0f}s = {rate:.2f} 字/秒 > 3.1)，极易口吃！请压至 ≤2.8 字/秒")
    elif rate > 2.75:
        warns.append(f"Trap-A 字速偏紧 ({rate:.2f} 字/秒)，建议给关键停顿再省 10–15 字")

    # Trap B: Consecutive ultra-short ping-pong turns (<5 chars back-to-back)
    short_streak = 0
    for c in clean_chars:
        if c <= 4:
            short_streak += 1
            if short_streak >= 2:
                warns.append("Trap-B 检测到连续两句 ≤4 字超短乒乓对话，易诱发模型重复回声；建议合并或加显式「切给XX停顿半秒」")
                break
        else:
            short_streak = 0

    # Trap C: Literal face-color idioms
    for pat, advice in COLOR_FACE_TRAPS:
        m = re.search(pat, txt)
        if m:
            fails.append(f"Trap-C 命中脸部变色幻觉词「{m.group(0)}」 -> {advice}")

    # Trap D: Mandatory purity & physical safety anchors
    if "无字幕" not in txt:
        warns.append("Trap-D 未显式声明「无字幕、无水印、无黑边」，可能出现烤死乱码字幕")
    if "五指" not in txt:
        warns.append("Trap-D 未显式声明「五指自然健全」，建议补充以防手部畸变")

    print(f"\n[V29 PROMPT PRE-FLIGHT] {os.path.basename(path)} ({act_dur:.0f}s)")
    print(f"  Spoken turns: {n_turns} | Total chars: {total_chars} ({rate:.2f} chars/s)")
    for w in warns:
        print(f"  [WARN] {w}")
    for fl in fails:
        print(f"  [FAIL] {fl}")
    if not fails and not warns:
        print("  [PASS] 0 re-roll traps detected — ready for first-pass HappyWan submission!")
    elif not fails:
        print("  [PASS WITH WARNINGS] Safe to submit (review warnings above).")
    return (len(fails) == 0), fails, warns


def main():
    ap = argparse.ArgumentParser(description="V29 Unified <0.3s Script + HappyWan Prompt Pre-Flight Gate")
    ap.add_argument("--script", help="Markdown script path to run BOTH V18 humanizer_lint + V27 rhythm_audit")
    ap.add_argument("--duration", type=float, default=45.0, help="Full script target duration in seconds")
    ap.add_argument("--prompt", nargs="*", default=[], help="HappyWan (45s) or Seedance (10-15s) prompt file(s) to check for re-roll traps")
    ap.add_argument("--act-duration", type=float, default=45.0, help="Duration of each video prompt segment in seconds (45 for HappyWan, 12-15 for Seedance)")
    args = ap.parse_args()

    all_ok = True
    if args.script:
        for tool in ("humanizer_lint.py", "rhythm_audit.py"):
            cmd = [sys.executable, os.path.join(SCRIPT_DIR, tool), "--strict", "--duration", str(args.duration), args.script]
            rc = subprocess.run(cmd).returncode
            if rc != 0:
                all_ok = False

    for p in args.prompt:
        ok, _, _ = audit_happywan_prompt(p, args.act_duration)
        if not ok:
            all_ok = False

    if not args.script and not args.prompt:
        ap.print_help()
        sys.exit(2)

    print("\n" + ("=" * 64))
    print(f"V29 UNIFIED PRE-FLIGHT VERDICT: {'PASS' if all_ok else 'FAIL'}")
    print("=" * 64)
    sys.exit(0 if all_ok else 2)


if __name__ == "__main__":
    main()
