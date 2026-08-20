from __future__ import annotations

import os
import re
from collections import Counter
from datetime import datetime
from typing import Iterable

from langchain_core.documents import Document

from bili_server.query import QueryPlan, build_query_plan
from bilibili_tools import get_bilibi


def _read_int_setting(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    return max(minimum, min(value, maximum))


class DocumentLoader:
    """Fetch Bilibili videos and expose one structured Document per video."""

    def __init__(self) -> None:
        self.max_pages = _read_int_setting("BILIBILI_MAX_PAGES", default=2, minimum=1, maximum=5)
        self.result_limit = _read_int_setting("BILIBILI_RESULT_LIMIT", default=18, minimum=6, maximum=50)

    @staticmethod
    def _format_document_content(record: get_bilibi.VideoRecord) -> str:
        tags = "、".join(record["tags"]) or "无"
        description = record["description"] or "无"
        published_at = record["published_at"] or "未知"
        return "\n".join(
            (
                f"标题：{record['title']}",
                f"作者：{record['author']}",
                f"分类：{record['category']}",
                f"播放量：{record['plays']}",
                f"点赞数：{record['likes']}",
                f"评论数：{record['comments']}",
                f"收藏数：{record['favorites']}",
                f"时长：{record['duration'] or '未知'}",
                f"发布日期：{published_at}",
                f"标签：{tags}",
                f"视频链接：{record['url'] or '无链接'}",
                f"描述：{description}",
            )
        )

    def summarize_documents(self, docs: Iterable[Document], limit: int = 2) -> str:
        docs = list(docs)
        previews = [doc.metadata.get("title", "未命名视频") for doc in docs[:limit]]
        return f"count={len(docs)}, titles={previews}"

    async def get_docs(self, keywords: list[str], max_pages: int) -> list[Document]:
        records = await get_bilibi.bilibili_detail_pipeline(keywords=keywords, max_pages=max_pages)
        return [
            Document(
                page_content=self._format_document_content(record),
                metadata={
                    "video_id": record["video_id"],
                    "title": record["title"],
                    "author": record["author"],
                    "category": record["category"],
                    "video_type": record["video_type"],
                    "url": record["url"],
                    "description": record["description"],
                    "plays": record["plays"],
                    "danmakus": record["danmakus"],
                    "favorites": record["favorites"],
                    "comments": record["comments"],
                    "likes": record["likes"],
                    "duration": record["duration"],
                    "tags": record["tags"],
                    "published_at": record["published_at"],
                    "published_ts": record["published_ts"],
                    "search_term": record["search_term"],
                },
            )
            for record in records
        ]

    @staticmethod
    def tokenize(text: str) -> list[str]:
        lowered = text.lower()
        english_tokens = re.findall(r"[a-z0-9_]+", lowered)
        chinese_tokens = re.findall(r"[\u4e00-\u9fff]", text)
        return english_tokens + chinese_tokens

    def _relevance_score(self, query: str, doc: Document) -> tuple[int, int]:
        query_counter = Counter(self.tokenize(query))
        if not query_counter:
            return 0, 0

        metadata = doc.metadata
        searchable_text = " ".join(
            (
                str(metadata.get("title", "")) * 3,
                str(metadata.get("author", "")),
                " ".join(metadata.get("tags", [])) * 2,
                str(metadata.get("description", "")),
                doc.page_content,
            )
        ).lower()

        matched_terms = 0
        weighted_hits = 0
        for token, weight in query_counter.items():
            hits = searchable_text.count(token)
            if hits:
                matched_terms += 1
                weighted_hits += hits * weight

        return matched_terms, weighted_hits

    def rank_documents(self, query: str, docs: list[Document], limit: int) -> list[Document]:
        scored_docs = [
            (self._relevance_score(query, doc), index, doc)
            for index, doc in enumerate(docs)
        ]
        matching_docs = [item for item in scored_docs if item[0][0] > 0]
        candidates = matching_docs or scored_docs
        candidates.sort(key=lambda item: (item[0][0], item[0][1], -item[1]), reverse=True)
        return [doc for _, _, doc in candidates[:limit]]

    @staticmethod
    def filter_by_time_window(docs: list[Document], days: int | None, now_ts: float | None = None) -> list[Document]:
        if not days:
            return docs

        now_ts = now_ts or datetime.now().timestamp()
        cutoff = now_ts - days * 24 * 60 * 60
        return [
            doc
            for doc in docs
            if int(doc.metadata.get("published_ts") or 0) >= cutoff
        ]

    @staticmethod
    def sort_by_plays(docs: list[Document]) -> list[Document]:
        return sorted(docs, key=lambda doc: int(doc.metadata.get("plays") or 0), reverse=True)

    async def get_retriever(self, question: str, plan: QueryPlan | None = None) -> list[Document]:
        plan = plan or build_query_plan(question)
        print(
            "开始实时查询BiliBiliAPI："
            f"keywords={list(plan.search_terms)} pages={self.max_pages} days={plan.time_window_days}"
        )

        docs = await self.get_docs(keywords=list(plan.search_terms), max_pages=self.max_pages)
        print(f"接收到的BiliBili数据摘要：{self.summarize_documents(docs)}")

        filtered_docs = self.filter_by_time_window(docs, plan.time_window_days)
        if plan.time_window_days is not None:
            print(f"时间筛选后文档数：{len(filtered_docs)}")

        ranked_docs = self.rank_documents(
            query=" ".join(plan.search_terms),
            docs=filtered_docs,
            limit=max(self.result_limit, plan.rank_limit),
        )
        if plan.wants_ranking:
            ranked_docs = self.sort_by_plays(ranked_docs)

        print(f"检索结果摘要：{self.summarize_documents(ranked_docs)}")
        return ranked_docs
