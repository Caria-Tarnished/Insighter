import os
import html
from collections import Counter
from urllib.parse import urlparse

import pandas as pd
import plotly.express as px
import streamlit as st
from langserve import RemoteRunnable

APP_NAME = "视频情报台"
APP_SUBTITLE = "面向 B 站选题、热点、榜单与内容研究的个人分析工具"
API_URL = os.getenv("VIDEO_INSIGHT_API_URL", "http://localhost:8001/video_insight_chat")
MODEL_LABEL = os.getenv("model", "gemma3:4b")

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


if __name__ == "__main__":
    main()
