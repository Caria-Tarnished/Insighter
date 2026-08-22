# 项目进度记录

## 项目速览

- **项目类型**：Web 应用（FastAPI 后端 + Streamlit 前端）
- **技术栈**：Python 3.11+, FastAPI 0.115, Streamlit 1.39, LangChain 0.3, LangGraph 0.2, bilibili-api-dev 16.2.0b1
- **核心入口**：
  - 后端：`app/server.py`（FastAPI 服务，端口 8001）
  - 前端：`app/client.py`（Streamlit 界面，端口 8501）
- **运行 / 测试**：
  - 启动后端：`python app/server.py`
  - 启动前端：`streamlit run app/client.py`
  - 运行测试：`python -m unittest discover -s tests`
- **目录速记**：
  - `app/` — 前后端应用代码
  - `bilibili_tools/` — B 站 API 封装层（视频详情、排行榜数据）
  - `tests/` — 单元测试
  - `utils/` — LangGraph 工作流构建

> 本文档按时间倒序记录，最新改动在最上方。

---

## 变更记录

### 2026-08-22 · 优化关注分区卡片布局：固定大小与右侧 × 号对齐

**状态**：✅ 已完成（单元测试通过，UI 代码与 CSS 已更新）
**范围**：分支 `main`｜涉及 `app/client.py`｜未提交

#### 本次目标

用户需要优化热度分区卡片按钮的排版布局：
1. 保证每个卡片拥有固定统一的大小，不再随关注数量变化而缩放变形。
2. 将每个卡片的 `×`（取消关注）按钮规整放置在分区卡片右侧。
3. 保持拉取排行榜与多选添加关注等原有功能完整无损。

#### 改动明细

- **`app/client.py`**：
  - 重构关注分区卡片渲染逻辑：采用固定每行 5 列 (`COLS_PER_ROW = 5`) 的稳定网格分行布局。
  - 单个卡片容器内采用 `[0.76, 0.24]` 比例的内嵌双列布局，左侧为分区名主按钮，右侧为小巧的 `×` 移除按钮。
  - 优化 CSS 样式：定义 `div[class*="st-key-rank_card_"]` 固定高度（46px）、统一卡片边框、背景及鼠标悬浮状态，废弃原来不稳定的 absolute overlay 机制。
  - 补充关键逻辑的中文注释。

---

### 2026-08-21 · 修复分区排行榜数据源失效 + 重新设计分区卡片 UI

**状态**：?? 已完成但未完整验证（前端卡片布局已验证编译通过，实际运行效果待用户确认）
**范围**：分支 `main`｜涉及 5 个文件（3 个修改 + 2 个新建）｜未提交

#### 本次目标

用户发现分区排行榜功能返回的数据时间停留在 2025 年 3-4 月，且前端卡片样式过于简陋。经排查，B 站官方排行榜接口（`bilibili_api.rank.get_rank` 和 `video_zone.get_zone_top10`）均已在服务端冻结，不再更新。需要切换到仍然活跃的数据源，并重新设计分区卡片 UI，使其更简洁、易用。

#### 改动明细

- **`bilibili_tools/get_rank.py`**（新建，174 行）

  - `_get_hot_pool(now_ts)` — 新增。从 `bilibili_api.hot.get_hot_videos` 顺序抓取 8 页（约 400 条）全站热门视频，10 分钟缓存。注意：必须顺序请求，并发会导致返回重复数据（实测并发仅返回 60 条不重复）。
  - `get_category_rank(category, day, now_ts)` — 新增。从共享池按 `CATEGORY_TID_MAP` 精确过滤分区（tid 匹配），按 `day` 参数筛选发布时间，按播放量降序返回。
  - `aggregate_by_subcategory(records)` — 保留原逻辑，按 `tname` 聚合子分类热度。
  - `CATEGORY_LABELS` — 字典，21 个分区的键值映射（移除了 `all`、`original`、`rookie`，因为无法映射到 tid）。
  - `CATEGORY_TID_MAP` — 字典，每个分区键对应一组 tid（父分区 + 所有子分区），从 `video_zone.get_zone_list()` 提取的 B 站分区树。
  - `ALLOWED_DAY_WINDOWS` — 元组 `(3, 7, 30)`，支持的时间窗口。
  - `RankVideoRecord` — TypedDict，新增 `tid: int` 字段。
  - **设计决策**：
    - 放弃 `bilibili_api.rank.get_rank`：实测返回 2024-11 至 2025-04 的冻结快照，无论传什么参数都不变。
    - 放弃 `video_zone.get_zone_top10`：返回与 `get_rank` 完全相同的冻结数据。
    - 放弃 `get_zone_new_videos`：接口返回 -404。
    - 放弃 `get_weakly_hot_videos`：返回 2019 年数据，是历史归档功能。
    - 选择 `hot.get_hot_videos`：唯一验证仍返回实时数据（2026-08-14 至 2026-08-21）的接口，但无分区筛选，需自行按 tid 过滤。
    - 顺序分页而非并发：实测 `asyncio.gather` 并发请求该接口会导致大量重复，8 页仅返回 60 条不重复数据；改为顺序请求后正常返回 400 条。
- **`app/server.py`**

  - `category_rank(category, day)` — 路由 `/category_rank` 的 `day` 默认值从 `3` 改为 `7`。
  - `CategoryRankOutput.day` — 响应模型新增 `day: int` 字段。
  - 导入从 `bilibili_tools.get_rank` 更新：函数名未变，但实现已完全替换。
- **`app/client.py`**

  - `CATEGORY_LABELS` — 字典，移除 `all`、`guochuang_anime`、`original`、`rookie`（与后端保持一致）。
  - `RANK_DAY_OPTIONS` — 新增常量 `[(3, "最近 3 天"), (7, "最近 7 天"), (30, "最近 30 天")]`。
  - `DEFAULT_RANK_DAY` — 新增常量 `7`。
  - `st.session_state["rank_day_window"]` — 新增状态，存储用户选择的时间窗口。
  - `st.session_state["active_rank_day"]` — 新增状态，存储当前查看结果的时间窗口（用于显示"当前查看：XX（近 N 天）"）。
  - `st.radio("统计时间范围", ...)` — 新增 UI 组件，水平排列的时间窗口选择器，绑定到 `rank_day_window`。
  - 分区卡片渲染逻辑（第 983-1007 行）：
    - **DOM 结构重构**：每个 `rank_card_{category_key}` 容器内只放大按钮（查看），× 按钮移到独立的 `remove_overlay_{category_key}` 容器中，通过 CSS 绝对定位叠加到卡片右上角。
    - 移除了 `st.columns([0.8, 0.2])` 的左右分栏。
    - 大按钮点击时，从 `st.session_state["rank_day_window"]` 读取时间窗口并传给后端。
  - `inject_styles()` 中新增 CSS（第 360-419 行）：
    - `div[class*="st-key-rank_card_"]` — 设置 `position: relative` 作为定位基准，高度 84px，边框、圆角、背景色。
    - `[class^="st-key-view_"] button` — 大按钮样式，占满卡片，透明背景，hover 时浅红色背景。
    - `div[class*="st-key-remove_overlay_"]` — 绝对定位 `top: 8px; right: 8px; z-index: 10`，使 × 按钮浮在卡片右上角。
    - `[class^="st-key-remove_"] button` — 小圆形按钮（24×24px），白色背景带阴影，hover 时边框变红、阴影加深。
  - 描述文案更新：`"数据来自 B 站官方排行榜"` → `"数据来自 B 站热门视频流"`。
  - 结果显示文案更新：`"当前查看：{active_label}（近 3 天）"` → `"当前查看：{active_label}（近 {active_day} 天）"`。
- **`tests/test_rank_pipeline.py`**（新建，141 行）

  - `make_hot_item(...)` — 辅助函数，构造模拟的 `hot.get_hot_videos` 返回项。
  - `RankPipelineTests` — 测试类，9 个测试用例：
    - `test_get_category_rank_processes_and_filters_by_category_and_recency` — 验证分区过滤和时间窗口过滤逻辑。
    - `test_unknown_category_raises` — 验证未知分区抛 `ValueError`。
    - `test_unsupported_day_raises` — 验证不支持的时间窗口抛 `ValueError`。
    - `test_pool_paginates_sequentially_until_no_more` — 验证顺序分页直到 `no_more=True`。
    - `test_pool_deduplicates_by_video_id` — 验证去重逻辑。
    - `test_pool_cache_hit_skips_second_fetch` — 验证缓存命中逻辑。
    - `test_pool_cache_expires_after_ttl` — 验证缓存过期逻辑。
    - `test_aggregate_by_subcategory_groups_and_sorts` — 验证子分类聚合和排序。
    - `test_aggregate_by_subcategory_empty_input` — 验证空输入返回空列表。
- **`tests/test_client_data_prep.py`**

  - `test_category_labels_sync_with_backend` — 新增测试，验证前端 `CATEGORY_LABELS` 与后端 `get_rank.CATEGORY_LABELS` 一致。
  - `test_default_watched_categories_exist` — 新增测试，验证默认关注的分区在 `CATEGORY_LABELS` 中存在。
  - `test_rank_day_options_valid` — 新增测试，验证时间窗口选项在后端 `ALLOWED_DAY_WINDOWS` 中。

#### 关键决策

- **数据源切换方案**：

  - **弃用方案 A（继续使用 `rank.get_rank`）**：数据已冻结，无法修复。
  - **弃用方案 B（寻找其他分区排行榜接口）**：`video_zone.get_zone_top10`、`get_zone_new_videos`、`get_weakly_hot_videos` 均已验证不可用。
  - **采用方案 C（全站热门流 + 分区过滤）**：`hot.get_hot_videos` 是唯一验证可用的实时数据源，虽然需要自行过滤，但可通过 `CATEGORY_TID_MAP` 精确匹配分区，且顺带支持了自定义时间范围（3/7/30 天）。
- **卡片 UI 设计方案**：

  - **弃用方案 A（st.columns 左右分栏 + 绝对定位叠加 ×）**：Streamlit 对嵌套容器强制设置内联宽度，导致绝对定位的 × 按钮偏到左边，CSS 无法稳定覆盖。
  - **弃用方案 B（st.columns [0.8, 0.2] 分栏）**：× 按钮占据独立列，视觉上不够简洁，不符合用户"× 集成到卡片中"的期望。
  - **采用方案 C（大按钮 + 独立 overlay 容器 + 绝对定位）**：大按钮占满 `rank_card` 容器，× 按钮放在独立的 `remove_overlay` 容器中，通过 `position: absolute` 叠加到卡片右上角，避免与 Streamlit 的布局机制冲突。

#### 已知问题

- ?? 冷门分区数据稀疏｜影响范围：部分分区（如"动画"、"鬼畜"等非核心分区）在 400 条全站热门池中样本数可能只有个位数，用户可能看到"查不到结果"或"只有几条数据"｜根因：`hot.get_hot_videos` 本身是全站热门流，不像原排行榜接口那样每分区独立 100 条，这是数据源本身的限制，无法在当前可用接口范围内解决｜临时规避：用户可选择更长的时间窗口（30 天）来增加样本。
- ?? 时间窗口 7 天与 30 天结果可能相同｜影响范围：部分分区｜根因：`hot.get_hot_videos` 返回的视频发布时间集中在最近一周，更早的视频已不在"热门"范畴｜临时规避：无，这是数据源特性。

#### 未完成事项

- [ ] × 按钮位置微调（落点：`app/client.py:inject_styles()` 中 `div[class*="st-key-remove_overlay_"]` 的 CSS，用户表示后续自行调整）

#### 下一步

1. 启动项目实际运行验证前端卡片 UI 效果（命令：`python app/server.py` 和 `streamlit run app/client.py`），确认 × 按钮是否成功叠加到卡片右上角。
2. 如 × 按钮位置仍不理想，可调整 `app/client.py` 第 389-419 行 CSS 中的 `top`、`right` 值，或修改按钮尺寸（当前 24×24px）。

#### 接手提示

> **关键上下文**：B 站官方排行榜接口（`bilibili_api.rank`、`video_zone.get_zone_top10`）已在服务端冻结（实测返回 2025-04 之前的数据），本次改动将数据源完全切换到 `bilibili_api.hot.get_hot_videos`（全站热门流），通过 `CATEGORY_TID_MAP` 按 tid 精确过滤分区。`bilibili_tools/get_rank.py` 已完全重写，旧的 `bilibili_api.rank.RankType` / `RankDayType` 枚举不再使用。前端卡片 UI 从"左右分栏两按钮"改为"大按钮 + 叠加 × 按钮"，布局依赖 CSS 绝对定位（`remove_overlay` 容器），避免修改 Streamlit 原生列宽计算逻辑。测试已覆盖核心逻辑（分区过滤、时间过滤、顺序分页、缓存），编译通过，实际运行效果待验证。
