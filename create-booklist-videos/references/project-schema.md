# 项目字段规范

## `state.json`

- `schema_version`: 当前为 `1`。
- `source_type`: `book` 或 `reference`。
- `source`: 书名/作者、文件路径或 URL。
- `inputs`: `books` 与 `references` 数组，支持一本书加一个或多个参考视频；`source_type/source` 仅保留主要入口兼容性。
- `target_duration_sec`: 15–480。
- `aspect_ratio`: 当前生产脚本支持 `9:16` 与 `16:9`；初始化时用 `--aspect-ratio` 指定。
- `mode`: `manual`、`assisted` 或 `auto`。
- `approvals`: 四道门的布尔值、时间、备注和产物指纹。任何已批准文件改变后，该门与下游门视为过期。
- `current_gate`: 第一条未批准的门；全部批准后为 `complete`。

## `script/script.csv`

必需列：

| 列 | 含义 |
|---|---|
| segment_id | 稳定 ID，如 S01 |
| narration | 实际朗读文本 |
| visual_goal | 这一段画面要完成的叙事工作 |
| fact_source | 事实/引语来源；非事实过渡可空 |
| risk_note | 版权、争议或读音提示 |

## `storyboard/storyboard.csv`

必需列：

| 列 | 含义 |
|---|---|
| shot_id | 稳定 ID，如 SH001 |
| segment_id | 对应文案段 ID |
| duration_sec | 正数；总和应接近目标时长，渲染时可按真实音频同比缩放 |
| narration | 该镜字幕/旁白，可将同一段拆成多镜 |
| image_file | 相对项目目录的图片路径或绝对路径 |
| prompt | 可直接用于出图的独立提示词 |
| motion | `static`, `zoom_in`, `zoom_out`, `pan_left`, `pan_right` |
| transition | 默认 `cut`；仅在有叙事理由时用淡化 |
| sound_cue | 可选环境声/效果声说明 |

## `storyboard/prompts.csv`

至少含 `shot_id,prompt,negative_prompt,continuity_anchor`。每条提示词必须能脱离上下文独立执行；统一信息放在每行的 `continuity_anchor`，不要依赖“同上”。

## `production/asset_manifest.csv`

```csv
asset_id,type,path,source,license,status,notes
SH001,image,production/images/SH001.png,generated,project-use,approved,
NAR01,audio,production/narration.mp3,edge-tts,provider-terms,approved,
```

`source` 和 `license` 不清楚时不得标为 `approved`。
