## 后端

- [x] 1. `assoc/srs.py`：盒子模型（1/2/4/8/16），纯函数
- [x] 2. `assoc/ai.py`：`assoc_entry(llm, word)` 一次生成完整 JSON + 解析校验
- [x] 3. `storage.py`：新增 `assoc_entries` / `assoc_srs` 表 + 读写方法
- [x] 4. `main.py`：`/api/assoc/*` 路由（entries/list/detail/generate/delete/review）
- [x] 5. 测试 `test_assoc.py`：srs 纯函数 + ai 可降级 + 服务规范化

## 前端

- [x] 6. `api.ts`：assoc 接口
- [x] 7. `views/AssocVocab.tsx`：学习/自测视图 + 词簇地图 + 词根星图 + 弹卡片 + 生成
- [x] 8. `App.tsx` 新增 tab + `NavIcon.tsx` 图标
- [x] 9. `styles.css`：词库样式

## 验证

- [x] 10. pytest（+9，262 passed，2 既有 report_metrics 失败）+ tsc + vite build
- [x] 11. Web 实测：生成新词 / 已存在跳转 / 详情含 srs / review 打分 / 非法词 400
