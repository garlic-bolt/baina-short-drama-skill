# 合成指南（含实测电平表）

## 一键出片
```
python scripts/probe_env.py                 # 先探测能力
python scripts/make_subs.py final.srt 字幕/  # SRT → 逐句 PNG + _subtimes.json
python scripts/assemble.py timeline.json --check   # 只校验素材
python scripts/assemble.py timeline.json           # 出片
```

## 电平表（实测可用，直接抄）
| 轨 | volume 参数 | 实测落点 | 说明 |
|---|---|---|---|
| 对白 dialogue | 1.0 | 归一 -1.5 dBFS 峰值 | 永远最高，不做闪避automation |
| 音效 sfx | 0.60 / 0.80 / 0.85 | 峰值 -3 dBFS | 关键笑点 0.85，背景质感 0.60 |
| 环境 amb | 0.85 | 铺满后约 -26 dB | 必须全片不断 |
| BGM bgm | 0.32 | 铺满后约 -30 dB | 对白完全压得住，不需要 sidechain |
| 整体 | — | -14 LUFS / -1.5 dBTP | `loudnorm=I=-14:TP=-1.5:LRA=11` |

结论：**这套电平下 BGM 不需要做压缩闪避**，固定 0.32 就够；做 sidechain 反而容易在停顿处"抬"起来。

## 转场
- 同场景内硬切；换场 0.3-0.5s fade；时间跳跃黑场；节奏点闪白。
- 15 秒以内的短片**全部硬切**更利落，别用叠化拖节奏。

## 静帧占位（Ken Burns）参数
| motion | 效果 | 用途 |
|---|---|---|
| zoom_in | 1.00 → 1.12 | 开场、推进感 |
| zoom_in_slow | 1.00 → 1.05 | 结尾定格，几乎不动 |
| zoom_out | 1.14 → 1.03 | 揭示环境 |
| pan_left / pan_right | 1.10 固定，横向移动 | 双人对视方向 |
| hold | 1.02 固定 | 纯定格 |

实现要点：先 `scale=2W:2H` 再 `zoompan`，否则 1080p 静帧放大会糊；`d=1` + `fps` 保证每帧都算。

## 字幕
1. **优先检查 libass**：`ffmpeg -filters | grep subtitles`。有就直接烧 SRT，样式用 `subtitles=final.srt:force_style='...'`。
2. **没有 libass（macOS 常态）**：`make_subs.py` 生成 PNG，`overlay=enable='between(t,a,b)'` 叠加。样式参数（实测好看）：
   - 字体 `Hiragino Sans GB W6`（或 `STHeiti Medium`），字号 58-62px @1080 宽
   - 白字 + 黑描边 `strokeWidth -5.5` + 阴影
   - 基线放在画面高度的 0.78-0.82（即下 1/5～1/6），左右安全边 96px
   - 一句一行；超过 13 字缩字号到 52px，不要自动换行
3. 每条字幕比语音多停 0.06-0.08s，避免"闪没了"。

## 混音实现要点（踩过的坑）
- 所有输入先 `aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo`，混不同采样率会静默变调/变调式抖动。
- `amix=inputs=N:normalize=0`，**必须 normalize=0**，否则 N 越多越安静。
- 混完 `atrim=0:总时长, apad=whole_dur=总时长` 再 loudnorm，避免尾部被截或静音补齐不一致。
- 输出 `-t 总时长` + `-shortest` 同时用更保险（仅 `-shortest` 在音轨比视频长时会截视频）。
- 视频参数：`libx264 -preset medium -crf 19 -pix_fmt yuv420p`，音频 `aac -b:a 192k`，24fps。竖屏平台都吃这个规格。
- 配音 24k 的模型输出记得 `aresample=48000`，否则和 48k 轨混会有轻微失真。

## 口型
多数图生视频无法精确对口型。优先用背影、反应镜头、手部动作、道具特写承载对白；正面说话镜头控制在 1.5s 内。

## 手工等价步骤
剪映：导入 `SHOT_00X` 序列 → 音轨按 timeline 的 start 对齐 → 字幕条逐条粘贴 `final.srt` → 响度用"音量标准化 -14 LUFS"。
