import asyncio
import time
import unittest
from unittest.mock import AsyncMock, patch

from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda

from bili_server.document_loader import DocumentLoader
from bili_server.nodes import GraphNodes
from bili_server.query import build_query_plan
from bilibili_tools import get_bilibi


def make_item(identifier: str, title: str, plays, pubdate: int = 1_800_000_000) -> dict:
    return {
        "aid": identifier,
        "title": f"<em class=\"keyword\">{title}</em>",
        "author": "测试作者",
        "typename": "科技",
        "type": "video",
        "arcurl": f"https://www.bilibili.com/video/{identifier}",
        "description": "测试简介",
        "play": plays,
        "video_review": 12,
        "favorites": 34,
        "review": 56,
        "like": 78,
        "duration": "12:34",
        "tag": "AI, Agent",
        "pubdate": pubdate,
    }


def make_video_block(items: list) -> dict:
    """Wrap items the way the real search API wraps a video result block."""
    return {"result_type": "video", "data": items}


class VideoPipelineTests(unittest.TestCase):
    def test_process_search_results_returns_one_structured_record_per_video(self):
        records = get_bilibi.process_search_results(
            [make_video_block([make_item("1", "视频一", "1.2万"), make_item("2", "视频二", 2500)])],
            search_term="AI Agent",
        )

        self.assertEqual([record["title"] for record in records], ["视频一", "视频二"])
        self.assertEqual(records[0]["plays"], 12000)
        self.assertEqual(records[0]["comments"], 56)
        self.assertEqual(records[0]["likes"], 78)
        self.assertEqual(records[0]["duration"], "12:34")
        self.assertEqual(records[0]["tags"], ["AI", "Agent"])
        self.assertEqual(records[0]["search_term"], "AI Agent")

    def test_process_search_results_ignores_non_video_blocks(self):
        """Blocks like ``activity`` share the data/title shape but are not
        videos and lack play/pubdate — mixing them in produces fake
        zero-play records, so only ``result_type == "video"`` is kept."""
        activity_block = {
            "result_type": "activity",
            "data": [{"title": "热门活动", "url": "https://www.bilibili.com/activity/1"}],
        }
        records = get_bilibi.process_search_results(
            [activity_block, make_video_block([make_item("1", "视频一", 100)])],
            search_term="AI",
        )

        self.assertEqual([record["title"] for record in records], ["视频一"])

    def test_pipeline_processes_all_keywords_and_pages(self):
        calls = []

        async def fake_search(keyword: str, page: int):
            calls.append((keyword, page))
            return {"result": [make_video_block([make_item(f"{keyword}-{page}", f"{keyword}{page}", page * 100)])]}

        with patch.object(get_bilibi.search, "search", new=AsyncMock(side_effect=fake_search)):
            records = asyncio.run(get_bilibi.bilibili_detail_pipeline(["AI", "Agent"], max_pages=2))

        self.assertEqual(calls, [("AI", 1), ("AI", 2), ("Agent", 1), ("Agent", 2)])
        self.assertEqual(len(records), 4)

    def test_document_loader_preserves_metadata(self):
        record = get_bilibi.process_search_results(
            [make_video_block([make_item("1", "结构化视频", 1234)])],
            search_term="AI",
        )[0]
        loader = DocumentLoader()

        with patch.object(
            get_bilibi,
            "bilibili_detail_pipeline",
            new=AsyncMock(return_value=[record]),
        ):
            docs = asyncio.run(loader.get_docs(["AI"], max_pages=1))

        self.assertEqual(len(docs), 1)
        self.assertEqual(docs[0].metadata["title"], "结构化视频")
        self.assertEqual(docs[0].metadata["plays"], 1234)
        self.assertEqual(docs[0].metadata["likes"], 78)
        self.assertEqual(docs[0].metadata["duration"], "12:34")
        self.assertIn("标题：结构化视频", docs[0].page_content)

    def test_query_plan_extracts_topic_time_and_rank_limit(self):
        plan = build_query_plan("给出最近 7 天 AI Agent 相关视频的播放量榜单，并总结前三名的共同特点")

        self.assertEqual(plan.search_terms, ("AI Agent",))
        self.assertEqual(plan.time_window_days, 7)
        self.assertEqual(plan.rank_limit, 3)
        self.assertTrue(plan.wants_ranking)
        self.assertTrue(plan.wants_analysis)

    def test_time_filter_and_ranking_use_metadata(self):
        now = 1_800_000_000
        recent = Document(
            page_content="最近视频",
            metadata={"title": "最近视频", "plays": 100, "published_ts": now - 2 * 86400},
        )
        old = Document(
            page_content="旧视频",
            metadata={"title": "旧视频", "plays": 900, "published_ts": now - 10 * 86400},
        )
        loader = DocumentLoader()

        filtered = loader.filter_by_time_window([recent, old], days=7, now_ts=now)
        ranked = loader.sort_by_plays([recent, old])

        self.assertEqual([doc.metadata["title"] for doc in filtered], ["最近视频"])
        self.assertEqual([doc.metadata["title"] for doc in ranked], ["旧视频", "最近视频"])

    def test_get_retriever_applies_time_filter_before_play_ranking(self):
        now = int(time.time())
        records = get_bilibi.process_search_results(
            [
                make_video_block(
                    [
                        make_item("recent-low", "AI 最近低播放", 100, now - 2 * 86400),
                        make_item("recent-high", "AI 最近高播放", 900, now - 3 * 86400),
                        make_item("old-high", "AI 旧高播放", 9999, now - 20 * 86400),
                    ]
                )
            ],
            search_term="AI",
        )
        loader = DocumentLoader()
        plan = build_query_plan("给出最近 7 天 AI 视频的播放量榜单")

        with patch.object(
            get_bilibi,
            "bilibili_detail_pipeline",
            new=AsyncMock(return_value=records),
        ):
            docs = asyncio.run(loader.get_retriever(plan.question, plan=plan))

        self.assertEqual([doc.metadata["title"] for doc in docs], ["AI 最近高播放", "AI 最近低播放"])

    def test_ranking_request_can_include_model_analysis(self):
        llm = RunnableLambda(lambda _: "前三名的共同特点是标题明确，且集中在实用场景。")
        nodes = GraphNodes(llm=llm, retriever=None)
        docs = [
            Document(
                page_content="标题：视频一",
                metadata={
                    "video_id": "1",
                    "title": "视频一",
                    "author": "作者一",
                    "plays": 200,
                    "published_at": "2026-08-01 12:00:00",
                    "url": "https://www.bilibili.com/video/1",
                    "description": "简介一",
                },
            ),
            Document(
                page_content="标题：视频二",
                metadata={
                    "video_id": "2",
                    "title": "视频二",
                    "author": "作者二",
                    "plays": 100,
                    "published_at": "2026-08-01 12:00:00",
                    "url": "https://www.bilibili.com/video/2",
                    "description": "简介二",
                },
            ),
        ]

        result = nodes.generate(
            {
                "input": "给出 AI Agent 播放量榜单，并总结前三名共同特点",
                "documents": docs,
            }
        )

        # generation 只保留模型文本分析；榜单表格由前端基于 sources 渲染。
        self.assertEqual(result["generation"], "前三名的共同特点是标题明确，且集中在实用场景。")
        self.assertEqual(result["sources"][0]["title"], "视频一")

    def test_pure_ranking_without_analysis_skips_model_call(self):
        def fail_if_called(_):
            raise AssertionError("纯榜单请求不应调用模型")

        nodes = GraphNodes(llm=RunnableLambda(fail_if_called), retriever=None)
        docs = [
            Document(
                page_content="标题：视频一",
                metadata={"video_id": "1", "title": "视频一", "plays": 200, "url": "https://www.bilibili.com/video/1"},
            ),
        ]

        result = nodes.generate({"input": "给出 AI Agent 播放量榜单", "documents": docs})

        self.assertEqual(result["generation"], "已生成播放量榜单，见下方表格。")
        self.assertEqual(result["sources"][0]["title"], "视频一")

    def test_model_failure_returns_sources_instead_of_raising(self):
        def fail_generation(_):
            raise RuntimeError("ollama timeout")

        nodes = GraphNodes(llm=RunnableLambda(fail_generation), retriever=None)
        docs = [
            Document(
                page_content="\u6807\u9898\uff1a\u6d4b\u8bd5\u89c6\u9891",
                metadata={
                    "video_id": "1",
                    "title": "\u6d4b\u8bd5\u89c6\u9891",
                    "plays": 100,
                    "url": "https://www.bilibili.com/video/1",
                },
            )
        ]

        result = nodes.generate({"input": "\u8c03\u7814 AI \u89c6\u9891", "documents": docs})

        self.assertEqual(result["sources"][0]["title"], "\u6d4b\u8bd5\u89c6\u9891")
        self.assertIn("\u672c\u5730\u6a21\u578b", result["generation"])

    def test_retrieve_failure_is_returned_as_a_user_facing_message(self):
        class FailingRetriever:
            async def get_retriever(self, question: str):
                raise RuntimeError("network unavailable")

        nodes = GraphNodes(llm=RunnableLambda(lambda _: "unused"), retriever=FailingRetriever())
        retrieved = asyncio.run(nodes.retrieve({"input": "AI Agent 视频"}))
        result = nodes.generate(retrieved)

        self.assertEqual(result["documents"], [])
        self.assertEqual(result["sources"], [])
        self.assertIn("B站数据暂时无法访问", result["generation"])


if __name__ == "__main__":
    unittest.main()
