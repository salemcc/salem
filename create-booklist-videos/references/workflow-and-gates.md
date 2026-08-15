# 可恢复项目与审核门

## 项目结构

```text
project/
  state.json
  input/source.md
  research/source_pack.md
  research/viral_dna.md
  script/script.md
  script/script.csv
  storyboard/style_bible.md
  storyboard/storyboard.csv
  storyboard/prompts.csv
  production/images/
  production/render_cache/
  production/narration.mp3
  production/asset_manifest.csv
  release/booklist_video.srt
  release/booklist_video.mp4
  release/qc.json
  release/manual_qc.json
  release/release_copy.md
```

`state.json` 是流程状态，不是创作内容。真实产物永远以文件为准。若状态与文件冲突，先运行 `workflow.py status`，修复文件后再审批，不直接手改状态。

## 四道审核门

| 门 | 必需产物 | 批准问题 | 失败时退回 |
|---|---|---|---|
| research | `source_pack.md`, `viral_dna.md` | 事实可靠吗？角度原创且值得做吗？ | 研究门 |
| script | `script.md`, `script.csv` | 钩子、逻辑、朗读与版权是否通过？ | 文案门；事实错误则退回研究门 |
| storyboard | `style_bible.md`, `storyboard.csv`, `prompts.csv` | 每镜是否可生产且视觉一致？ | 分镜门；叙事问题则退回文案门 |
| production | MP4、SRT、机器 QC、人工/模型 QC、素材清单、发布文案 | 成片是否技术合格、内容准确、权利清晰、可发布？ | 精确退回受影响的最晚一门 |

批准命令：

以下 `<SKILL_DIR>` 与 `<PROJECT>` 必须替换为实际绝对路径：

```bash
python "<SKILL_DIR>/scripts/workflow.py" approve "<PROJECT>" research --note "角度 B，通过"
python "<SKILL_DIR>/scripts/workflow.py" approve "<PROJECT>" script
python "<SKILL_DIR>/scripts/workflow.py" approve "<PROJECT>" storyboard
python "<SKILL_DIR>/scripts/workflow.py" approve "<PROJECT>" production
```

退回命令会同时撤销该门之后的批准，但不删除文件：

```bash
python "<SKILL_DIR>/scripts/workflow.py" invalidate "<PROJECT>" script --note "开头太慢"
```

## 自动与人工模式

- 默认 `manual`：每门等待用户明确批准。
- `assisted`：研究、文案、分镜各给推荐选项，用户一键批准。
- `auto`：工作代理可在记录审核摘要后自动推进前三门；状态脚本仍要求真实产物和审批快照。生产门由机器 QC 与七项内容复核共同判定。不得把 `auto` 理解为自动上传社交平台。

## 七项成片复核

`release/manual_qc.json` 必须将下列字段设为 `true`：`first_frame_hook`、`subtitles_mobile_safe`、`visual_continuity`、`facts_and_quotes`、`pronunciation_and_audio`、`rights_and_licenses`、`publish_copy_truthful`。还需填写不少于一句的 `reviewer_note`，并将检查绑定到当前视频 SHA-256。

逐项看完成片后运行：

```bash
python "<SKILL_DIR>/scripts/workflow.py" review "<PROJECT>" --all-pass --note "已逐项观看成片并核对事实、读音、字幕和素材授权"
```

重新渲染会改变视频哈希，旧复核自动失效。

## 断点恢复

1. 运行 `status`，找到第一道未批准或产物已漂移的门。每次批准都会保存该门产物指纹；文件改变后旧批准自动失效。
2. 检查该门必需文件和错误详情。
3. 只重做受影响的段落、镜头或音轨。
4. 重新批准该门；下游门会因 `invalidate` 保持未批准状态。

图片批量生成时维护 `production/asset_manifest.csv`。同一 `shot_id` 的新版本用 `v2`、`v3` 后缀，不覆盖已接受版本，直到分镜表切换到新路径。
