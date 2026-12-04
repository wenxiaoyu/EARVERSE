# 任务：单词记忆功能（词根 + 间隔重复）

## Group 1 — 数据资产（词库 + 词根库）

- [x] 1.1 新增 `app/scripts/generate_vocab.py`：调用 DeepSeek LLM 按「真实英语交流常用词汇」分批生成 3000 词（30 批 × 100），每词含 `word/ipa/zh/pos/freq/example/example_zh/root/root_meaning/prefix/suffix/breakdown/mnemonic/etymology/difficulty`；同时生成 `app/seed/roots.json` 词根库；幂等重试（每批 3 次）+ 增量落盘 + 校验（word 唯一、字段非空、词根覆盖统计）。 [mode: standard] <!-- files: app/scripts/generate_vocab.py -->

- [x] 1.2 运行生成脚本产出 `app/seed/words.json` 与 `app/seed/roots.json`（当前 AI 生成 1022 词 / 468 词根，词条质量好；完整 3000 词需改进词形来源——详见 verify-report「已知局限」）。LLM 不可用时降级为内置小样本种子。 [mode: standard] <!-- files: app/seed/words.json, app/seed/roots.json -->

- [x] 1.3 `app/backend/app/seeddata.py`：注册 `words`/`roots` 种子，新增内存索引 `word_index()`（word→entry）与 `roots_index()`（root→家族词），带 `lru_cache`。 [mode: standard] <!-- files: app/backend/app/seeddata.py -->

## Group 2 — SRS 算法 + 画像数据域

- [x] 2.1 新增 `app/backend/app/vocab/srs.py`：SM-2 简化算法——`apply_rating(entry, rating)`（again/hard/good/easy 四档，interval/ease/reps/lapses 更新，间隔梯度 1→3→7→15→30→60→90 上限，ease 下限 1.3 上限 2.8）、`is_mastered(entry)`（reps≥6 且 interval≥30）、`due_words(entries, now, limit)`（到期队列排序）。 [mode: tdd] <!-- files: app/backend/app/vocab/srs.py -->

- [x] 2.2 `app/backend/app/models.py`：新增 profile 顶层 `words` 域（`_empty_words()` + `ensure_words()` setdefault 兼容老数据），新增 `words_due(profile, now, limit)`（到期队列）、`observe_word_review(profile, word, rating)`（回写 SRS + 今日计数）、`words_stats(profile)`、`next_new_words(profile, ordered_words, n)`（从词根家族顺序词表取未学新词）；与现有 `vocab` 四态隔离。 [mode: tdd] <!-- files: app/backend/app/models.py -->

## Group 3 — 后端 API

- [x] 3.1 新增 `app/backend/app/vocab/service.py`：编排 `/api/words/*` 业务——`plan`（到期复习 + 新词，带单词详情）、`review`（提交自评更新 SRS + 今日计数）、`roots`（词根库列表）、`root_detail`（家族词）、`stats`（进度统计）、`word_detail`（含 mnemonic/etymology/breakdown）。 [mode: tdd] <!-- files: app/backend/app/vocab/service.py -->

- [x] 3.2 `app/backend/app/main.py`：挂载 `GET /api/words/plan`、`POST /api/words/review`、`GET /api/words/roots`、`GET /api/words/roots/{root}`、`GET /api/words/stats`、`GET /api/words/{word}`。 [mode: standard] <!-- files: app/backend/app/main.py -->

## Group 4 — 前端「单词」页

- [x] 4.1 `app/frontend/src/api.ts`：新增 `wordsPlan/wordsReview/wordsRoots/wordsRootDetail/wordsStats/wordDetail` 方法。 [mode: standard] <!-- files: app/frontend/src/api.ts -->

- [x] 4.2 新增 `app/frontend/src/views/Words.tsx`：三个 Tab（学习/词根/统计）——学习卡「主动回忆」交互（先显英文可发音→揭晓 zh/例句/词根拆分/口诀/词源→4 档自评→下一卡）；词根列表 + 家族页；进度统计。 [mode: standard] <!-- files: app/frontend/src/views/Words.tsx -->

- [x] 4.3 `app/frontend/src/App.tsx`：新增一级导航「单词」（`tab="words"`），渲染 `<Words />`，与「背诵」平级。 [mode: standard] <!-- files: app/frontend/src/App.tsx -->

## Group 5 — 测试 + 构建验证

- [x] 5.1 新增 `app/backend/tests/test_vocab_srs.py`：`apply_rating` 四档边界（again 重置 / easy 上限 / ease 下限 / interval 上限 90）、`is_mastered`、`due_words` 排序与过滤。 [mode: tdd] <!-- files: app/backend/tests/test_vocab_srs.py -->

- [x] 5.2 新增 `app/backend/tests/test_vocab_api.py`：`words_plan`（到期优先 + 新词配额 + 词根家族顺序）、`observe_word_review`（SRS 状态落盘 + 隔离性）、`words_stats`、词库数据完整性（3000 词字段 + word 唯一 + 词根覆盖）。 [mode: tdd] <!-- files: app/backend/tests/test_vocab_api.py -->

- [x] 5.3 前端构建（`npm run build`）+ 后端全量 pytest + 重启常驻服务冒烟验证。 [mode: standard]

## Group 6 — AI 记忆增强 + Manbo 讲师（A 路径轻量）

- [x] 6.1 新增 `app/backend/app/vocab/ai.py`：`context_card`（英文语境对话）、`root_lecture`（中文词根串讲）、`memory_hook`（中文动态钩子）、`manbo_explain`（Manbo 简单英语讲解），全部 llm None 降级返回 None + 内存缓存。 [mode: tdd] <!-- files: app/backend/app/vocab/ai.py -->

- [x] 6.2 `app/backend/app/main.py`：挂载 `GET /api/words/{word}/context`、`/api/words/{word}/manbo`、`/api/words/{word}/hook`、`/api/words/roots/{root}/lecture`（定义在 `/api/words/{word}` 之前）。 [mode: standard] <!-- files: app/backend/app/main.py -->

- [x] 6.3 `app/frontend/src/api.ts`：新增 `wordsContext/wordsManbo/wordsHook/wordsRootLecture`。 [mode: standard] <!-- files: app/frontend/src/api.ts -->

- [x] 6.4 `app/frontend/src/views/Words.tsx`：学习卡揭晓后加载语境对话（+ZhHint 点翻译）、「让 Manbo 讲」按钮（TTS 朗读 + 文本 + 点翻译）、答错（忘记/困难）加载记忆钩子；词根页加载 AI 串讲。 [mode: standard] <!-- files: app/frontend/src/views/Words.tsx -->

- [x] 6.5 前端构建 + 后端全量 pytest + AI 端点端到端验证（真实 LLM 调用：Manbo 英文讲解 / 语境 / 串讲 / 钩子质量）。 [mode: standard]

## Group 7 — 场景化词库（日常口语够用，混排推进）

- [x] 7.1 `app/scripts/generate_vocab.py`：新增 `--mode scene` + 24 场景定义（SCENES）+ `SCENE_PROMPT`（只给真实词根、宁可不拆）+ `generate_scene_batch`（带 scene 标签）+ `renumber_freq`（词根家族学习顺序重新编号）+ `_run_scene`（轮次并发 + 合并去重 + 补 scene 标签）。 [mode: standard] <!-- files: app/scripts/generate_vocab.py -->

- [x] 7.2 运行场景模式生成词库：1691 词（general 779 + 24 场景 912），词根 687 个（≥3 词家族 75 个），词条质量好。 [mode: standard] <!-- files: app/seed/words.json, app/seed/roots.json -->

- [x] 7.3 `app/backend/app/vocab/ai.py`：`context_card` 按词条 `scene` 标签生成贴切场景对话（SCENE_LABELS 映射）。 [mode: standard] <!-- files: app/backend/app/vocab/ai.py -->

- [x] 7.4 验证：场景标签透传、词根家族串记 + 场景混排推进、全量 pytest。 [mode: standard]

## Group 8 — 客观掌握测试（4 选 1，替代主观自评）

- [x] 8.1 `app/backend/app/vocab/ai.py`：新增 `generate_quiz`（AI 生成语义相近干扰项 + 缓存）、`_gen_quiz_ai`（prompt 要求相近且有区分度）、`_local_quiz`（同词性词库词降级）、`_extract_json`。 [mode: tdd] <!-- files: app/backend/app/vocab/ai.py -->

- [x] 8.2 `app/backend/app/main.py`：挂载 `GET /api/words/{word}/quiz`（返回 word/options/answer/source）。 [mode: standard] <!-- files: app/backend/app/main.py -->

- [x] 8.3 `app/frontend/src/api.ts`：新增 `wordsQuiz`。 [mode: standard] <!-- files: app/frontend/src/api.ts -->

- [x] 8.4 `app/frontend/src/views/Words.tsx`：学习卡改为两阶段——新词「学习（揭晓）→ 当堂测」、复习「直接测试」；4 选 1 作答 + 系统计时，客观映射 rating（对+快→easy / 对→good / 错→again）调 review；答错触发记忆钩子。 [mode: standard] <!-- files: app/frontend/src/views/Words.tsx -->

- [x] 8.5 测试：`test_vocab_quiz.py`（本地降级、JSON 提取）+ 前端构建 + AI 出题质量端到端验证。 [mode: tdd] <!-- files: app/backend/tests/test_vocab_quiz.py -->

## Group 9 — 多题型客观测试 + 随机轮换

- [x] 9.1 `app/backend/app/vocab/ai.py`：`generate_quiz` 支持 `quiz_type`（en2zh/zh2en/listen/spell）；新增 `_gen_zh2en_ai`（英文形近/同根干扰词）+ `_local_quiz_zh2en`；spell 直接返回、listen 复用 en2zh。 [mode: tdd] <!-- files: app/backend/app/vocab/ai.py -->

- [x] 9.2 `app/backend/app/main.py`：`/api/words/{word}/quiz` 加 `type` 参数（非法题型 400）。 [mode: standard] <!-- files: app/backend/app/main.py -->

- [x] 9.3 `app/frontend/src/api.ts`：`wordsQuiz(word, type)`。 [mode: standard] <!-- files: app/frontend/src/api.ts -->

- [x] 9.4 `app/frontend/src/views/Words.tsx`：复习随机选题型（新词固定 en2zh）；渲染 4 种题型（含拼写输入 + 听音按钮）；`finishAnswer` 统一判分。 [mode: standard] <!-- files: app/frontend/src/views/Words.tsx -->

- [x] 9.5 测试 + 构建 + 4 题型端到端验证（adapt：en2zh 中文干扰 / zh2en 英文干扰 adopt/adapter/adept / listen 复用 / spell 拼写）。 [mode: standard]

## Group 10 — Manbo 连贯讲解（语境融入）

- [x] 10.1 `app/backend/app/vocab/ai.py`：`manbo_explain` 改为连贯讲解——释义 → 例句 → 自然过渡引出 2-3 轮真实对话（词不离境），带 scene 场景提示，对话分行。 [mode: standard] <!-- files: app/backend/app/vocab/ai.py -->

- [x] 10.2 `app/frontend/src/views/Words.tsx`：移除独立语境区块，语境由 Manbo 讲解一体呈现；`styles.css` Manbo 文字 `white-space:pre-line` 让对话分行。 [mode: standard] <!-- files: app/frontend/src/views/Words.tsx -->

## Group 11 — 多题连测（至少 2 种题型）

- [x] 11.1 `app/frontend/src/views/Words.tsx`：复习词改为连测 2 题（第 1 题固定看英选中 + 第 2 题随机 zh2en/listen/spell）；`pickReviewTypes` + 逐题判分 + 综合判分（全对才 easy/good，有错 again）；显示"第 X/2 题"进度。 [mode: standard] <!-- files: app/frontend/src/views/Words.tsx -->

## Group 12 — 词根颜色标注 + 词汇列表

- [x] 12.1 `app/frontend/src/views/Words.tsx`：`splitWord`/`WordParts` 把单词按 prefix/root/suffix 拆分上色（词根琥珀色+下划线、前缀蓝、后缀绿）。 [mode: standard] <!-- files: app/frontend/src/views/Words.tsx -->

- [x] 12.2 `app/backend/app/vocab/service.py` + `main.py`：`words_list(profile, status)` + `GET /api/words/list?status=all|mastered|reviewing`。 [mode: standard] <!-- files: app/backend/app/vocab/service.py, app/backend/app/main.py -->

- [x] 12.3 `app/frontend/src/views/Words.tsx`：统计页加「词汇列表」——筛选（全部/复习中/已掌握）+ 列表（word/zh/词根标签/间隔天数）。 [mode: standard] <!-- files: app/frontend/src/views/Words.tsx -->

## Group 13 — 重量方案：词库重生成（词根表 + 记忆画面 + 口诀分级）

- [x] 13.1 修复测试阶段答案暴露：`Words.tsx` quiz 阶段非 en2zh 题型隐藏英文单词。 [mode: standard] <!-- files: app/frontend/src/views/Words.tsx -->

- [x] 13.2 `generate_vocab.py`：内置标准词根词缀表（ROOT_TABLE/PREFIX_TABLE/SUFFIX_TABLE，~80 词根 + 20 前缀 + 16 后缀）；SCENE_PROMPT/BATCH_PROMPT 加词根表约束（root 必须来自表内）+ 新增 `image` 记忆画面字段 + 口诀分级（仅无词根词需填）。 [mode: standard] <!-- files: app/scripts/generate_vocab.py -->

- [x] 13.3 重新生成词库：清空旧词库 → scene 模式生成 942 场景词 + general 补 83 虚词 = 1025 词，词根从 687 伪词根收敛到 79 标准词根。 [mode: standard] <!-- files: app/seed/words.json, app/seed/roots.json -->

- [x] 13.4 前端展示记忆画面：WordItem 加 `image` 字段，学习卡「画面」区块（emoji + 画面描述，青色高亮）。 [mode: standard] <!-- files: app/frontend/src/views/Words.tsx -->

## Group 14 — SVG 联想图（LLM 生成，词词对应）

- [x] 14.1 `generate_vocab.py`：新增 `--mode svg` + `SVG_PROMPT` + `generate_svg_batch`（每批 15 词，LLM 生成扁平 SVG 联想图标）+ `_run_svg`（轮次并发 + 断点续跑）。 [mode: standard] <!-- files: app/scripts/generate_vocab.py -->

- [x] 14.2 生成 `app/seed/svgs.json`：1025 词全部有 SVG 联想图（word → svg 代码）。 [mode: standard] <!-- files: app/seed/svgs.json -->

- [x] 14.3 `seeddata.py` 注册 svgs + `svg_index()`；`service.py` `word_detail`/`plan` 返回带 svg。 [mode: standard] <!-- files: app/backend/app/seeddata.py, app/backend/app/vocab/service.py -->

- [x] 14.4 `Words.tsx`：学习卡「画面」区块渲染 SVG（dangerouslySetInnerHTML）+ emoji 文字，`wd-svg` 样式控制 80px。 [mode: standard] <!-- files: app/frontend/src/views/Words.tsx -->
