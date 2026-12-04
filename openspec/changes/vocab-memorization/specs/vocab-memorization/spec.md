# vocab-memorization

## ADDED Requirements

### Requirement: 3000 词库资产
系统 SHALL 提供约 3000 个「真实英语交流常用词汇」的静态词库，每词含音标、中文释义、词性、频率排名、真实例句、词根拆分、AI 记忆口诀与词源故事。

#### Scenario: 词条字段完整
- **WHEN** 加载 `app/seed/words.json`
- **THEN** 每词含 `word/ipa/zh/pos/freq/example/example_zh/root/root_meaning/prefix/suffix/breakdown/mnemonic/etymology/difficulty` 字段
- **AND** `word` 全局唯一，`freq` 在 1..3000 区间

#### Scenario: 离线可用
- **WHEN** 未配置 LLM 模型
- **THEN** 学习/复习照常从静态词库取词，不依赖在线生成

### Requirement: 词根库与家族归簇
系统 SHALL 提供词根库 `app/seed/roots.json`（root/meaning/family/examples），并把词库按词根归簇，支持按词根家族学习。

#### Scenario: 词根家族查询
- **WHEN** 用户请求某词根（如 `spect`）
- **THEN** 返回该词根含义、家族词列表（inspect/respect/prospect/spectator…）与示例

#### Scenario: 家族学习顺序
- **WHEN** 用户按词根家族学习新词
- **THEN** 同一家族的新词优先连续出现，学完一家族给总结卡

### Requirement: 科学间隔重复（SM-2 简化）
系统 SHALL 为每个已学单词维护间隔重复状态（`interval`/`ease`/`reps`/`lapses`/`due_at`/`state`），答对延长间隔、答错重置。

#### Scenario: 答对延长间隔
- **WHEN** 用户自评「良好/轻松」
- **THEN** `reps+1`、`interval` 按 `interval * ease` 增长、`due_at` 推迟
- **AND** 间隔梯度沿 1→3→7→15→30→60→90 天推进，上限 90 天

#### Scenario: 答错重置
- **WHEN** 用户自评「忘记」
- **THEN** `lapses+1`、`interval` 重置为 1 天、`ease` 减 0.2（下限 1.3）、`reps` 归零

#### Scenario: 掌握判定
- **WHEN** 某词 `reps >= 6` 且 `interval >= 30`
- **THEN** `state` 置为 `mastered`，不再进入到期复习队列

### Requirement: 每日学习计划
系统 SHALL 在进入「单词」页时生成当日计划：到期复习优先，再补足每日新词配额（默认 20，可配）。

#### Scenario: 到期复习优先
- **WHEN** 存在 `due_at <= now` 的复习词
- **THEN** 计划中到期复习词排在前面
- **AND** 到期词不足时才引入新词

#### Scenario: 新词配额
- **WHEN** 当日新词已学数量 < 每日配额（默认 20）
- **THEN** 按词根家族顺序引入未学新词，直至达到配额
- **AND** 已学/已掌握词不再作为新词引入

### Requirement: 复习提交与自评
系统 SHALL 接收用户对单词的 4 档自评（忘记/困难/良好/轻松），据此更新 SRS 状态。

#### Scenario: 提交自评
- **WHEN** 用户对某词提交「忘记」
- **THEN** 该词进入重学流程（interval 重置、次日再次到期）

#### Scenario: 主动回忆交互
- **WHEN** 展示复习卡
- **THEN** 先显示英文（词 + 发音），用户主动回忆中文后再揭晓释义与例句，而非直接展示

### Requirement: 进度统计
系统 SHALL 提供学习进度统计：已学总数、复习中、已掌握、词根家族进度、每日新增/复习量。

#### Scenario: 统计口径
- **WHEN** 用户查看进度
- **THEN** 返回 `{learned, reviewing, mastered, total, roots_progress, today_new, today_reviewed}`

### Requirement: 前端一级导航「单词」
系统 SHALL 提供独立一级导航「单词」，与「背诵」平级，随时进入退出，不占「今日 1 小时」进度。

#### Scenario: 进入单词页
- **WHEN** 用户点击左侧「单词」
- **THEN** 打开单词页，显示当日计划（到期复习 + 新词）、词根浏览入口、进度统计

### Requirement: 独立数据域隔离
系统 SHALL 将单词记忆数据存储在 profile 独立域 `words`，与现有听力 `vocab` 四态完全隔离，互不污染。

#### Scenario: 数据隔离
- **WHEN** 单词学习状态更新
- **THEN** 仅写 `profile.words`，不改变 `profile.domains[*].vocab` 的四态

### Requirement: AI 记忆增强（语境卡 / 词根串讲 / 动态记忆钩子）
系统 SHALL 提供 AI 生成的记忆增强内容，帮助用户快速记忆；未配置 LLM 时静默降级（返回空、前端隐藏），不影响基础学习。

#### Scenario: 语境卡
- **WHEN** 学习卡揭晓释义
- **THEN** 展示一段 3-4 句英文真实对话，把该词自然嵌入（词不离句）
- **AND** 提供「查看中文」翻译（复用现有翻译端点）

#### Scenario: 词根串讲
- **WHEN** 用户进入某词根家族
- **THEN** 展示中文「词根故事」：解释词根来源、逐个推导家族词、结尾给记忆口诀

#### Scenario: 动态记忆钩子
- **WHEN** 用户自评「忘记」或「困难」
- **THEN** 展示一个换角度的记忆钩子（音近/形近/场景/拆分联想）
- **AND** 内容与静态口诀不同，针对「记不住」场景

#### Scenario: 可降级
- **WHEN** 未配置 LLM 或调用失败
- **THEN** 上述区块返回空、前端隐藏，SRS 学习流程不受影响

### Requirement: Manbo 英文讲解
系统 SHALL 在学习卡提供「让 Manbo 讲」按钮，由 Manbo 用简单英语实时讲解单词，全英文、点看中文翻译。

#### Scenario: 触发讲解
- **WHEN** 用户点击「让 Manbo 讲」
- **THEN** 生成英文讲解（简单英语、受控词汇），经 TTS 朗读
- **AND** 展示讲解文本，可「查看中文」翻译、可再次播放

#### Scenario: 讲解内容
- **WHEN** 讲解生成
- **THEN** 包含：简单英文释义、一个简短例句、可选词根提示
- **AND** 只用基础英语词汇（不说中文），语气温暖鼓励

### Requirement: 客观掌握测试（4 选 1）
系统 SHALL 通过客观测试判定掌握程度，而非用户主观自评；AI 生成干扰项，本地降级兜底。

#### Scenario: 新词当堂测试
- **WHEN** 用户学完新词（揭晓释义后）
- **THEN** 需完成 1 道「看英选中」选择题，系统判对错后进入下一词

#### Scenario: 到期复习测试
- **WHEN** 单词到期进入复习
- **THEN** 直接进入 4 选 1 测试（不先揭晓释义），答后揭晓答案与释义

#### Scenario: 客观判分映射
- **WHEN** 用户作答
- **THEN** 答对且反应快（<1.2s）→ easy；答对 → good；答错 → again
- **AND** 反应时间由系统测量，更新 SM-2 不依赖用户主观

#### Scenario: AI 干扰项
- **WHEN** 生成选择题
- **THEN** 干扰项由 AI 生成（与正确释义语义相近、有区分度）
- **AND** LLM 不可用时降级为词库同词性词释义

### Requirement: 多题型客观测试与轮换
系统 SHALL 提供 4 种客观测试题型（看英选中 / 看中选英 / 听音辨义 / 拼写填空），复习时随机轮换。

#### Scenario: 看中选英
- **WHEN** 出「看中选英」题
- **THEN** 显示中文释义，4 个英文选项（AI 生成形近/同根干扰词，如 adapt 干扰 adopt/adapter/adept）

#### Scenario: 听音辨义
- **WHEN** 出「听音辨义」题
- **THEN** 只播放发音（不显示英文拼写），4 个中文选项

#### Scenario: 拼写填空
- **WHEN** 出「拼写填空」题
- **THEN** 显示中文释义 + 发音，用户输入英文拼写，系统判对错

#### Scenario: 题型轮换
- **WHEN** 到期复习
- **THEN** 随机从 4 种题型中选一种；新词当堂测固定为看英选中
