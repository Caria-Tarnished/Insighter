import os
import html
from collections import Counter
from urllib.parse import urlparse

import httpx
import pandas as pd
import plotly.express as px
import streamlit as st
from langserve import RemoteRunnable

APP_NAME = "视频情报台"
APP_SUBTITLE = "面向 B 站选题、热点、榜单与内容研究的个人分析工具"
API_URL = os.getenv("VIDEO_INSIGHT_API_URL", "http://localhost:8001/video_insight_chat")
MODEL_LABEL = os.getenv("model", "gemma3:4b")

# The chat route lives under a langserve path; the rank endpoint is a plain
# FastAPI route on the same backend, so derive its base URL from API_URL
# rather than requiring a second env var.
API_BASE_URL = API_URL.rsplit("/video_insight_chat", 1)[0]
CATEGORY_RANK_URL = f"{API_BASE_URL}/category_rank"

CATEGORY_LABELS: dict[str, str] = {
    "technology": "科技",
    "knowledge": "知识",
    "game": "游戏",
    "life": "生活",
    "ent": "娱乐",
    "douga": "动画",
    "music": "音乐",
    "dance": "舞蹈",
    "sports": "体育",
    "car": "汽车",
    "food": "美食",
    "animal": "动物圈",
    "kichiku": "鬼畜",
    "fashion": "时尚",
    "cinephile": "影视",
    "movie": "电影",
    "tv": "电视剧",
    "variety": "综艺",
    "documentary": "纪录片",
    "bangumi": "番剧",
    "guochuang": "国创",
}
DEFAULT_WATCHED_CATEGORIES = ["technology", "knowledge", "game", "life", "ent"]
RANK_DAY_OPTIONS = [(3, "最近 3 天"), (7, "最近 7 天"), (30, "最近 30 天")]
DEFAULT_RANK_DAY = 7

THEME_COLOR = "#e64946"
THEME_COLOR_SEQUENCE = ["#e64946", "#ff8a3d", "#f2b134", "#5f6f84", "#122033"]
CHART_FONT_FAMILY = "Segoe UI, PingFang SC, Microsoft YaHei, sans-serif"

QUICK_PROMPTS = [
    ("播放量榜单", "给出 AI Agent 相关视频的播放量榜单"),
    ("选题方向", "最近关于大模型应用的热门视频主要集中在哪些方向"),
    ("标题灵感", "结合当前热门视频，给我 10 个更容易获得点击的 AI 工具类标题"),
    ("账号研究", "总结近期高播放 AI 教程视频的共同特征"),
]


def inject_styles() -> None:
    st.markdown(
        """
        <style>
        :root {
            --bg: #f5f7fb;
            --panel: rgba(255, 255, 255, 0.88);
            --panel-strong: #ffffff;
            --text: #122033;
            --muted: #5f6f84;
            --line: rgba(18, 32, 51, 0.08);
            --accent: #e64946;
            --accent-2: #ff8a3d;
            --accent-soft: rgba(230, 73, 70, 0.10);
            --shadow: 0 24px 60px rgba(17, 24, 39, 0.08);
        }

        html, body, [class*="css"]  {
            font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
        }

        .stApp {
            background:
                radial-gradient(circle at top left, rgba(255, 138, 61, 0.18), transparent 28%),
                radial-gradient(circle at top right, rgba(230, 73, 70, 0.15), transparent 24%),
                linear-gradient(180deg, #fbfcfe 0%, #f3f6fb 100%);
            color: var(--text);
        }

        header[data-testid="stHeader"],
        [data-testid="stToolbar"],
        [data-testid="stDecoration"],
        [data-testid="stStatusWidget"],
        #MainMenu,
        footer {
            display: none !important;
        }

        [data-testid="stAppViewContainer"] > .main {
            padding-top: 0;
        }

        .block-container {
            max-width: 1180px;
            padding: 2.1rem 1.4rem 3rem;
        }

        .hero-shell {
            padding: 1.1rem 0 1.2rem;
        }

        .hero-card {
            background: linear-gradient(135deg, rgba(255,255,255,0.98), rgba(255,255,255,0.84));
            border: 1px solid rgba(18, 32, 51, 0.06);
            border-radius: 28px;
            box-shadow: var(--shadow);
            padding: 1.5rem 1.6rem;
            overflow: hidden;
            position: relative;
        }

        .hero-card::after {
            content: "";
            position: absolute;
            inset: auto -10% -55% auto;
            width: 320px;
            height: 320px;
            background: radial-gradient(circle, rgba(230, 73, 70, 0.16), transparent 65%);
            pointer-events: none;
        }

        .eyebrow {
            display: inline-flex;
            align-items: center;
            gap: 0.55rem;
            padding: 0.38rem 0.72rem;
            border-radius: 999px;
            background: var(--accent-soft);
            color: var(--accent);
            font-size: 0.86rem;
            font-weight: 700;
            letter-spacing: 0.02em;
        }

        .hero-title {
            margin: 1rem 0 0.55rem;
            font-size: clamp(2.3rem, 4vw, 4.2rem);
            line-height: 1.02;
            letter-spacing: -0.04em;
            font-weight: 800;
            color: var(--text);
        }

        .hero-title strong {
            color: var(--accent);
        }

        .hero-subtitle {
            max-width: 720px;
            margin: 0;
            color: var(--muted);
            font-size: 1rem;
            line-height: 1.75;
        }

        .signal-row {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.9rem;
            margin-top: 1.4rem;
        }

        .signal-item {
            background: rgba(248, 250, 252, 0.82);
            border: 1px solid rgba(18, 32, 51, 0.06);
            border-radius: 18px;
            padding: 0.9rem 1rem;
        }

        .signal-label {
            color: var(--muted);
            font-size: 0.8rem;
            margin-bottom: 0.3rem;
        }

        .signal-value {
            color: var(--text);
            font-size: 1.02rem;
            font-weight: 700;
        }

        .workspace-card {
            background: var(--panel);
            border: 1px solid rgba(18, 32, 51, 0.06);
            border-radius: 28px;
            box-shadow: var(--shadow);
            padding: 1.2rem 1.2rem 1.35rem;
            margin-top: 1.25rem;
            backdrop-filter: blur(12px);
        }

        .section-kicker {
            display: inline-block;
            color: var(--muted);
            font-size: 0.84rem;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            margin-bottom: 0.6rem;
        }

        .section-title {
            font-size: 1.28rem;
            font-weight: 800;
            margin-bottom: 0.28rem;
            color: var(--text);
        }

        .section-copy {
            color: var(--muted);
            line-height: 1.7;
            font-size: 0.95rem;
            margin-bottom: 0;
        }

        div[data-testid="stTextArea"] textarea {
            min-height: 154px;
            border-radius: 20px !important;
            border: 1px solid rgba(18, 32, 51, 0.10) !important;
            background: rgba(248, 250, 252, 0.92) !important;
            color: var(--text) !important;
            font-size: 1rem !important;
            line-height: 1.7 !important;
            padding: 1rem 1.1rem !important;
            box-shadow: none !important;
        }

        div[data-testid="stTextArea"] textarea:focus {
            border-color: rgba(230, 73, 70, 0.42) !important;
            box-shadow: 0 0 0 4px rgba(230, 73, 70, 0.10) !important;
        }

        .stButton > button,
        .stFormSubmitButton > button {
            border-radius: 16px !important;
            border: 1px solid rgba(18, 32, 51, 0.08) !important;
            min-height: 46px;
            font-weight: 700 !important;
            transition: all 0.18s ease;
        }

        .stFormSubmitButton > button {
            background: linear-gradient(135deg, var(--accent), var(--accent-2)) !important;
            color: white !important;
            border: none !important;
            box-shadow: 0 14px 28px rgba(230, 73, 70, 0.22);
        }

        .stFormSubmitButton > button:hover {
            transform: translateY(-1px);
            box-shadow: 0 18px 34px rgba(230, 73, 70, 0.28);
        }

        .stButton > button {
            background: rgba(255, 255, 255, 0.82) !important;
            color: var(--text) !important;
        }

        .stButton > button:hover {
            border-color: rgba(230, 73, 70, 0.26) !important;
            color: var(--accent) !important;
            background: rgba(255, 255, 255, 1) !important;
        }

        .result-shell {
            background: var(--panel-strong);
            border: 1px solid rgba(18, 32, 51, 0.06);
            border-radius: 26px;
            padding: 1.2rem 1.25rem 1.35rem;
            box-shadow: var(--shadow);
            margin-top: 1.2rem;
        }

        .result-shell h1, .result-shell h2, .result-shell h3 {
            color: var(--text);
        }

        .result-shell table {
            width: 100%;
            border-collapse: collapse;
            overflow: hidden;
            border-radius: 16px;
        }

        .result-shell table th {
            background: #f5f7fb;
            color: var(--text);
            font-weight: 700;
        }

        .result-shell table th,
        .result-shell table td {
            border: 1px solid rgba(18, 32, 51, 0.07);
            padding: 0.72rem 0.74rem;
            text-align: left;
        }

        .result-shell blockquote {
            margin: 1rem 0;
            padding: 0.75rem 1rem;
            border-left: 4px solid var(--accent);
            background: #fff8f6;
            color: var(--muted);
            border-radius: 0 14px 14px 0;
        }

        .hint-card {
            background: linear-gradient(180deg, rgba(250, 251, 255, 0.96), rgba(246, 248, 252, 0.96));
            border: 1px solid rgba(18, 32, 51, 0.06);
            border-radius: 24px;
            padding: 1.05rem 1rem;
            height: 100%;
        }

        .hint-card ul {
            margin: 0.6rem 0 0;
            padding-left: 1.1rem;
            color: var(--muted);
            line-height: 1.75;
        }

        .source-card {
            border: 1px solid rgba(18, 32, 51, 0.06);
            border-radius: 18px;
            padding: 0.9rem 1rem;
            background: #fbfcfe;
            margin-bottom: 0.8rem;
        }

        .source-title {
            font-size: 1rem;
            font-weight: 700;
            color: var(--text);
            margin-bottom: 0.3rem;
        }

        .source-meta {
            color: var(--muted);
            font-size: 0.88rem;
            margin-bottom: 0.45rem;
        }

        .source-preview {
            color: var(--muted);
            font-size: 0.92rem;
            line-height: 1.7;
        }

        /* 分区卡片整体容器：固定高度、统一卡片边框与圆角 */
        div[class*="st-key-rank_card_"] {
            border: 1px solid rgba(18, 32, 51, 0.1);
            border-radius: 12px;
            background: #ffffff;
            padding: 4px 6px;
            margin-bottom: 8px;
            height: 46px;
            box-shadow: 0 1px 3px rgba(18, 32, 51, 0.04);
            transition: all 0.2s ease;
            overflow: hidden;
        }

        div[class*="st-key-rank_card_"]:hover {
            border-color: rgba(230, 73, 70, 0.35);
            box-shadow: 0 2px 6px rgba(230, 73, 70, 0.08);
        }

        /* 内部各列垂直居中与清除多余间隙 */
        div[class*="st-key-rank_card_"] [data-testid="column"] {
            padding: 0 !important;
            display: flex;
            align-items: center;
            justify-content: center;
        }

        /* 左侧主分区名称按钮：占主体宽度，扁平无边框 */
        div[class*="st-key-rank_card_"] [class*="st-key-view_"] button {
            width: 100%;
            height: 36px;
            min-height: 36px;
            border: none;
            border-radius: 8px;
            background: transparent;
            color: var(--text);
            font-weight: 600;
            font-size: 0.95rem;
            padding: 0 2px;
            transition: all 0.2s ease;
            box-shadow: none;
        }

        div[class*="st-key-rank_card_"] [class*="st-key-view_"] button:hover {
            background: rgba(230, 73, 70, 0.08);
            color: var(--accent);
        }

        /* 右侧 × 移除按钮：小巧固定在右侧，悬浮变红 */
        div[class*="st-key-rank_card_"] [class*="st-key-remove_"] button {
            width: 100%;
            height: 32px;
            min-height: 32px;
            padding: 0;
            border: none;
            border-radius: 6px;
            background: transparent;
            color: #9aa5b5;
            font-size: 1.1rem;
            line-height: 1;
            font-weight: 500;
            transition: all 0.2s ease;
            box-shadow: none;
        }

        div[class*="st-key-rank_card_"] [class*="st-key-remove_"] button:hover {
            background: rgba(230, 73, 70, 0.15);
            color: var(--accent);
        }

        @media (max-width: 900px) {
            .signal-row {
                grid-template-columns: 1fr;
            }

            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
            }

            .hero-card,
            .workspace-card,
            .result-shell {
                border-radius: 22px;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _to_int(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _format_count(value) -> str:
    return f"{_to_int(value):,}"


def _safe_http_url(value: object) -> str:
    url = str(value or "").strip()
    parsed = urlparse(url)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return url
    return ""


def normalize_sources(raw_sources: list | None, limit: int | None = None) -> list[dict]:
    """Normalize the structured source payload returned by the backend.

    Numeric fields stay typed (not pre-formatted) so chart data-prep
    functions can sort/aggregate them directly; display formatting happens
    at render time.
    """
    sources: list[dict] = []
    seen_ids: set[str] = set()

    for raw_source in raw_sources or []:
        if not isinstance(raw_source, dict):
            continue

        source = {
            "video_id": str(raw_source.get("video_id") or ""),
            "title": str(raw_source.get("title") or "参考视频"),
            "author": str(raw_source.get("author") or "未知作者"),
            "plays": _to_int(raw_source.get("plays")),
            "likes": _to_int(raw_source.get("likes")),
            "published_at": str(raw_source.get("published_at") or "未知"),
            "duration": str(raw_source.get("duration") or ""),
            "link": _safe_http_url(raw_source.get("link")),
            "preview": str(raw_source.get("preview") or "暂无简介").strip(),
            "tags": [str(tag).strip() for tag in (raw_source.get("tags") or []) if str(tag).strip()],
        }
        identifier = source["video_id"] or source["link"] or source["title"]
        if identifier in seen_ids:
            continue
        seen_ids.add(identifier)
        sources.append(source)
        if limit is not None and len(sources) >= limit:
            break

    return sources


def render_source_card(source: dict) -> None:
    link_html = ""
    if source["link"]:
        safe_link = html.escape(source["link"], quote=True)
        link_html = (
            f' · <a href="{safe_link}" target="_blank" '
            "rel=\"noopener noreferrer\">打开链接</a>"
        )

    title = html.escape(source["title"])
    author = html.escape(source["author"])
    plays = html.escape(_format_count(source["plays"]))
    date = html.escape(source["published_at"])
    preview = html.escape(source["preview"])

    st.markdown(
        f"""
        <div class="source-card">
            <div class="source-title">{title}</div>
            <div class="source-meta">作者：{author} · 播放量：{plays} · 发布日期：{date}{link_html}</div>
            <div class="source-preview">{preview}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def build_ranking_table(sources: list[dict]) -> pd.DataFrame:
    """Build the structured ranking DataFrame rendered via st.dataframe."""
    rows = [
        {
            "排名": index,
            "标题": source["title"],
            "作者": source["author"],
            "播放量": source["plays"],
            "点赞数": source["likes"],
            "发布日期": source["published_at"],
            "视频链接": source["link"] or None,
        }
        for index, source in enumerate(sources, start=1)
    ]
    return pd.DataFrame(
        rows, columns=["排名", "标题", "作者", "播放量", "点赞数", "发布日期", "视频链接"]
    )


def _truncate_label(text: str, max_len: int = 24) -> str:
    text = str(text)
    return text if len(text) <= max_len else text[: max_len - 1] + "…"


def top_n_plays_chart_data(sources: list[dict], top_n: int = 10) -> pd.DataFrame:
    """Top N videos by plays, for the play-count bar chart.

    Video titles run 40-80 chars, which overlaps and wraps as an axis
    label — ``title_short`` is what's shown on the bar, the full
    ``title`` stays available for the hover tooltip.
    """
    df = pd.DataFrame(sources, columns=["title", "author", "plays"])
    if df.empty:
        return df
    df = df.sort_values("plays", ascending=False).head(top_n).reset_index(drop=True)
    df["title_short"] = df["title"].apply(_truncate_label)
    return df


def author_aggregation_chart_data(sources: list[dict], top_n: int = 10) -> pd.DataFrame:
    """Total plays and video count per author, for the author bar chart."""
    df = pd.DataFrame(sources, columns=["author", "plays"])
    if df.empty:
        return pd.DataFrame(columns=["author", "plays", "video_count"])
    grouped = df.groupby("author", as_index=False).agg(
        plays=("plays", "sum"), video_count=("plays", "count")
    )
    return grouped.sort_values("plays", ascending=False).head(top_n).reset_index(drop=True)


def tag_frequency_chart_data(sources: list[dict], top_n: int = 15) -> pd.DataFrame:
    """Tag occurrence counts across all sources, for the tag frequency chart."""
    counter: Counter = Counter()
    for source in sources:
        for tag in source.get("tags") or []:
            counter[tag] += 1
    if not counter:
        return pd.DataFrame(columns=["tag", "count"])
    return pd.DataFrame(counter.most_common(top_n), columns=["tag", "count"])


def published_date_scatter_data(sources: list[dict]) -> pd.DataFrame:
    """Published-date vs plays, for the recency scatter chart.

    Rows with an unparseable ``published_at`` (e.g. "未知") are dropped
    rather than plotted at an arbitrary date.
    """
    df = pd.DataFrame(sources, columns=["title", "published_at", "plays"])
    if df.empty:
        return df
    df = df.copy()
    df["published_at"] = pd.to_datetime(df["published_at"], errors="coerce")
    return df.dropna(subset=["published_at"]).reset_index(drop=True)


def normalize_rank_videos(raw_videos: list | None) -> list[dict]:
    """Normalize the /category_rank videos payload.

    Field set intentionally differs from normalize_sources (no tags, adds
    tname) — the two data sources are not interchangeable, so this stays a
    separate function rather than a forced shared abstraction.
    """
    videos: list[dict] = []
    for raw in raw_videos or []:
        if not isinstance(raw, dict):
            continue
        videos.append(
            {
                "video_id": str(raw.get("video_id") or ""),
                "title": str(raw.get("title") or "参考视频"),
                "author": str(raw.get("author") or "未知作者"),
                "tname": str(raw.get("tname") or "未分类"),
                "plays": _to_int(raw.get("plays")),
                "likes": _to_int(raw.get("likes")),
                "published_at": str(raw.get("published_at") or "未知"),
                "link": _safe_http_url(raw.get("link")),
            }
        )
    return videos


def build_rank_table(videos: list[dict]) -> pd.DataFrame:
    rows = [
        {
            "排名": index,
            "标题": video["title"],
            "细分题材": video["tname"],
            "作者": video["author"],
            "播放量": video["plays"],
            "点赞数": video["likes"],
            "发布日期": video["published_at"],
            "视频链接": video["link"] or None,
        }
        for index, video in enumerate(videos, start=1)
    ]
    return pd.DataFrame(
        rows, columns=["排名", "标题", "细分题材", "作者", "播放量", "点赞数", "发布日期", "视频链接"]
    )


def subcategory_aggregation_chart_data(subcategories: list[dict], top_n: int = 12) -> pd.DataFrame:
    """Sub-category (tname) totals for the "哪个题材最火" chart."""
    df = pd.DataFrame(subcategories, columns=["tname", "video_count", "total_plays"])
    if df.empty:
        return df
    return df.sort_values("total_plays", ascending=False).head(top_n).reset_index(drop=True)


def _apply_chart_theme(fig, title: str):
    fig.update_layout(
        title=title,
        margin=dict(l=10, r=10, t=44, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=CHART_FONT_FAMILY, color="#122033", size=13),
        title_font=dict(size=15, color="#122033"),
        showlegend=False,
    )
    return fig


def render_ranking_table(sources: list[dict]) -> None:
    if not sources:
        st.info("当前检索结果不支持榜单展示。")
        return

    st.dataframe(
        build_ranking_table(sources),
        use_container_width=True,
        hide_index=True,
        column_config={
            "视频链接": st.column_config.LinkColumn("视频链接", display_text="打开链接"),
            "播放量": st.column_config.NumberColumn("播放量", format="%d"),
            "点赞数": st.column_config.NumberColumn("点赞数", format="%d"),
        },
    )


def render_charts(sources: list[dict]) -> None:
    st.markdown(
        """
        <div class="section-kicker">图表</div>
        <div class="section-title">数据图表</div>
        """,
        unsafe_allow_html=True,
    )

    row1_left, row1_right = st.columns(2)

    with row1_left:
        plays_df = top_n_plays_chart_data(sources)
        if plays_df.empty:
            st.info("当前检索结果不支持播放量排行统计。")
        else:
            fig = px.bar(
                plays_df.sort_values("plays"),
                x="plays",
                y="title_short",
                orientation="h",
                hover_name="title",
                labels={"plays": "播放量", "title_short": ""},
                color_discrete_sequence=[THEME_COLOR],
            )
            st.plotly_chart(_apply_chart_theme(fig, "播放量 Top 10"), use_container_width=True)

    with row1_right:
        author_df = author_aggregation_chart_data(sources)
        if author_df.empty:
            st.info("当前检索结果不支持作者维度统计。")
        else:
            fig = px.bar(
                author_df,
                x="author",
                y="plays",
                labels={"author": "作者", "plays": "播放量"},
                color_discrete_sequence=[THEME_COLOR],
            )
            st.plotly_chart(_apply_chart_theme(fig, "作者播放量聚合 Top 10"), use_container_width=True)

    row2_left, row2_right = st.columns(2)

    with row2_left:
        scatter_df = published_date_scatter_data(sources)
        if scatter_df.empty:
            st.info("当前检索结果不支持发布时间趋势统计。")
        else:
            fig = px.scatter(
                scatter_df,
                x="published_at",
                y="plays",
                hover_name="title",
                labels={"published_at": "发布日期", "plays": "播放量"},
                color_discrete_sequence=[THEME_COLOR],
            )
            st.plotly_chart(_apply_chart_theme(fig, "发布日期-播放量分布"), use_container_width=True)

    with row2_right:
        tag_df = tag_frequency_chart_data(sources)
        if tag_df.empty:
            st.info("当前检索结果不支持标签频次统计。")
        else:
            fig = px.bar(
                tag_df.sort_values("count"),
                x="count",
                y="tag",
                orientation="h",
                labels={"count": "出现次数", "tag": ""},
                color_discrete_sequence=[THEME_COLOR_SEQUENCE[1]],
            )
            st.plotly_chart(_apply_chart_theme(fig, "标签热度 Top 15"), use_container_width=True)


def render_category_rank_result(result: dict) -> None:
    videos = normalize_rank_videos(result.get("videos", []))
    if not videos:
        st.info("当前分区暂无可用的排行数据。")
        return

    st.dataframe(
        build_rank_table(videos),
        use_container_width=True,
        hide_index=True,
        column_config={
            "视频链接": st.column_config.LinkColumn("视频链接", display_text="打开链接"),
            "播放量": st.column_config.NumberColumn("播放量", format="%d"),
            "点赞数": st.column_config.NumberColumn("点赞数", format="%d"),
        },
    )

    sub_df = subcategory_aggregation_chart_data(result.get("subcategories", []))
    if sub_df.empty:
        st.info("当前分区暂无细分题材统计。")
        return

    fig = px.bar(
        sub_df.sort_values("total_plays"),
        x="total_plays",
        y="tname",
        orientation="h",
        labels={"total_plays": "总播放量", "tname": ""},
        color_discrete_sequence=[THEME_COLOR],
    )
    st.plotly_chart(_apply_chart_theme(fig, "细分题材热度"), use_container_width=True)


PREVIEW_CARD_LIMIT = 6


def main() -> None:
    st.set_page_config(
        page_title=APP_NAME,
        page_icon="▣",
        layout="wide",
        initial_sidebar_state="collapsed",
        menu_items={"About": None, "Get help": None, "Report a bug": None},
    )
    inject_styles()

    if "prompt_text" not in st.session_state:
        st.session_state["prompt_text"] = QUICK_PROMPTS[0][1]

    if "last_result" not in st.session_state:
        st.session_state["last_result"] = None

    if "last_error" not in st.session_state:
        st.session_state["last_error"] = None

    st.markdown(
        f"""
        <div class="hero-shell">
            <div class="hero-card">
                <div class="eyebrow">中文 · 个人项目 · B站内容分析</div>
                <div class="hero-title">把热点、榜单和选题判断，压缩进一个 <strong>{APP_NAME}</strong></div>
                <p class="hero-subtitle">{APP_SUBTITLE}。输入一个问题，系统会抓取相关视频信息，并输出中文整理结果，适合做选题研究、竞品观察和热点扫描。</p>
                <div class="signal-row">
                    <div class="signal-item">
                        <div class="signal-label">当前模型</div>
                        <div class="signal-value">{MODEL_LABEL}</div>
                    </div>
                    <div class="signal-item">
                        <div class="signal-label">工作模式</div>
                        <div class="signal-value">轻量检索 + 单次生成</div>
                    </div>
                    <div class="signal-item">
                        <div class="signal-label">输出语言</div>
                        <div class="signal-value">全中文</div>
                    </div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    prompt_cols = st.columns(len(QUICK_PROMPTS))
    for column, (label, prompt) in zip(prompt_cols, QUICK_PROMPTS):
        with column:
            if st.button(label, use_container_width=True):
                st.session_state["prompt_text"] = prompt

    left_col, right_col = st.columns([1.6, 0.8], gap="large")

    with left_col:
        st.markdown(
            """
            <div class="workspace-card">
                <div class="section-kicker">分析区</div>
                <div class="section-title">输入你的研究问题</div>
                <p class="section-copy">适合问榜单、热点方向、标题灵感、教程拆解、竞品对比等。提交后会直接返回整理后的中文结果。</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.form("analysis_form", clear_on_submit=False):
            st.text_area(
                "输入研究问题",
                key="prompt_text",
                label_visibility="collapsed",
                placeholder="例如：请给出最近一周 AI Agent 相关视频的播放量榜单，并总结前三名的共同特点。",
            )
            submitted = st.form_submit_button("开始分析", use_container_width=True)

    with right_col:
        st.markdown(
            """
            <div class="hint-card">
                <div class="section-kicker">提问建议</div>
                <div class="section-title">更适合这样问</div>
                <ul>
                    <li>“给出最近 7 天某主题的播放量榜单”</li>
                    <li>“总结高播放视频的共同标题结构”</li>
                    <li>“推荐 5 个更容易起量的选题角度”</li>
                    <li>“对比这类内容近期更偏教程还是资讯”</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if submitted:
        question = st.session_state["prompt_text"].strip()
        if not question:
            st.session_state["last_error"] = "请输入一个研究问题。"
        else:
            st.session_state["last_error"] = None
            try:
                client = RemoteRunnable(API_URL)
                with st.status("正在抓取视频数据并生成分析结果...", expanded=True) as status:
                    status.write("已发送问题，开始检索相关视频。")
                    result = client.invoke({"input": question})
                    status.write("检索完成，正在整理中文结果。")
                    status.update(label="分析完成", state="complete")

                st.session_state["last_result"] = result
            except Exception as exc:
                st.session_state["last_result"] = None
                st.session_state["last_error"] = f"分析失败：{exc}"

    if st.session_state["last_error"]:
        st.error(st.session_state["last_error"])

    result = st.session_state.get("last_result")
    if result:
        generation = result.get("generation", "")
        sources = normalize_sources(result.get("sources", []))

        st.markdown(
            """
            <div class="result-shell">
                <div class="section-kicker">结果</div>
                <div class="section-title">分析结果</div>
                <p class="section-copy">以下结果基于当前检索到的视频信息生成，适合直接继续做选题判断或内容提炼。</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(generation)

        st.markdown(
            """
            <div class="section-kicker">榜单</div>
            <div class="section-title">播放量榜单</div>
            """,
            unsafe_allow_html=True,
        )
        render_ranking_table(sources)
        render_charts(sources)

        preview_sources = sources[:PREVIEW_CARD_LIMIT]
        if preview_sources:
            with st.expander("查看参考片段", expanded=False):
                for source in preview_sources:
                    render_source_card(source)
    else:
        st.info("输入一个问题后，这里会显示整理后的中文分析结果。")

    if "watched_categories" not in st.session_state:
        st.session_state["watched_categories"] = list(DEFAULT_WATCHED_CATEGORIES)

    if "rank_result" not in st.session_state:
        st.session_state["rank_result"] = None

    if "rank_error" not in st.session_state:
        st.session_state["rank_error"] = None

    if "active_rank_category" not in st.session_state:
        st.session_state["active_rank_category"] = None

    if "active_rank_day" not in st.session_state:
        st.session_state["active_rank_day"] = None

    if "rank_day_window" not in st.session_state:
        st.session_state["rank_day_window"] = DEFAULT_RANK_DAY

    st.markdown(
        """
        <div class="workspace-card">
            <div class="section-kicker">分区排行</div>
            <div class="section-title">看看这个分区最近火什么</div>
            <p class="section-copy">不需要输入问题，点一张分区卡片直接查看热门视频和细分题材，数据来自 B 站热门视频流，不经过本地模型。</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.radio(
        "统计时间范围",
        options=[value for value, _label in RANK_DAY_OPTIONS],
        format_func=lambda value: dict(RANK_DAY_OPTIONS)[value],
        horizontal=True,
        key="rank_day_window",
    )

    watched = st.session_state["watched_categories"]
    if not watched:
        st.info("还没有关注的分区，从下面添加一个吧。")
    else:
        # 每行固定 5 列网格布局，确保无论卡片数量多少，卡片宽度与尺寸均保持统一固定
        COLS_PER_ROW = 5
        for row_start in range(0, len(watched), COLS_PER_ROW):
            row_items = watched[row_start : row_start + COLS_PER_ROW]
            row_cols = st.columns(COLS_PER_ROW)
            for col_idx, category_key in enumerate(row_items):
                with row_cols[col_idx]:
                    with st.container(key=f"rank_card_{category_key}"):
                        # 卡片内部分为主查看按钮（左侧）与取消关注按钮（右侧）
                        btn_col, del_col = st.columns([0.76, 0.24], vertical_alignment="center")
                        with btn_col:
                            if st.button(
                                CATEGORY_LABELS.get(category_key, category_key),
                                key=f"view_{category_key}",
                                use_container_width=True,
                                help=f"点击查看 {CATEGORY_LABELS.get(category_key, category_key)} 分区排行榜",
                            ):
                                day_window = st.session_state["rank_day_window"]
                                try:
                                    with st.spinner("正在获取分区排行榜..."):
                                        response = httpx.get(
                                            CATEGORY_RANK_URL,
                                            params={"category": category_key, "day": day_window},
                                            timeout=15,
                                        )
                                        response.raise_for_status()
                                    st.session_state["rank_result"] = response.json()
                                    st.session_state["rank_error"] = None
                                    st.session_state["active_rank_category"] = category_key
                                    st.session_state["active_rank_day"] = day_window
                                except Exception as exc:
                                    st.session_state["rank_result"] = None
                                    st.session_state["rank_error"] = f"获取排行榜失败：{exc}"

                        with del_col:
                            if st.button(
                                "×",
                                key=f"remove_{category_key}",
                                use_container_width=True,
                                help=f"取消关注 {CATEGORY_LABELS.get(category_key, category_key)}",
                            ):
                                st.session_state["watched_categories"] = [
                                    key for key in watched if key != category_key
                                ]
                                st.rerun()

    addable_categories = [key for key in CATEGORY_LABELS if key not in watched]
    if addable_categories:
        selected_to_add = st.multiselect(
            "添加分区",
            options=addable_categories,
            format_func=lambda key: CATEGORY_LABELS.get(key, key),
            key="category_add_select",
        )
        if selected_to_add and st.button("加入卡片", key="add_categories_button"):
            st.session_state["watched_categories"] = watched + [
                key for key in selected_to_add if key not in watched
            ]
            st.rerun()

    if st.session_state["rank_error"]:
        st.error(st.session_state["rank_error"])

    if st.session_state["rank_result"]:
        active_label = CATEGORY_LABELS.get(st.session_state["active_rank_category"], "")
        active_day = st.session_state["active_rank_day"]
        st.markdown(f"**当前查看：{active_label}（近 {active_day} 天）**")
        render_category_rank_result(st.session_state["rank_result"])


if __name__ == "__main__":
    main()
