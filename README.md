# baina-short-drama-skill

把一段文字剧本，变成一条能真正导出成片的竖屏短视频。

它不是一个"生成 prompt 的模板集"，而是一条**带关卡的生产流水线**：定妆资产图 → 首尾帧 → 图生视频 → 配音/音效/BGM → 字幕 → ffmpeg 成片。每一环都有 ID、有规范、有质检阈值，出问题时能定位到具体是哪一张图、哪一句音、哪一条轨。

适配 Claude Skills / Doubao Skills / 任何支持 `SKILL.md` 的 agent 环境。不绑定任何生成平台：可以全程手工把 prompt 贴到即梦、可灵、Seedance、Vidu、Midjourney，也可以接本机模型跑全链路。

---

## 它解决什么问题

做过 AI 短片的人都会遇到这几件事，这个 skill 的每一条规则都是为它们写的：

| 常见翻车 | 本 skill 的处理 |
|---|---|
| 每镜人物长得都不太一样 | 资产卡 + **锁定词原样复制** + 尾帧链条式参考（`003_L←003_F`、`004_F←003_L`） |
| 多图参考出来的结果不稳定 | 参考图顺序固定为 **人物 → 场景 → 道具**，顺序即权重序 |
| 平均切 3s，台词被截断 | **时长由对白驱动**：先出音频拿真实时长，再回填时间线 |
| 15 秒塞不下剧本原句 | 阶段 1 就做**字数预算**（4-5 字/秒），超了当场缩句并留记录 |
| 字幕烧不进去 | 探测 ffmpeg 有没有 libass；没有就走 **PNG overlay** 路线（macOS 常态） |
| 音效听着像白噪声 | 稳定音频模型 `<2.0s` 会退化，一律 **2.5s 生成再裁**，并做波峰因数体检（8-20 dB） |
| 一段音效描述里塞三件事，出来一团糊 | 音效**元件化**：一个事件一个元件，再用 `adelay + amix` 按时间点拼 |
| 男声听着像女的 | 性别靠**参考音频锚定**，不靠文字描述；克隆后量基频中位数（女 >185 Hz、男 <160 Hz） |
| 视频额度用完了还在重试 | 连续两次失败即判用尽，转 **Ken Burns 静态占位**，并明确告知用户"动作与台词不匹配" |

---

## 安装

作为 agent skill 安装（目录名必须是 `baina-short-drama-skill`）：

```bash
# Doubao / 通用 agents 目录
git clone https://github.com/garlic-bolt/baina-short-drama-skill.git \
  ~/.agents/skills/baina-short-drama-skill

# Claude Code
git clone https://github.com/garlic-bolt/baina-short-drama-skill.git \
  ~/.claude/skills/baina-short-drama-skill
```

依赖：

- **ffmpeg**（必须；带 `zoompan` / `xfade` / `overlay` / `loudnorm`，`libass` 可选）
- **python3**（仅标准库，无需 pip 安装）
- **macOS + swiftc**（仅"无 libass 时渲染字幕 PNG"需要；Linux 用户请装带 libass 的 ffmpeg）

两个路径相关的环境变量（都可选）：

| 变量 | 作用 | 默认 |
|---|---|---|
| `FFMPEG` | 指定 ffmpeg 可执行文件 | 依次查找 `PATH`、`/opt/homebrew/bin`、`/usr/local/bin`、`/usr/bin` |
| `SOUND_MODELS_DIR` | 本地音频模型根目录 | `~/sound-models` |

```bash
export FFMPEG=/opt/homebrew/bin/ffmpeg
export SOUND_MODELS_DIR="$HOME/sound-models"
```

---

## 30 秒上手

```bash
# 1. 先探测这台机器能干什么（30 秒，决定后面走哪条路线）
python3 scripts/probe_env.py
# 本地模型不在默认位置时：--models /path/to/sound-models 或设 SOUND_MODELS_DIR

# 2. 把项目里的 SRT 变成逐句字幕 PNG + 时间表（无 libass 环境用）
python3 scripts/make_subs.py final.srt 字幕/ --size 62

# 3. 按时间线出片
python3 scripts/assemble.py timeline.json --check   # 只校验素材
python3 scripts/assemble.py timeline.json           # 出片
```

然后把剧本交给 agent，说「用 baina-short-drama-skill 把这段剧本做成 15 秒竖屏短片」。它会按 10 个阶段推进，每个阶段停下来等你确认。

---

## 目录结构

```
baina-short-drama-skill/
├── SKILL.md                      # 主文：10 阶段流水线 + 硬规则 + 能力缺失手册
├── CHANGELOG.md                  # 优化记录（每条规则对应哪次实战）
├── references/
│   ├── local-models.md           # 本机模型分工与实测参数/坑（配音、音效、BGM、图片）
│   ├── storyboard-schema.md       # 分镜 JSON 与 timeline.json v2 规范
│   ├── templates.md              # 各阶段输出模板
│   ├── id-and-naming.md          # ID 与文件命名（含变体、淘汰、备选）
│   ├── quality-checklist.md      # 四关质检 + 客观阈值 + 症状→首查对照
│   └── assembly-guide.md         # 合成、实测电平表、转场、字幕样式
└── scripts/
    ├── probe_env.py              # 环境能力探测（ffmpeg 滤镜 / 字体 / 本地模型）
    ├── make_subs.py              # SRT → SUB_n.png + _subtimes.json
    ├── render_sub.swift          # 竖屏字幕 PNG 渲染器（AppKit/CoreGraphics）
    └── assemble.py               # 按 timeline.json 出片
```

---

## 流水线（10 阶段，每阶段有关卡）

| 阶段 | 产出 | 关卡 |
|---|---|---|
| 0 全局设定 | 时长、画幅、风格、平台、走哪条轨 | 确认设定卡 |
| **0.5 环境探测** | 能力清单（libass？zoompan？本地 TTS？字体？） | 缺能力当场给替代 |
| 1 结构化剧本 | logline、节拍、场次、D01…、**字数预算** | 确认剧本 |
| 2 资产清单 | CHAR/SCN/PROP 资产卡 + 多视图 prompt | 出图并确认基准图 |
| **2.5 素材入库** | 按 ID 改名、裁水印、拼资产总览 | 目检通过 |
| 3 分镜 JSON | storyboard.json（每镜一主动作） | 确认分镜 |
| 4 首尾帧 | `SHOT_xxx_F` / `_L` + 参考图清单 | 逐镜回报 |
| 5 图生视频 | 每镜 prompt + 总时间线表 | 素材回传 |
| 6 配音 | 声音卡 → **定妆音候选** → 批量对白 | 用户听选 |
| 7 音效/BGM | 元件化 SFX + AMB + BGM | 用户试听选定 |
| 8 字幕 | SRT 直烧 或 PNG overlay | 抽帧确认 |
| 9 合成交付 | 成片 + 纯音频 + timeline + srt | 质检通过 |

---

## timeline.json 最小示例

```json
{
  "output": "成片.mp4",
  "media_dir": "成片素材/",
  "width": 1080, "height": 1920, "fps": 24, "duration": 15.0,
  "loudness_target": -14.0,
  "clips": [
    {"file": "SHOT_001.png", "type": "still", "trim": 3.10, "motion": "zoom_in"},
    {"file": "SHOT_002.mp4", "type": "video", "trim": 2.20, "transition": "cut"},
    {"file": "SHOT_003.png", "type": "still", "trim": 3.70, "motion": "zoom_out",
     "transition": "fade", "transition_dur": 0.3}
  ],
  "audio": [
    {"file": "AMB_01.wav", "start": 0.00, "volume": 0.85, "type": "amb"},
    {"file": "BGM_01.wav", "start": 0.00, "volume": 0.32, "type": "bgm"},
    {"file": "D01.wav",    "start": 0.05, "volume": 1.00, "type": "dialogue"},
    {"file": "SFX_01.wav", "start": 0.10, "volume": 0.80, "type": "sfx"}
  ],
  "subtitles": [
    {"png": "字幕/SUB_1.png", "start": 0.02, "end": 3.10}
  ]
}
```

- `type: still` 的静帧会做 Ken Burns：`zoom_in` / `zoom_in_slow` / `zoom_out` / `pan_left` / `pan_right` / `hold`
- 素材散在多个目录时写 `media_dir`，或直接给绝对路径
- 完整字段见 `references/storyboard-schema.md`

---

## 实测电平表（直接抄）

| 轨 | volume | 落点 |
|---|---|---|
| 对白 | 1.0（峰值归一 −1.5 dBFS） | 永远最高，不做闪避 |
| 音效 | 0.60 / 0.80 / 0.85 | 峰值 −3 dBFS |
| 环境声 | 0.85 | 铺满约 −26 dB |
| BGM | 0.32 | 铺满约 −30 dB，对白完全压得住 |
| 成片 | — | −14 LUFS / −1.5 dBTP（`loudnorm`） |

这套电平下 BGM **不需要 sidechain 闪避**，固定 0.32 就够。

---

## 能力边界（写在最前面，省得踩坑）

- **字幕**：macOS 上 ffmpeg 普遍没有 `libass`/`drawtext`，`subtitles=` 滤镜不可用。本 skill 走 Swift 渲染 PNG + `overlay` 叠加，样式可控、可逐条改，代价是不能自动换行（长句缩字号）。
- **口型**：绝大多数图生视频对不准口型。优先用背影、反应镜头、手部与道具特写承载对白；正面说话镜头控制在 1.5s 内。
- **视频生成额度**：用尽即用尽，重试没有意义。静态占位版只用来对齐节奏、字幕和音轨，**画面动作与台词不匹配**，对外发布仍需真视频。
- **本地模型**：只在 `references/local-models.md` 记录的范围内可靠。换机器/换模型前先跑 `probe_env.py`，别把文档当 SLA。

---

## FAQ

**Q：一定要用本机模型吗？**
不一定。模式 A 是纯 prompt 轨，全程在你的生成平台里做；模式 B 才接本机模型。开工时明确一句走哪条。

**Q：已经有真视频素材了，还要不要重跑全片？**
不用。把 `SHOT_00X.mp4` 按同名替换进素材目录，`timeline.json` 一行不改，直接 `assemble.py` 重跑。

**Q：字幕在我机器上能直接烧进 SRT 吗？**
跑 `probe_env.py`。看到 `✓ subtitles` 就可以；否则用 `make_subs.py` 走 PNG。

**Q：为什么分镜时长和 storyboard.json 里的对不上？**
storyboard 是设计稿，timeline 是施工图。配音完成后按真实对白时长回填 timeline，这是正常现象，不是 bug。

---

## 案例

`白云黑土·大象装冰箱`（15 秒、9:16、东北小品）：5 镜 × 首帧 Ken Burns 占位，CosyVoice 3 零样本克隆出两条人声，Stable Audio 3 元件化拼 6 条音效 + `sm-music` 真音乐 BGM，Swift 渲染字幕，`assemble.py` 一次出片 1080×1920 / 24fps / −14 LUFS。这条片子是当前全部规则的来源，`CHANGELOG.md` 里有逐条对照。

---

## License

[MIT](LICENSE) © garlic-bolt

可自由使用、修改、分发，包括商业用途，只需保留版权声明与许可声明。

- 本仓库**不包含任何模型权重**。CosyVoice、VoxCPM2、Stable Audio 3 等模型有各自的许可，使用前请单独确认。
- `references/` 与 `SKILL.md` 中的规则与参数来自实测经验，按「现状」提供，不对生成结果的合规性与可用性作担保。
