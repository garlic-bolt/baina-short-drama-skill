# ID 与命名规范

| 类型 | 格式 | 示例 |
|---|---|---|
| 人物 | CHAR_两位序号 | CHAR_01 |
| 场景 | SCN_两位序号 | SCN_02 |
| 物品 | PROP_两位序号 | PROP_01 |
| 视图图 | 资产ID_视图 | CHAR_01_front / CHAR_01_side / CHAR_01_face_3q / CHAR_01_expr / SCN_02_wide / SCN_02_angleA / SCN_02_angleB / PROP_01_45 / PROP_01_detail |
| 比例图 | 资产ID_ratio | PROP_01_ratio（与人物同框，锁尺寸） |
| 镜头 | SHOT_三位序号 | SHOT_007 |
| 首帧/尾帧 | 镜头ID_F / 镜头ID_L | SHOT_007_F / SHOT_007_L |
| 视频片段 | 镜头ID.mp4 | SHOT_007.mp4 |
| 对白 | D两位序号 | D03 |
| 声音卡 | VOICE_两位序号 | VOICE_01 |
| 定妆音 | ref_CHAR_xx_版本_备注 | ref_CHAR_02_mB_沙哑嗓门大.wav |
| 对白音频 | 对白ID.wav | D03.wav |
| 音效/环境/BGM | SFX_xx / AMB_xx / BGM_xx | SFX_05.wav / BGM_滑稽追逐.wav |
| 音效元件 | comp_事件 | comp_pop.wav / comp_gong.wav |
| 字幕 | SUB_n.png | SUB_1.png |
| 备选（不入交付） | 可选_说明 | 可选_SHOT_005_F_封面放大版.png |

规则：
1. **ID 一经确认不得更改**；删镜头保留空号；插入镜头用 `SHOT_007a`。
2. 视频片段与图片**一律用 ID 命名**，平台返回的中文长名先批量改名再入库，不得直接用。
3. **变体保留全部**：定妆音/音效多候选不要互相覆盖，用后缀区分（`_v1` `_v2` `_mA` `_mB` `_vox粗厚`），并在文件名里带上人耳可判定的描述（如"沙哑嗓门大"），方便用户回听时对照。
4. 被否的版本移到 `淘汰/` 子目录，不删除也不混在正式目录里。
5. 用户亲手听/看选定的版本，在技能里记为「采用版」，其余全部标为「未采用」并保留。
6. 中间文件（`_build/`、`/tmp` 下的元件与候选）不属于交付物，不进资产目录。
