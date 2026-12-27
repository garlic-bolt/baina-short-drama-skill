# 分镜 JSON 与成片清单规范

## 一、storyboard.json

```json
{
  "global": {"ratio": "9:16", "style": "东北喜剧写实", "fps": 24, "total_seconds": 15,
             "chars_budget": "中文对白合计 ≤ 60 字（15s×4字/s）"},
  "shots": [{
    "shot_id": "SHOT_003", "scene": "SCN_01", "start": 5.30, "duration": 3.70,
    "size": "中近景", "angle": "平视略侧", "camera_move": "固定",
    "content": "黑土双手抓冰箱门把手向右甩开，门板停在 90°",
    "characters": ["CHAR_01", "CHAR_02"], "props": ["PROP_01"],
    "dialogue": ["D03", "D04"], "sfx": ["SFX_03"], "amb": ["AMB_01"],
    "need_end_frame": true,
    "end_frame_reason": "同机位内门角度变化，需尾帧锁住 90° 状态",
    "first_frame_prompt_ref": ["CHAR_01_front", "CHAR_02_front", "SCN_01_angleA", "PROP_01_front"],
    "transition_out": "cut"
  }]
}
```
- `first_frame_prompt_ref` 必须按 **人物 → 场景 → 道具** 顺序写。
- `duration` 是设计值；配音完成后在 timeline.json 按真实对白时长回填，两处允许不一致（storyboard 是设计稿，timeline 是施工图），但要在进度条里记录变化。
- 景别：远景/全景/中景/中近景/近景/特写。运镜：固定/推/拉/摇/移/跟/升降/手持。

## 二、timeline.json（v2 施工图，assemble.py 直接消费）

```json
{
  "output": "成片.mp4",
  "media_dir": "成片素材/",
  "width": 1080, "height": 1920, "fps": 24, "duration": 15.0,
  "loudness_target": -14.0,
  "clips": [
    {"file": "SHOT_001.png", "type": "still", "start": 0.0,  "trim": 3.10, "motion": "zoom_in",  "transition": "cut"},
    {"file": "SHOT_002.mp4", "type": "video", "start": 3.10, "trim": 2.20, "transition": "cut"},
    {"file": "SHOT_003.png", "type": "still", "start": 5.30, "trim": 3.70, "motion": "zoom_out", "transition": "fade", "transition_dur": 0.3}
  ],
  "audio": [
    {"file": "AMB_01.wav", "start": 0.00, "volume": 0.85, "type": "amb"},
    {"file": "BGM_01.wav", "start": 0.00, "volume": 0.32, "type": "bgm"},
    {"file": "D01.wav",    "start": 0.05, "volume": 1.00, "type": "dialogue"},
    {"file": "SFX_01.wav", "start": 0.10, "volume": 0.80, "type": "sfx"}
  ],
  "subtitles": [
    {"png": "字幕/SUB_1.png", "start": 0.02, "end": 3.10}
  ],
  "srt": "final.srt"
}
```

- `clips[].type`：`still`（PNG/JPG 静帧走 Ken Burns）或 `video`（mp4）。缺省按扩展名猜。
- `media_dir`：素材根目录（相对 timeline 所在目录，或绝对路径）。文件名先按它找，找不到再按 timeline 所在目录找。**素材分散在多个目录时，直接写绝对路径最省事。**
- `clips[].start`：该镜起点，用于与累计 trim 做一致性校验（不一致只告警，以 trim 累计为准）。
- `clips[].motion`（仅 still）：`zoom_in` / `zoom_in_slow` / `zoom_out` / `pan_left` / `pan_right` / `hold`。
- `clips[].transition`：`cut` / `fade` / `dissolve`，配 `transition_dur`（默认 0.3）。
- `audio[].volume`：原始增益。**对白恒 1.0**，其余见 assembly-guide.md 电平表。
- `subtitles`：PNG 叠加方案（无 libass 环境用它）；环境支持 libass 时可省略，只留 `srt`。
- `loudness_target`：默认 -14.0 LUFS。
- 脚本先校验所有 `file` 是否存在，缺失即列清单退出，不会跑到一半炸。

## 三、字幕时间表 `_subtimes.json`
`make_subs.py` 的产物，与上面 `subtitles` 数组同构；`assemble.py` 若 timeline 里 `subtitles` 为空但目录下有 `_subtimes.json`，会自动读取。

## 四、成片命名
- 正片：`<片名>-<时长>s.mp4`
- 纯音频：`<片名>-<时长>s-audio.m4a`
- 占位版：`<片名>-<时长>s-demo.mp4`（必须带 demo，避免与正片混淆）
