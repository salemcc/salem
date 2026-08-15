---
name: create-booklist-videos
description: Create publication-ready vertical or horizontal book recommendation videos from a book, manuscript, notes, or a viral reference video. Use when the user wants a 书单号/读书短视频 workflow covering book research, fact checking, viral-reference deconstruction, retention and share design, authority and premium visual systems, original script adaptation, storyboard and visual prompts, batch image generation, narration, subtitles, editing, book-commerce integration, quality gates, and final MP4 delivery. Also use to resume or repair an existing book-video project at a specific approval gate. Do not use for a single isolated image, a generic film unrelated to books, or direct platform publishing without explicit authorization.
---

# 书单视频工作室

把“一本书”或“一个爆款参考视频”转成原创、可核验、可发布的横屏或竖屏书单视频。默认采用四道审核门：研究、文案、分镜、成片质检；未经当前门批准，不消耗下一阶段的批量生成资源。

## 开始前

1. 识别入口：`book`（书名/作者/文本/笔记）或 `reference`（公开视频链接/本地视频）。两者都有时，以书为事实源、视频为机制参考。
2. 确认或合理补齐：平台、目标时长、语言、旁白气质、视觉方向、是否露脸、行动号召。用户说“你决定”时，默认竖屏 9:16、60 秒、普通话温和成年女声、8–12 镜、低广告感。
3. 明确交付边界：默认交付本地可发布 MP4、字幕、封面文案和发布文案；不自动上传平台。
4. 若要创建可恢复项目，运行：

把 `<SKILL_DIR>` 替换为本 Skill 的实际目录，把 `<PROJECT>` 替换为项目目录。不要假定当前工作目录：

```bash
python "<SKILL_DIR>/scripts/workflow.py" init "<PROJECT>" --book "书名｜作者" --duration 60
```

书和参考视频可同时输入，`--reference` 可重复：

```bash
python "<SKILL_DIR>/scripts/workflow.py" init "<PROJECT>" --book "书名｜作者" --reference "公开视频 URL 或本地文件" --duration 360
```

横屏项目在初始化命令后增加 `--aspect-ratio 16:9`。

后续所有产物写入该项目目录。用 `status` 查看卡点，用 `approve` 批准节点，用 `invalidate` 退回节点。详细结构见 [workflow-and-gates.md](references/workflow-and-gates.md)。

## 总工作流

### Gate 1：研究与爆款机制

先建证据，再下结论。

- 书籍入口：核对书名、作者、版本、出版信息、核心议题、可安全转述的观点。优先出版社、作者/机构官网、图书馆目录、可靠书评与访谈；区分书中观点、评论者解释和创作者判断。
- 参考视频入口：仅分析有权访问的公开或用户提供内容。提取标题、时长、字幕/转写、关键帧和公开可见互动数据；数据带日期，不可见就写“未知”，绝不编造。
- 本地视频或允许下载的公开 URL 可先生成分析包：

```bash
python "<SKILL_DIR>/scripts/extract_reference.py" "<VIDEO_OR_URL>" "<PROJECT>/research/reference_pack" --frames 12
```

分析包同时保存前 0–3 秒密集帧和全片均匀帧；将其作为 Gate 1 证据，不把这些帧用于成片。
- 至少提炼：首屏钩子、承诺、信息递进、情绪曲线、转折、视觉节奏、声音策略、CTA、评论触发点。
- 对有播放、点赞、收藏、评论、转发数据的案例，判断它主要是“讨论型、保存型还是关系转发型”，不要只用点赞量代表内容质量。
- 健康科普、50+、长口播、图书带货或用户提供完整案例拆解时，读取 [retention-authority-commerce.md](references/retention-authority-commerce.md)，分别提炼留存发动机、权威信号、高级感来源、转发理由和图书承接路径。
- 学机制，不复制原句、镜头序列、画面素材、人物形象或受保护音乐。最终内容必须围绕本书重新建立论证。
- 若当前环境有 `craft-viral-shorts`，用它评分钩子、留存结构和系列化潜力；只把结果写入研究包，不跳过本 Skill 的审核门。
- 填完 `research/source_pack.md`、`research/viral_dna.md`，向用户展示“事实摘要 + 爆款 DNA + 3 个原创角度 + 风险”。等待明确批准。

研究方法与仿写边界见 [research-and-writing.md](references/research-and-writing.md)。

### Gate 2：原创文案

- 根据已批准角度写 3 个首屏钩子，说明各自的受众承诺和风险，选定一个后完成全文。
- 先写清目标受众和“替谁转发”：本人、父母、伴侣、朋友或同事。需要关系转发时，让内容替观众完成一次关心、提醒或劝说。
- 长口播优先建立可计数的兑现结构，例如“三种状态、四个误区、六个开关”。开头预告每一项承担的任务，正文逐项兑现，结尾回答首屏悬念；不要为了数字整齐强行制造弱观点。
- 写全文前先建立“观众利益图”：把每个书中知识点依次翻译成 `可见事实/具体困境 → 成分或机制 → 与观众有关的作用 → 使用场景 → 行动选择 → 事实边界`。知识若不能改变观众的理解、感受或选择，就压缩或删除。
- 文案结构默认：`画面化困境/现象 → 认知反转 → 书中洞见/机制 → 观众利益 → 具体场景 → 可执行落点 → 克制 CTA`。
- 健康、营养、心理、科普及“同一事物不同状态”的选题，必须读取 [audience-benefit-writing.md](references/audience-benefit-writing.md)，用“不同状态承担不同任务”代替笼统的好坏排名，并按证据等级控制功效语气。
- 陌生词只能作为“知识差”使用，必须立刻解释其含义和证据身份。书中概念要明确写成“书中的说法”，不得包装成正式医学诊断或学界共识。
- 用口语、短句、可朗读节奏；避免空泛鸡汤、伪引语、杜撰作者意图、整段照抄和“看完改变一生”等无法兑现的承诺。
- 对直接引语逐句核验来源与长度；不确定时改为清楚标注的转述。
- 同时生成 `script/script.md` 和 `script/script.csv`。CSV 每行是一个可配画面的旁白段落，字段遵循 [project-schema.md](references/project-schema.md)。
- 向用户展示：首屏、观众利益图、全文、预计时长、事实/版权检查、与参考视频的差异。等待批准。

### Gate 3：分镜与视觉系统

- 建立一页式视觉圣经：媒介、色域、光线、人物一致性、空间规则、构图、纹理、字幕安全区、禁止项。
- 视觉圣经必须把三件事分开设计：权威感来自栏目秩序与证据，高级感来自光色构图与克制，可信感来自事实边界与真实书籍信息。不得用无关英文、伪数据、假论文版式或医学光环代替证据。
- 按题材选择媒介：文学、历史、人生感悟可使用油画或绘画体系增强文化与时间感；健康、营养、科学、实操类优先真实摄影或纪录片材质，最多借用古典绘画的光色和构图，不要让绘画滤镜破坏食物、人体或产品判断。
- 若用户给审美参考或要求艺术风格分析，调用 `decode-visual-aesthetics` 提炼可迁移机制；不要复刻受保护角色、标志性场面或在世艺术家的精确风格。
- 镜头数按信息密度、观众年龄和视觉组决定：20–60 秒通常 6–12 镜；1–3 分钟 12–24 镜；3–8 分钟 18–48 镜。50+或高密度科普允许一组主画面停留 10–18 秒，用局部推进、裁切、图形叠层或章节切换完成内部变化；不要机械追求图片数量。
- 每镜只能承担一个主要叙事任务，并写清：对应旁白、时长、画面动作、构图、提示词、运镜、转场、音效、素材来源。
- 用几何构图、色块、线条、前后景关系服务情绪；避免所有镜头都是居中人物、无意义慢推和模板化 AI 光泽。
- 将分镜写入 `storyboard/storyboard.csv`，提示词写入 `storyboard/prompts.csv`，视觉规则写入 `storyboard/style_bible.md`。
- 显示 3 张代表性关键帧或低成本样张供审核。批准前不要批量出图。
- 图书带货项目在分镜阶段安排至少两次真实、清晰且不突兀的图书露出：前 60–120 秒一次，结尾一次。能合法使用时展示书封、作者、出版社、目录或内页；没有真实素材时不得生成伪封面或伪内页。

字段、时长容差与视觉质检见 [visual-production.md](references/visual-production.md)。

### 自动生产：图片、音频、字幕、剪辑

Gate 3 批准后执行：

1. **图片**：优先使用当前可用的图像生成能力，按 `prompts.csv` 顺序生成项目指定画幅。每批先做 3 张，检查角色、配色、绘画媒介与镜头差异，再继续。失败镜头单独重做，不重跑全批。
2. **音频**：使用可用 TTS/语音工具；若只有 Edge TTS，可运行：

```bash
python "<SKILL_DIR>/scripts/synthesize_voice.py" "<PROJECT>/script/script.csv" "<PROJECT>/production/narration.mp3" --voice zh-CN-XiaoxiaoNeural
```

3. **字幕与剪辑**：确保 `storyboard.csv` 中的 `image_file` 指向已生成图片，再运行：

```bash
python "<SKILL_DIR>/scripts/render_video.py" "<PROJECT>" --audio production/narration.mp3 --burn-subtitles
```

4. **音乐**：只使用明确可商用/已授权素材，并记录在 `production/asset_manifest.csv`。默认音乐低于人声；无授权音乐时宁可不加。
5. **恢复**：任何提供商或渲染失败都记录失败镜头和原因，从该镜头继续。不得把部分完成误报为最终成片。

工具检测、渲染命令与降级路径见 [visual-production.md](references/visual-production.md)。

### Gate 4：成片质检与发布包

至少检查：

- 分辨率与项目画幅一致（9:16 为 1080×1920；16:9 为 1920×1080）、H.264/AAC、音画长度与项目目标时长均在容差内、音轨存在、文件可解码。
- 首 1–2 秒可理解，字幕无截断，口播无明显错音，镜头和旁白对应，画面无身份漂移/多余肢体/乱码。
- 书名作者与关键事实正确；引用和素材权利清晰；封面、标题、简介不作虚假承诺。
- 权威性包装必须可追溯：栏目标题、章节编号和重点色可以强化秩序，但无关英文、伪医学图、伪引用、伪数据和假书封一律判定失败。
- 检查图书是否在需求形成后及时出现，而不是只在最后催单；CTA 应承接“系统学习”或“继续阅读”的需求，不把普通食物、方法或书籍包装成治疗方案。
- 手机静音观看仍能理解；开声音后人声清晰，BGM 不抢对白。
- 机器 QC 通过后，逐项完成首屏、字幕、视觉连续性、事实引用、读音音质、素材权利和发布文案七项复核，并把结果绑定到当前视频哈希：

```bash
python "<SKILL_DIR>/scripts/workflow.py" review "<PROJECT>" --all-pass --note "已逐项观看成片并核对事实、读音、字幕和素材授权"
```

- 交付 `release/booklist_video.mp4`、`release/booklist_video.srt`、`release/qc.json`、`release/manual_qc.json`、封面文案和发布文案。机器 QC、人工/模型复核、素材清单全部通过才允许批准 `production` 门。

若 QC 失败，列出精确镜头和修复动作，回到最晚一个受影响的门。不得以“后期再调”代替质检。

## 审核交互格式

每道门只呈现决策所需内容：

```text
当前节点：Gate N — 名称
已完成：...
关键选择：A / B / C
事实或版权风险：...
批准后将执行：...
预计消耗：图片张数、语音分钟数、是否调用付费服务
请选择：批准 / 修改 / 退回
```

用户明确要求“全自动”时，可自动执行并记录 Gate 1–3 的内部审核摘要；Gate 4 仍必须同时通过机器 QC 与逐项内容复核，平台上传仍需另行明确授权。`mode=auto` 是执行策略提示，审批记录仍由工作代理在产物完成后写入，不代表状态脚本会凭空创作内容。

## 关键原则

- **证据优先**：找不到来源就降低断言强度或删除。
- **原创迁移**：复用留存机制，不复用表达和镜头。
- **先审后花**：批量图片、付费语音、渲染前报告数量和成本驱动因素。
- **项目可恢复**：保存状态和中间文件，失败从断点续做。
- **实际交付**：用户要求成片时，最终回复必须给真实文件链接和 QC 摘要，不能只给提示词。
- **能力诚实**：缺少浏览、生成、TTS 或 FFmpeg 时，明确哪一步受阻，保留已完成产物并给最短恢复方案。

## 示例触发

- “把《被讨厌的勇气》做成一分钟书单视频，先给我看文案再出图。”
- “分析这个爆款读书视频的结构，用《活着》原创改写，做成 36 镜的六分钟视频。”
- “继续昨天的书单项目，从第 17 个镜头恢复生成并重新合成。”
- “我有书摘、配音和 24 张图，帮我检查并导出可发布 MP4。”
