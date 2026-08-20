from __future__ import annotations

import re
from dataclasses import dataclass


DEFAULT_RANK_LIMIT = 6
MAX_RANK_LIMIT = 15

RANKING_SIGNALS = ("榜单", "排行", "排名", "top", "播放量")
ANALYSIS_SIGNALS = ("总结", "分析", "共同", "原因", "特征", "趋势", "建议", "推荐", "对比", "为什么", "选题")


@dataclass(frozen=True)
class QueryPlan:
    question: str
    search_terms: tuple[str, ...]
    time_window_days: int | None
    rank_limit: int
    wants_ranking: bool
    wants_analysis: bool


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip())


def _extract_topic(question: str) -> str:
    quoted = re.findall(r"[\"“‘「]([^\"”’」]{2,80})[\"”’」]", question)
    if quoted:
        return _normalize_text(quoted[0])

    patterns = (
        r"(?:关于|有关|围绕|针对)\s*(.+?)(?:的?(?:热门|高播放|相关)?(?:视频|内容|榜单|排行|排名|热点|趋势|选题|教程|资讯|共同特征)|[，。！？；;]|$)",
        r"(?:给出|列出|搜索|搜寻|查找|找出|看看)\s*(.+?)(?:相关)?(?:视频|内容|榜单|排行|排名)(?:[，。！？；;]|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, question, flags=re.IGNORECASE)
        if match:
            topic = _clean_topic(match.group(1))
            if topic:
                return topic

    topic = question
    topic = re.sub(r"(?:最近|近期|近来|过去)?\s*\d+\s*(?:天|日|周|个月|月|年)", " ", topic)
    topic = re.sub(r"(?:最近一周|近一周|过去一周|本周|今天|昨日|热门|高播放|播放量)", " ", topic)
    topic = re.sub(
        r"(?:请问|请|帮我|给我|我想|给出|列出|搜索|搜寻|查找|找出|总结|分析|推荐|对比|整理|"
        r"视频|内容|相关|榜单|排行|排名|共同特征|主要集中在哪些方向|有哪些|前\s*\d+\s*名|top\s*\d+)",
        " ",
        topic,
        flags=re.IGNORECASE,
    )
    topic = _normalize_text(topic).strip("，。！？；;：: ")
    return _clean_topic(topic)[:80] or question[:80]


def _clean_topic(topic: str) -> str:
    topic = re.sub(r"(?:最近|近期|近来|过去)?\s*\d+\s*(?:天|日|周|个月|月|年)", " ", topic)
    topic = re.sub(r"(?:最近|近期|近来|过去|本周|今天|今日)", " ", topic)
    topic = re.sub(
        r"(?:播放量|榜单|排行|排名|热门|高播放|相关视频|相关内容|视频|内容|共同特征|主要集中在哪些方向)",
        " ",
        topic,
        flags=re.IGNORECASE,
    )
    topic = re.sub(r"(?:请问|请|帮我|给我|我想|给出|列出|搜索|搜寻|查找|找出|总结|分析|推荐|对比|整理)", " ", topic, flags=re.IGNORECASE)
    topic = re.sub(r"\s+的\s*", " ", topic)
    return _normalize_text(topic).strip("，。！？；;：: ")


def _parse_time_window_days(question: str) -> int | None:
    matched = re.search(r"(?:最近|近|过去)\s*(\d+)\s*(?:天|日)", question)
    if matched:
        return max(1, min(int(matched.group(1)), 365))

    if any(marker in question for marker in ("今天", "今日")):
        return 1
    if any(marker in question for marker in ("最近一周", "近一周", "过去一周", "本周")):
        return 7
    if any(marker in question for marker in ("最近一个月", "近一个月", "过去一个月", "近30天")):
        return 30
    if any(marker in question for marker in ("最近半年", "近半年", "过去半年")):
        return 180
    if any(marker in question for marker in ("最近", "近期", "近来")):
        return 30
    return None


def _parse_rank_limit(question: str) -> int:
    match = re.search(r"(?:top|前)\s*(\d+)", question, flags=re.IGNORECASE)
    if match:
        return max(1, min(int(match.group(1)), MAX_RANK_LIMIT))

    chinese_match = re.search(r"前\s*([一二三四五六七八九十两]+)\s*(?:名|个|条)?", question)
    if not chinese_match:
        return DEFAULT_RANK_LIMIT

    chinese_numbers = {
        "一": 1,
        "二": 2,
        "两": 2,
        "三": 3,
        "四": 4,
        "五": 5,
        "六": 6,
        "七": 7,
        "八": 8,
        "九": 9,
        "十": 10,
    }
    value = chinese_numbers.get(chinese_match.group(1), DEFAULT_RANK_LIMIT)
    return max(1, min(value, MAX_RANK_LIMIT))


def build_query_plan(question: str) -> QueryPlan:
    normalized_question = _normalize_text(question)
    lowered = normalized_question.lower()

    return QueryPlan(
        question=normalized_question,
        search_terms=(_extract_topic(normalized_question),),
        time_window_days=_parse_time_window_days(normalized_question),
        rank_limit=_parse_rank_limit(normalized_question),
        wants_ranking=any(signal in lowered for signal in RANKING_SIGNALS),
        wants_analysis=any(signal in normalized_question for signal in ANALYSIS_SIGNALS),
    )
