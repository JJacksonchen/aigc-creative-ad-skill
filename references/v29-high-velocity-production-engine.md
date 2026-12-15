# V29 全链路极速提效生产引擎（`High-Velocity Production Engine · HV-01..06`）

> **核心目标**：在不牺牲一丝 V28 首遍高精真品锁、V27 爆款精髓节奏与 V21 显微质检底线的前提下，消除全流程 **7 大串行阻塞与返工黑洞**，将单条成片全链路耗时砍半以上（Phase 2 `8–12m → 2m`，Phase 3 `12–15m → 3–5m`，Phase 4 后期与质检 `15m → <1.5m`，且将 20–40m 视频重抽率压降至趋近 0%！）

---

## 一、六大极速工程铁律（`HV-01..06` · 默认全开！）

### `HV-01`｜Phase 2「真片库秒提 + 并行实采」混合提案律（省 `6–8 分钟`）
- **禁止串行逐条翻找与逐条轮询转写**！
- 生成 `5–10` 个创意方向时，采用 **「50% 库内已转写高转赞真片秒配（`v24` / `v25` / `v27` / `v8` 现成毫秒逐字稿与实采链接，0 秒等待！）+ 50% 目标题材热点并行实采」**：
  - 实时新采时，在 **同一轮并发拉起 `3–4` 条 `douyin_transcript`**，严禁一条条串行等结果！
  - 一旦新转写出高转赞可用原片，直接记住其链接与核心机关，杜绝重复搜索和过期链接反复重试。

### `HV-02`｜Phase 3「三轮并发收口」故事板快车道（省 `8–10 分钟`）
- 严禁在 Phase 3 拆出 10+ 轮零散串行工具调用！严格按 **3 个高密度并发回合** 收口：
  1. **回合 1（脚本 × 统一预检 × 资产并发）**：写完定稿脚本 → 运行 **`scripts/fast_preflight.py --script <脚本> --duration <秒>`**（`<0.3s` 一次跑完 V18 + V27 双检！）→ **同一轮并发**执行 `scripts/product_pack_prep.py`（1080P 无损双锚包）与所有人物/场景 宿主支持的生图工具！
  2. **回合 2（核心分镜并发）**：并发拉起 **`4` 张核心拍点关键帧**（`45s` 短片严格 4 张，`90s` 短片 4–6 张封顶，严禁无谓生成 8–12 张！）；
  3. **回合 3（1080P 故事板渲染与单图验收）**：用 **`scripts/render_storyboard.py --width 1080`** 渲染移动端原生 `1080px` 宽 4A 故事板 PNG，一次目检交付等确认！

### `HV-03`｜Phase 4「零返工前置熔断闸」（`scripts/fast_preflight.py --prompt` · 省 **`20–40 分钟`** 最大黑洞！）
- **血泪实证**：单次 45s 视频重抽动辄耗时 **20–40 分钟**！90% 的返工来自两类低级提示词陷阱：
  1. **Trap A/B（音频口吃与抢话串词）**：单幕 45s 塞进 `>12` 句对话或连续出现 `≤4` 字超短乒乓对白（如「啥奖金？」「你内推谁了？」），极易让视频模型复读回声或换错声线！**铁律：每幕 45s 严格控制 `≤12` 个交替回合、`≤2.8 字/秒`，相邻同人短句合并成完整一句，每句明确写“切给XX说”！**
  2. **Trap C（脸部变色幻觉词）**：严禁写字面颜色成语（`涨红脸 / 气红了脸 / 气青了脸 / 脸都绿了`）！模型会字面给演员额头刷上洋红或绿油漆！**统一改用物理神态词（`眉头紧锁、青筋微起、嘴角抽搐、喉结滚动`）**！
- **硬闸**：调用 `happywan_gen.py` 前必须先跑 **`scripts/fast_preflight.py --prompt act1.txt act2.txt --act-duration 45`**（`<0.2s` 零成本排雷）！

### `HV-04`｜`happywan_gen.py`「并发多线程传图 + 智能分层无损」（省 `30–60 秒` & 零盲等）
- 升级后的 `scripts/happywan_gen.py` 内置：
  - `ThreadPoolExecutor` **5 路并发 OSS 上传**；
  - **智能分层无损（`--lossless-refs`）**：`.png` 产品/UI 锚点走纯无损 PNG，`.jpg` 自然人物/场景实拍走 `4:4:4 q96 JPEG`（上传体积直降 60%、字迹精度零损失）；
  - 多幕短片（`2–5 × 45s`）全部 **同一轮并行提交**，并自带 2 分钟进度心跳与 50 分钟超时保护。

### `HV-05`｜`qc_audit.py --bundle-audio --zoom-ts`「一令全检并发核爆」（`90s → 8s`，**10× 提速！**）
- 彻底废弃以前「先跑 `qc_audit` 40 秒 → 再手写 shell 切 WAV → 再手写循环抽 1080P 帧 → 再写脚本算 50ms 语音包络」的 4 轮折腾！
- 升级后的 **`scripts/qc_audit.py`** 内部全并发执行：
  - 黑帧/冻结帧扫描 + 响度扫描 + 6 线程 12 格概览 + **单次 FFmpeg 直出整个 3fps 动作条**（取代 24 次冷启动！）+ `--bundle-audio` 自动同步导出 15s 审听 WAV 与 `qc_vocal_envelope.json` 50ms 台词时间轴 + `--zoom-ts` 自动输出 1080P 关键帧与 400% 验字裁片——**一条命令 `~8–12 秒` 搞定全部质检材料**！

### `HV-06`｜`scripts/fast_master.py`「一令 25 秒广播级成片引擎」（`10 分钟 → ~25 秒`，**20× 提速！**）
- **永久禁止**再为每条片子从零手写 200 行 `build_master.py`，**永久禁止**在 FFmpeg 中串联 24 路 PNG 字幕 overlay 或用 `-loop 1` 无界循环大图，**永久禁止**在 Python 管道搬运 13GB 无压缩 RGB 帧来烧字幕！
- 统一调用 **`scripts/fast_master.py --spec master_spec.json`**：
  - 原生烧录 V23 **零黑盒定制 ASS 字幕**（`PingFang SC` Semibold、分角色配色、细腻描边投影、`BorderStyle=1` 0 黑框，比 PNG 贴图快 20 倍！）；
  - 静态/渐入片尾叠加使用 `eof_action=repeat` 仅解码单帧，零卡死；
- **硬编码 2-pass `loudnorm (-14.0 LUFS)` + `aresample=48000` + `alimiter=limit=0.72:level=disabled`**（永久杜绝 `TP > -1.0 dBTP` 返工！）+ 尾音平滑淡出；
  - 自动对齐输入分辨率（默认 `720P`，支持 `1080P`）+ Apple Silicon 自动启用 `h264_videotoolbox` / Linux&Windows 自动切换 `libx264` + **`split=2` 同步直出高清母版 + `<25MB` 移动端分享版**，90s 竖版成片全程仅 **`~20–30 秒`**！

---

## 二、V29 极速标准命令流（直接抄作业！）

```bash
# Phase 3（<0.3s 一次过 V18 + V27 双检）
python3 scripts/fast_preflight.py --script script.md --duration 90

# Phase 4 提交前（<0.2s 拦杀口吃/串词/涨红脸等 20-40min 重抽地雷）
python3 scripts/fast_preflight.py --prompt prompts/act1.txt prompts/act2.txt --act-duration 45

# Phase 4 回片后（~10s 一令出齐 3fps 显微条 + 400% 验字 + 15s WAV + 50ms 台词包络！）
python3 scripts/qc_audit.py --video raw/act1_45s.mp4 --out-dir qc/act1 \
  --action-fps 3 --action-windows "18.5-31.5:product,31.5-44.5:reveal" \
  --bundle-audio --zoom-ts "23.0,38.0"

# Phase 4 终剪出片（~25s 一令同步直出 1080P 母版 + <25MB 分享版，自带 48kHz 广播级响度零告警！）
python3 scripts/fast_master.py --spec work/master_spec.json
```
