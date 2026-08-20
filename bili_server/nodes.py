from __future__ import annotations

from typing import Any

from bili_server.generate_chain import create_generate_chain
from bili_server.query import build_query_plan


def _to_int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


class GraphNodes:
    def __init__(self, llm, retriever):
        self.llm = llm
        self.retriever = retriever
        self.generate_chain = create_generate_chain(llm)

    @staticmethod
    def is_ranking_question(question: str) -> bool:
        return build_query_plan(question).wants_ranking

    @staticmethod
    def document_to_source(doc) -> dict[str, Any]:
        metadata = getattr(doc, "metadata", {}) or {}
        description = str(metadata.get("description") or "").strip()
        return {
            "video_id": str(metadata.get("video_id") or ""),
            "title": str(metadata.get("title") or "参考视频"),
            "author": str(metadata.get("author") or "未知作者"),
            "category": str(metadata.get("category") or "未分类"),
            "plays": _to_int(metadata.get("plays")),
            "danmakus": _to_int(metadata.get("danmakus")),
            "favorites": _to_int(metadata.get("favorites")),
            "comments": _to_int(metadata.get("comments")),
            "likes": _to_int(metadata.get("likes")),
            "duration": str(metadata.get("duration") or ""),
            "tags": list(metadata.get("tags") or []),
            "published_at": str(metadata.get("published_at") or "未知"),
            "link": str(metadata.get("url") or ""),
            "preview": description[:260] or str(getattr(doc, "page_content", ""))[:260],
        }

    def build_sources(self, documents, limit: int = 18) -> list[dict[str, Any]]:
        sources: list[dict[str, Any]] = []
        seen: set[str] = set()

        for doc in documents or []:
            source = self.document_to_source(doc)
            identifier = source["video_id"] or source["link"] or source["title"]
            if identifier in seen:
                continue
            seen.add(identifier)
            sources.append(source)
            if len(sources) >= limit:
                break

        return sources

    def extract_rank_rows(self, documents) -> list[dict[str, Any]]:
        """Return ranking rows from structured metadata instead of parsing text."""
        rows = self.build_sources(documents, limit=50)
        rows.sort(key=lambda item: item["plays"], reverse=True)
        return rows

    def build_context(self, documents, max_chars_per_doc: int = 1200, max_documents: int = 12) -> str:
        context_parts = []
        for index, doc in enumerate((documents or [])[:max_documents], start=1):
            text = str(getattr(doc, "page_content", "")).strip()
            if not text:
                continue
            context_parts.append(f"参考视频 {index}：\n{text[:max_chars_per_doc]}")
        return "\n\n".join(context_parts)

    def build_ranking_markdown(self, question: str, documents) -> str | None:
        rows = self.extract_rank_rows(documents)
        if not rows:
            return None

        plan = build_query_plan(question)
        selected_rows = rows[: plan.rank_limit]
        lines = [
            "以下是当前检索结果中的播放量榜单：",
            "",
            "| 排名 | 标题 | 作者 | 播放量 | 发布日期 | 视频链接 |",
            "| --- | --- | --- | ---: | --- | --- |",
        ]

        for index, row in enumerate(selected_rows, start=1):
            safe_title = row["title"].replace("|", " ").replace("\n", " ")
            safe_author = row["author"].replace("|", " ").replace("\n", " ")
            safe_date = row["published_at"].replace("|", " ")
            safe_link = row["link"].replace("|", "%7C")
            lines.append(
                f"| {index} | {safe_title} | {safe_author} | {row['plays']:,} | "
                f"{safe_date} | {safe_link} |"
            )

        lines.extend(
            [
                "",
                "说明：榜单仅基于本次检索和时间筛选后的结果，未命中的视频不会出现在表中。",
            ]
        )
        return "\n".join(lines)

    async def retrieve(self, state):
        print("---节点：开始检索---")
        question = str(state.get("input") or "").strip()
        try:
            documents = await self.retriever.get_retriever(question=question)
        except Exception as exc:
            print(f"B站检索失败：{exc}")
            return {
                "documents": [],
                "input": question,
                "retrieval_error": "B站数据暂时无法访问，请稍后重试。",
            }
        print(f"检索完成，文档数：{len(documents)}")
        return {"documents": documents, "input": question}

    def _generate_answer(self, question: str, documents, ranking_markdown: str | None) -> str:
        """Return model-authored analysis text only.

        ``ranking_markdown`` is used as grounding context for the model, but
        is never echoed back in the return value: the ranking table itself is
        rendered by the frontend directly from ``sources``, so ``generation``
        stays text-only per the sources/generation split.
        """
        context = self.build_context(documents)
        if ranking_markdown:
            context = f"本地已按播放量排序的榜单：\n{ranking_markdown}\n\n{context}"

        try:
            return self.generate_chain.invoke({"context": context, "input": question})
        except Exception as exc:
            print(f"模型生成失败：{exc}")
            return (
                "已完成 B 站检索，但本地模型暂时无法生成分析。"
                "检索结果和来源视频已保留，请稍后重试。"
            )

    def generate(self, state):
        print("---节点：生成响应---")

        question = str(state.get("input") or "").strip()
        documents = state.get("documents") or []
        sources = self.build_sources(documents)

        if not documents:
            retrieval_error = str(state.get("retrieval_error") or "").strip()
            return {
                "documents": [],
                "sources": [],
                "input": question,
                "generation": retrieval_error or "当前检索没有返回符合条件的视频，请调整主题或时间范围后重试。",
            }

        plan = build_query_plan(question)
        ranking_markdown = self.build_ranking_markdown(question, documents) if plan.wants_ranking else None

        # 纯榜单请求不调用模型，前端会直接基于 sources 渲染表格；
        # 榜单同时要求总结时，把榜单作为上下文喂给模型，只返回文本分析。
        if ranking_markdown and not plan.wants_analysis:
            generation = "已生成播放量榜单，见下方表格。"
        else:
            generation = self._generate_answer(question, documents, ranking_markdown)

        print(f"生成响应成功，长度：{len(generation)}")
        return {
            "documents": documents,
            "sources": sources,
            "input": question,
            "generation": generation,
        }
