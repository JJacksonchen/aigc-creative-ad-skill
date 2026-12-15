# AIGC创意广告 (`aigc-creative-ad-skill`)

[![License: MIT](https://img.shields.io/badge/License-MIT-00B87C.svg)](./LICENSE)
[![Video Default](https://img.shields.io/badge/Video_Default-HappyWan--Prime_720P-1B283C.svg)](#视频生成引擎)
[![Cross Agent](https://img.shields.io/badge/Agents-E--Mate_%7C_WorkBuddy_%7C_Claude_Code_%7C_Codex-0E7CBA.svg)](#快速安装)

跨平台、跨 Agent 通用的端到端 **AIGC 创意广告与叙事短片导演 Skill**，开箱适配 **E-Mate、WorkBuddy、Claude Code、Codex、Antigravity** 等主流 Agent 宿主——**零内置凭据、跨平台（macOS / Linux / Windows）、低延迟高保真**。

---

## 核心亮点

- **🔥 V30 商业转化双闸（`VP-01..05` · `v1.0.2` 新增）**：
  - **真实核心受众铁锁 + 开头 0–5s 宽口漏斗（`VP-01 / VP-02`）**：一票否决性别/年龄/身份受众错位（如女性专属品严禁男性视角）；同时在真受众边界内要求开头 `0–5s` 瞄准覆盖率 `≥70%` 的最大公约数高频日常瞬间，绝不拿极小众矛盾堵死开场流量池；
  - **真实使用场景痛点对齐 + 卖点 100% 肉眼可视化（`VP-03 / VP-04 / VP-05`）**：痛点紧扣「触发→产品/服务真实使用→长期复查/复购」现场，每条一级主卖点必须对应「关声 1 秒看懂」的物理对比/实体隐喻/真实使用画面（严禁只靠嘴念或抽象光球糊弄），定稿脚本强制附《V30 人群宽度 × 场景痛点 × 卖点可视化自检矩阵》。
- **四阶段客户门禁闭环（零盲抽返工）**：
  1. **Phase 1 开案建档**：确认品牌/产品、卖点利益点、实物图、目标时长/画幅，并提供可勾选的题材风格菜单；
  2. **Phase 2 核心卖点/利益点拆解 × 5–10 个创意方向「双项联合确认」**：同一回合最前面先交付结构化 **《核心卖点与利益点拆解确认表》**（一级主卖点+肉眼铁证 / 用户利益点与优惠钩子 / 视觉承载次级参数 / V19 策略建议 / 合规读音红线），再紧接 **5–10 个创意方向**（每条显式映射 **💎 承接卖点/利益点** + **🎯 给谁看（精准目标人群画像）** + **可点击参考原片链接** + **喜剧精髓机关与毫秒节奏蓝图**），请用户一次性同时确认「卖点利益点拆解」与「选定方向」；
  3. **Phase 3 双检脚本 + 故事板审定**：`0.13s` 跑通 V18 去 AI 味 + V27 防塞爆节奏双检 + 宿主生图定妆 + **V28 `1080px` 零重绘真品双锚包** + **`1080px` 移动端零截断 4A 分镜故事板 PNG**（顶栏含目标人群画像），停等客户回复「确认产出」；
  4. **Phase 4 极速出片与显微质检**：提交前 `0.2s` 预检拦杀口吃串词与脸部涂色幻觉 → 并发出片 → `10s` 全并发 3fps+WAV+400% 显微质检 → `~25s` 单次解码广播级双出（自动适配 `720P/1080P`、`48kHz / -14 LUFS / TP < -1.0 dBTP`）。
- **视频生成引擎（默认首选 HappyWan 优速版 · `720P`）**：
  - **默认首选｜阿里 HappyWan 优速版（`happywan-prime` · `720P`）**：单段最长 `45s` 原生音画直出，适合 `45s / 90s / 135s` 连贯叙事（`scripts/happywan_gen.py`）；
  - **备选引擎｜火山 Seedance（`doubao-seedance-2-0` · `720p`）**：单段 `10–15s` 多镜头尾帧接力（`scripts/seedance_gen.py`，尾帧严格作 `reference_image` 第 1 张）；
  - 两者均支持按需一键升级 `1080P`，也兼容直接调度宿主 Agent 内置生视频工具；无 Key 时自动安全停在 Phase 3 交付脚本 + 故事板 + 分段提示词包。
- **图像能力免绑定**：直接调用当前宿主 Agent 支持的任意生图工具；故事板与真品双锚保持 `1080px` 清晰字迹以保 `720P` 视频下中文品牌字锐利度。
- **爆款采风三级自动降级**：优先调用已连接的 **RedFox 外部连接 / MCP** → 无 RedFox 自动降级本地 **个人抖音 CLI（`dy` / `douyin-dl` + `scripts/dy_learn.py`）** → 离线/容器环境直接启用内置 **45 份爆款/50 大段子/毫秒节奏与 V30 转化库** + 宿主联网搜索。

---

## 快速安装

### 方式 1：从 GitHub Releases 一键导入（推荐 E-Mate / WorkBuddy 用户）
前往本仓库 [Releases](https://github.com/JJacksonchen/aigc-creative-ad-skill/releases) 页面下载 **`AIGC创意广告.skill`** 或 **`AIGC创意广告.zip`**，直接拖入或导入到你的 Agent 技能管理面板即可。

### 方式 2：Git 克隆 / CLI 安装
```bash
git clone https://github.com/JJacksonchen/aigc-creative-ad-skill.git AIGC创意广告
cd AIGC创意广告
pip install -r requirements.txt
```
> Linux 容器如缺少中文字体，建议安装 `fonts-noto-cjk` 或 `fonts-wqy-zenhei`。

### 环境变量配置（零内置凭据！）
参考 [`.env.example`](./.env.example)，在宿主 Agent 环境变量中按需配置（**请勿将真实密钥写入仓库**）：
- **HappyWan 优速版（默认首选）**：`HAPPYWAN_API_KEY` 或 `DASHSCOPE_API_KEY`
- **Seedance（备选）**：`ARK_API_KEY` 或 `SEEDANCE_API_KEY`

### 环境自检
```bash
python3 scripts/check_env.py
```

---

## 目录结构

```text
AIGC创意广告/
├── SKILL.md                  # 跨 Agent 通用核心技能定义（默认 HappyWan-Prime 720P）
├── README.md                 # 安装与使用文档
├── LICENSE                   # MIT 开源协议
├── .env.example              # 环境变量示例（零真实密钥）
├── requirements.txt          # Python 依赖（Pillow / NumPy / imageio-ffmpeg）
├── scripts/                  # 11 份跨平台 V29 核心制片脚本
│   ├── check_env.py          # 跨平台环境/字体/FFmpeg/CLI 自检
│   ├── fast_preflight.py     # <0.2s V18+V27 双检 + 视频防返工熔断闸
│   ├── humanizer_lint.py     # V18 去 AI 味静态检查器
│   ├── rhythm_audit.py       # V27 毫秒节奏波形与反塞爆审计器
│   ├── product_pack_prep.py  # V28 1080px 零 AI 重绘实拍真品双锚生成器
│   ├── render_storyboard.py  # 1080px 移动端零截断 4A 故事板 PNG 渲染器
│   ├── happywan_gen.py       # 阿里 HappyWan 优速版（默认 720P，5路并发上传）
│   ├── seedance_gen.py       # 火山 Seedance（默认 720p，尾帧安全接力）
│   ├── qc_audit.py           # 10s 全并发 3fps 显微 + 400% 验字 + WAV 包络审计
│   ├── fast_master.py        # ~25s 单次解码广播级双出（自动对齐 720P/1080P）
│   └── dy_learn.py           # 本地个人抖音 CLI 采风降级工具
└── references/               # 45 份按需懒加载方法论、V30 转化双闸、50 大段子库与爆款拆解圣经
```

## License

MIT License — 欢迎自由使用、二次定制与贡献！
