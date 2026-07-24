# AI 摄影师技术方案

| 项 | 内容 |
|----|------|
| 产品 | LoopAgent · AI 摄影师（选片顾问） |
| 版本 | v0.2-design |
| 对应需求 | [requirements.md](./requirements.md) v0.2 |
| QA 结论 | [qa.md](./qa.md)（2026-07-22 已按推荐答案全量拍板） |
| 状态 | **已确认**（选型锁定，可按 M1→M4 实现） |

---

## 1. 目标与原则

### 1.1 目标

在现有 MVP（多图选片 + 对话纠偏 + 账号级结构化画像）之上，提升：

1. **专业判断**：技术信号 + 相似聚类 + 可解释双评分。
2. **个人匹配**：场景化偏好、词表归一、稳定图片指代、A/B 学习与画像可视可改。

### 1.2 设计原则

| 原则 | 说明 |
|------|------|
| 效果优先 | 改动优先服务选片质量与「懂我」程度，不做评测集 / 隐私基建（本期 out of scope） |
| 真相源单一 | 审美主真相源为 `aesthetic_preferences`；`memory.*` 仅作自由笔记 |
| 确定性信号 + LLM 综合 | 清晰度/曝光/聚类等由工具给出；模型负责横向比较与叙事，不瞎编技术结论 |
| 可降级 | 技术分析 / 聚类失败时回退纯 Vision，并在回复中告知用户 |
| 本轮优先 | 用户本轮明确要求始终压过历史画像 |

---

## 2. 现状基线与缺口

### 2.1 已落地

- Console 多图上传（粘贴 / 拖拽 / 选择），附件为 base64 data URI；前端生成 UUID。
- Session Manager：`attachments_json` 落库；`load_history` 注入 Vision；`resolve_instructions` 自动注入账号画像。
- 角色与选片协议：[`base_system_prompt.md`](../../loop-agent-session-manager/app/base_system_prompt.md)。
- Core Tool Server：`photography.profile` / `photography.feedback`。
- 表：`aesthetic_preferences`、`photography_feedback`；`correction` 重置弱推断。
- 测试：[`test_photography_memory.py`](../../een/tests/test_photography_memory.py)。

### 2.2 相对 P1/P2 的缺口

| ID | 能力 | 现状 |
|----|------|------|
| F1 | 结构化双评分 | 仅协议层区分专业/个人；无强制数值分、无快照落库 |
| F2 | 技术分析 | 无工具；纯 Vision |
| F3 | 相似聚类 | 无工具；prompt 提及重复度 |
| F4 | 场景化偏好 | prompt 建议 `portrait_lighting`；无 `scene` 列 |
| F5 | 偏好归一化 | 仅 lower + 截断；无受控词表 |
| F6 | 稳定图片 ID | 前端有 UUID；注入/展示仍用消息内 `image-N` |
| F7 | A/B 反馈 | 无专用协议与 UI |
| F8 | 画像管理 UI | 无；无 delete/clear CRUD |
| F9 | 衰减 / 冲突 | `correction` 已有；无时间衰减 |

---

## 3. 总体架构

```mermaid
flowchart LR
  Console -->|upload base64 + id| SM
  SM -->|inject profile + labeled images| LLM
  LLM -->|invoke photography.*| CTS
  CTS -->|analyze cluster profile feedback| DB
  Console -->|profile CRUD A/B| SM_API
  SM_API --> DB
```

| 组件 | 职责 |
|------|------|
| **Console** | 上传；展示稳定 ID + 本批序号；A/B 附件多选；Chat 右栏画像面板 |
| **Session Manager (SM)** | `/send` 规范化稳定 ID；history 标签；画像注入与选片协议；账号画像 REST（给 UI） |
| **Core Tool Server (CTS)** | `photography.*`：画像、反馈、分析、聚类、归一化；与画像同域，避免跨服务大图 |
| **een SDK DB** | 模型与 CRUD；反馈聚合权重；场景唯一键 |

分析 / 聚类放在 **Core**（非 Misc）：与 `photography` 工具组一致，且后续若经 session 取附件，鉴权与账号上下文已在 CTS 工具链路内。

---

## 4. 已确认选型

下列选型已于 2026-07-22 按 [qa.md](./qa.md) 推荐答案全量拍板；实现按此推进。若变更须先更新 qa 结论再改本表。

| 议题 | 结论 | QA | 理由 |
|------|------|-----|------|
| 技术分析 | M2 本地确定性信号为主；人像闭眼等后续 Vision 结构化补丁 | Q1=C | 降低「瞎说」；个人场景免重依赖 |
| 聚类 | aHash/pHash + Hamming；保守阈值 | — | 无 embedding 基建；可调参 |
| 场景识别失败 | 默认 `other`，输出中声明，不打断确认 | Q3=A | 保流畅；用户可纠正 |
| 画像 UI | Chat 右侧栏 Tab：统计 / 审美画像 | Q4=A | 复用三栏布局；一期可用优先 |
| A/B UI | 消息附件多选（最多 2）+「对比这两张」→ 发用户消息；Agent 可文本询问，无专用卡片 | Q2=B | 贴合选片上下文 |
| 场景建模 | `scene` 独立列；唯一键 `(account_id, scene, dimension, value)`；旧数据 `global` | Q5=A | 查询与 UI 清晰，避免仅靠 dimension 前缀 |
| 双评分落库 | M1 prompt 强制数值；M2+ 可选 `photography.selection` 写 `scores_json` | Q6=C | 先可讨论，再可回溯 |
| analyze/cluster 入参 | 优先稳定 ID；CTS 可读当前 session 附件；未就绪时缩略图兜底（边长 ≤1024，timeout 60s） | Q7=C | 避免重复传大图 |
| 画像管理入口 | UI → SM REST；Agent 删除 → `photography.profile_delete` / clear | Q8=C | UI 不直连 Tool Server |

---

## 5. 数据模型

### 5.1 `aesthetic_preferences`（扩展）

现有字段保留：`dimension`、`value`、`score`、`confidence`、`evidence_weight`、`evidence_count`、`last_reason`、时间戳。

| 变更 | 说明 |
|------|------|
| 新增 `scene` | `String(32)`，枚举：`portrait` / `street` / `landscape` / `travel` / `food` / `other` / `global` |
| 唯一约束 | 由 `(account_id, dimension, value)` 改为 `(account_id, scene, dimension, value)` |
| 迁移 | 存量行 `scene='global'`；应用层写入时无场景则 `global` |

**维度约定**：`dimension` 为 aspect（如 `lighting`、`contrast`、`depth_of_field`），**不再**把场景塞进 dimension 前缀。展示/注入时可拼成 `{scene}:{dimension}` 便于阅读。

**注入策略**（`context_loader.resolve_instructions`）：

1. 若本轮已识别场景 S：注入 `scene=S` 的偏好 + `scene=global` 的弱回退（标注来源）。
2. 无场景：仅注入 `global` + 全部场景摘要（按 confidence 截断 top-N）。
3. F9 轻量衰减（读时，可不改库）：`confidence < 0.3` 且 `updated_at` 超过 N 天（建议 90）的项降权排序或标注「陈旧」。

### 5.2 `photography_feedback`（扩展，JSON 优先）

表结构可不强迁；扩展 `selection_context_json`：

```json
{
  "selected_images": ["img_a1b2c3d4"],
  "rejected_images": ["img_e5f6g7h8"],
  "scene": "portrait",
  "pair_comparison": {
    "winner": "img_a1b2c3d4",
    "loser": "img_e5f6g7h8",
    "user_reason": "更喜欢侧脸柔光"
  },
  "scores_json": {
    "img_a1b2c3d4": {"professional": 8.6, "personal": 9.1}
  },
  "clusters_json": {
    "clusters": [
      {"id": "c1", "members": ["img_...", "img_..."], "best": "img_..."}
    ]
  }
}
```

`signals_json` 中每条 signal 可带可选 `scene`（写入画像时落到行上）。

### 5.3 消息附件稳定 ID

`messages.attachments_json` / `pending_messages.attachments_json` 单项：

```json
{
  "type": "image",
  "id": "img_a1b2c3d4",
  "name": "IMG_001.jpg",
  "data": "data:image/jpeg;base64,...",
  "mime_type": "image/jpeg"
}
```

- Console 可继续生成 UUID；**SM `/send` 规范化**：若缺 `id` 或非 `img_` 前缀，则生成 `img_<8hex>`（UUID 去连字符取前 8 位亦可）。
- 同一会话内 ID 不复用；跨会话不要求全局唯一（指代范围是会话历史）。

### 5.4 CRUD 增量

| 函数 | 用途 |
|------|------|
| `list_aesthetic_preferences(..., scene=None)` | 可选场景过滤 |
| `delete_aesthetic_preference(account_id, id)` | 删单条 |
| `clear_aesthetic_preferences(account_id)` | 清空账号画像 |
| `update_aesthetic_preference(...)` | 手动纠正 score/value/scene（UI） |
| `list_photography_feedback(account_id, limit)` | 反馈时间线 |
| `get_session_attachment_by_stable_id(session_key, id)` | 供 analyze/cluster 取图 |

聚合权重保持：`inferred=0.5` / `explicit=2.0` / `correction=4.0`；冲突优先级：明确纠正 > 明确表达 > 弱推断；同强度以 `updated_at` 优先。

---

## 6. 工具设计

均挂 `photography` 工具组，注册于 Core Tool Server。

### 6.1 已有增强

#### `photography.profile`

- 可选参数：`scene`（过滤）。
- 返回增加 `scene`；说明 score/confidence 含义不变。

#### `photography.feedback`

| 参数变更 | 说明 |
|----------|------|
| `selected_images` / `rejected_images` | 优先稳定 ID（`img_*`）；兼容旧 `image-N`（仅当指「当前用户消息本批」时） |
| `scene` | 可选；写入 context 与各 signal |
| `pair_comparison` | 可选对象：winner / loser / user_reason |
| 写入前 | 对 `dimension`/`value` 做词表 normalize；同义合并到规范 value |

### 6.2 新增

#### `photography.analyze`（M2）

**入参**：`image_ids: list[str]`（稳定 ID）。CTS 可读当前 `session_key` 下 user 附件；若读附件未就绪，允许额外 `images: list[{id, data}]` 缩略图兜底（边长 ≤ 1024）。

**输出**（每图一条，JSON 文本）：

| 信号 | 算法（一期） | 用途 |
|------|--------------|------|
| `sharpness` | 灰度 Laplacian 方差 | 淘汰严重失焦 |
| `exposure` | 直方图高低端占比 | 过曝 / 欠曝惩罚 |
| `noise_estimate` | 高频残差简易估计 | 弱光参考 |
| `flags` | 如 `severe_blur` / `overexposed` | 给 LLM 的硬提示 |

**不做一期**：闭眼 / 表情（留 Vision 补丁或 M2.5）。

超时：60s。失败：`is_error=true` + 可读原因；Agent 降级纯 Vision。

#### `photography.cluster`（M2）

**入参**：同 analyze（稳定 ID 列表）。超时 60s。

**算法**：对缩略图算 pHash（或 aHash）；Hamming 距离 ≤ T（建议初始 T=8，可配置）合簇；簇内以 sharpness 最高者为 `best`（无 sharpness 则任意）。

**输出**：

```json
{
  "clusters": [
    {"id": "c1", "members": ["img_...", "img_..."], "best": "img_..."}
  ],
  "threshold": 8
}
```

协议：首选与备选默认覆盖不同簇，除非用户要求「只要这一动作最佳」。

#### `photography.selection`（M2+，可选）

记录一次正式选片快照：`primary`、`alternates`、`scores_json`、`clusters_json`、`scene`。可写入独立 feedback 事件或扩展 context，便于回溯。M1 不强制。

#### `photography.profile_delete` / `photography.profile_clear`（M4）

供 Agent 在用户口头要求「忘掉某条偏好 / 清空画像」时调用；与 SM REST 共用 CRUD。

### 6.3 词表归一（F5）

文件建议：`loop-agent-core-tool-server/app/services/tools/photography/vocab.yaml`。

结构示例：

```yaml
dimensions:
  lighting:
    canonical: [soft_light, hard_light, backlight, natural_light]
    aliases:
      natural_soft_light: soft_light
      soft: soft_light
  color:
    canonical: [high_saturation, low_saturation, warm_tone, cool_tone]
    aliases: {}
  # composition / emotion / depth_of_field / tone ...
```

规则：

1. dimension / value 先 lower + strip。
2. alias → canonical；未知 value 允许写入但标记 `unnormalized`（UI 可删）。
3. 冲突合并：同一 `(scene, dimension, canonical_value)` 走现有加权逻辑，不并列脏行。
4. system prompt 约束：优先规范 value，少发明一次性标签。

---

## 7. 稳定图片 ID 链路（F6）

```mermaid
sequenceDiagram
  participant UI as Console
  participant SM as SessionManager
  participant LLM as LLM
  participant CTS as CoreToolServer

  UI->>SM: send images with uuid or empty id
  SM->>SM: normalize to img_xxxxxxxx
  SM->>SM: persist attachments_json
  SM->>LLM: history label img_xx · 本批 image-N
  LLM->>CTS: feedback / analyze with img_xx
  UI->>UI: bubble shows img_xx and image-N
```

### 7.1 SM：`load_history` 标签

当前按单条消息内序号生成 `image-1`…。改为：

```text
[img_a1b2c3d4 · 本批 image-3 · IMG_001.jpg]
```

- Vision `image_url` 顺序与附件顺序一致。
- 「本批 image-N」仅便于人类口误；**工具与协议优先 `img_*`**。
- 跨消息指代：用户说「刚才那张 image-3」时，Agent 应结合历史稳定 ID 消歧；prompt 中明确「跨轮必须用稳定 ID」。

### 7.2 Console

- 预览与历史气泡：主标签 `img_xxxxxxxx`，副标签本批 `image-N`。
- React key 可用稳定 ID。
- 删除预览中某图只影响未发送批次序号，不影响已落库稳定 ID。

### 7.3 关键改动文件

- [`chat.py`](../../loop-agent-session-manager/app/api/chat.py)：规范化 `id`
- [`context_loader.py`](../../loop-agent-session-manager/app/services/context_loader.py)：标签格式
- [`MessageInput.tsx`](../../loop-agent-console/src/pages/ChatPage/MessageInput.tsx) / [`MessageItem.tsx`](../../loop-agent-console/src/pages/ChatPage/MessageItem.tsx)：展示
- [`base_system_prompt.md`](../../loop-agent-session-manager/app/base_system_prompt.md)：协议改引用稳定 ID

---

## 8. 选片协议增强（F1 + 聚类摘要）

在 `base_system_prompt.md` 中把正式选片输出升级为：

1. **首选**：稳定 ID + 本批友好序号  
2. **专业质量分** / **个人匹配分**（建议 0–10，一位小数）  
3. **冲突说明**（两分不一致时必填；一致可省略）  
4. **专业判断**：2～4 条可观察依据；若调用过 analyze，须引用对应图片的技术信号  
5. **个人匹配**：引用哪些画像项；无画像或低置信度则声明「以专业质量为主」  
6. **备选**：最多 2，尽量不同簇  
7. **聚类摘要**：若调用过 cluster，列出各组与组内最佳  

输出示意：

```text
首选：img_a1b2c3d4（本批 image-3）
专业质量：8.6
个人匹配：9.1
理由：…
备选：img_e5f6g7h8（本批 image-1，更适合…）
聚类：组 c1 = img_…/img_…，组内最佳 img_…
```

推荐工具顺序（Agent 行为约定，非硬状态机）：

```text
多图选片 →（可选）cluster → analyze（候选或全组）→ 综合打分输出
         → 用户纠正 / A·B → feedback → 按需重选
```

---

## 9. Console 与 SM API

### 9.1 M1：稳定 ID 展示

见 §7.2；无新路由。

### 9.2 M4：审美画像面板

入口：Chat 页右侧栏 Tab（与现有 `StatsPanel` 并列）。

能力：

| 能力 | 行为 |
|------|------|
| 查看 | 列表：scene、dimension、value、score、confidence、last_reason、updated_at |
| 纠正 | 改 score 方向或 value；走 REST update |
| 删除单条 / 清空 | REST delete / clear |
| 时间线（可选） | 最近 N 条 `photography_feedback` |

### 9.3 M4：A/B UI

- 在含附件的消息上进入「对比模式」：最多勾选 2 张。
- 点击「对比这两张」发送用户消息，建议固定前缀便于 Agent 识别，例如：

```text
[pair_compare] 我更想比较 img_aaa 与 img_bbb。请帮我对比，并在我选定后记录反馈。
```

- 用户随后说「更喜欢 A / img_aaa」时，Agent 必须调 `photography.feedback`，填 `pair_comparison`，source 以 `explicit` 为主。
- Agent 犹豫时可在文本中主动问成对选择；频率克制，不连环追问。

### 9.4 SM REST（给 Console）

建议挂在 Session Manager（已有账号/会话鉴权上下文），避免 Console 调 Tool Server invoke：

| 方法 | 路径（建议） | 说明 |
|------|--------------|------|
| GET | `/api/v1/accounts/{id}/aesthetic-preferences` | 列表；query `scene` |
| PATCH | `/api/v1/accounts/{id}/aesthetic-preferences/{pref_id}` | 手动纠正 |
| DELETE | `/api/v1/accounts/{id}/aesthetic-preferences/{pref_id}` | 删单条 |
| DELETE | `/api/v1/accounts/{id}/aesthetic-preferences` | 清空 |
| GET | `/api/v1/accounts/{id}/photography-feedback` | 最近反馈 |

权限：仅账号本人（或现有 admin 约定）。手动纠正后，下一轮 `resolve_instructions` 立即读到新画像。

---

## 10. 场景化偏好（F4）行为

| 步骤 | 行为 |
|------|------|
| 识别 | 选片时由模型判断场景枚举；失败 → `other` 并声明 |
| 写入 | feedback / 手动 UI 带 `scene`；用户说「以后都不要」→ 写 `global` 或各场景 correction（按用户原话） |
| 应用 | 当前场景偏好优先，再回退 `global`；禁止把人像纠正默认写到街拍 |
| 串味防护 | CRUD 与工具均以 `(scene, dimension, value)` 定位 |

---

## 11. 里程碑与改动面

对齐需求 §9；评测集不做，按需求 §8 手测验收。

### M1 — F1 + F6（双评分协议 + 稳定 ID）

| 区域 | 改动 |
|------|------|
| SM | `/send` 规范化 `id`；`load_history` 标签；`base_system_prompt.md` 双分 + 稳定 ID |
| Console | 气泡/预览展示 `img_*` + `image-N` |
| 测试 | 附件 ID 规范化单测（可选） |

**验收**：选片同时给出两分且冲突有说明；跨轮可用稳定 ID 指代。

### M2 — F2 + F3（技术分析 + 聚类）

| 区域 | 改动 |
|------|------|
| CTS | `photography.analyze` / `photography.cluster`；Pillow/numpy（或等效）依赖 |
| SM | 工具白名单追加；prompt 约定先 cluster/analyze |
| SDK | 按稳定 ID 取附件（若采用服务端读图） |
| 可选 | `photography.selection` 落 scores/clusters |

**验收**：模糊/过曝影响专业分或淘汰理由；连拍首选与备选默认不同簇；工具失败可降级。

### M3 — F4 + F5（场景 + 词表）

| 区域 | 改动 |
|------|------|
| SDK | `scene` 列、唯一键迁移、CRUD |
| CTS | feedback/profile 支持 scene；`vocab.yaml` + normalize |
| SM | 注入按场景优先 + global 回退 |

**验收**：人像/街拍分存分用；同义 value 合并为规范项。

### M4 — F7 + F8 + F9（A/B + 画像 UI + 轻量衰减）

| 区域 | 改动 |
|------|------|
| Console | 右栏画像面板；附件对比多选 |
| SM | 画像 REST；注入读时衰减排序 |
| CTS | `profile_delete` / `profile_clear`；feedback 的 `pair_comparison` |
| SDK | delete/clear/update/list feedback |

**验收**：A/B 后画像可解释更新；面板可查/删/清空/纠正且下轮生效。

---

## 12. 非功能与降级

| 类别 | 方案要点 |
|------|----------|
| 可解释性 | 协议强制可观察依据；引用 analyze 信号时带稳定 ID |
| 稳定性 | 相同输入 + 相同画像 → 推荐大体稳定；聚类阈值配置化 |
| 延迟 | ≤20 张：analyze + cluster 在可接受交互内；缩略图边长 ≤1024；工具 timeout 60s；超时由 Agent 降级 |
| 可进化 | 纠正后必须 feedback + 重选体现纠正点 |
| 容错 | 工具失败不阻断选片；告知「本次未使用技术分析/聚类」 |
| Token | 大组后续可先 cluster 再对代表图精评（本期可文档约定，不强制实现抽样） |

依赖建议（CTS）：`Pillow` + `numpy` 即可完成 sharpness/exposure/pHash；不引入重型 CV 服务。

---

## 13. 风险与缓解

| 风险 | 缓解 |
|------|------|
| 纯 LLM 技术判断漂移 | M2 确定性工具；LLM 只综合 |
| 聚类误合 / 误分 | 保守阈值；用户可说「这组其实不一样」→ 不强制同簇 |
| 词表过粗或过细 | 小词表起步；未知值可写但 UI 可删 |
| 多图 Vision token 膨胀 | 先聚类再精评（约定）；缩略图策略后置 |
| 模型漏调 feedback | 协议 + A/B 显性交互；UI 手动改画像兜底 |
| CTS 读附件权限缺失 | 一期 analyze/cluster 接受缩略图参数兜底（见 qa Q7） |
| 唯一键迁移 | SQLite/MySQL 迁移脚本；存量填 `global` |

---

## 14. 与需求开放问题的对应

需求 §11 四问及延伸问题已全部拍板，见 §4 与 [qa.md](./qa.md)（状态：已关闭）。

| 需求 §11 | 结论 |
|----------|------|
| 技术分析路径 | 混合，本地优先（Q1=C） |
| A/B UI | 附件多选 +「对比这两张」（Q2=B） |
| 场景识别失败 | 默认 `other` 并声明（Q3=A） |
| 画像 UI | Chat 右栏 Tab（Q4=A） |

---

## 15. 修订记录

| 日期 | 版本 | 说明 |
|------|------|------|
| 2026-07-22 | v0.2-design | 首版技术方案；对齐 requirements v0.2 与 MVP 代码现状 |
| 2026-07-22 | v0.2-design | QA 按推荐答案全量拍板；选型锁定；补充 Q7 边长/timeout |
