import os
import sys
import unittest

# app/client.py is executed by Streamlit with app/ as sys.path[0] (not imported
# as the `app` package), so importing it the same way here avoids triggering
# app/__init__.py's `from utils import *` and avoids calling any st.* function
# at import time (those only run inside main(), guarded by __name__ == "__main__").
APP_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import client  # noqa: E402


class ClientDataPrepTests(unittest.TestCase):
    def test_normalize_sources_fills_defaults_and_keeps_typed_fields(self):
        sources = client.normalize_sources(
            [{"video_id": "1", "title": "视频一", "plays": "120", "likes": 5, "tags": ["AI", " ", "Agent"]}]
        )

        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["plays"], 120)
        self.assertEqual(sources[0]["author"], "未知作者")
        self.assertEqual(sources[0]["tags"], ["AI", "Agent"])

    def test_normalize_sources_deduplicates_by_identifier(self):
        raw = [
            {"video_id": "1", "title": "视频一", "plays": 10},
            {"video_id": "1", "title": "视频一（重复）", "plays": 20},
        ]
        sources = client.normalize_sources(raw)
        self.assertEqual(len(sources), 1)

    def test_normalize_sources_respects_limit(self):
        raw = [{"video_id": str(i), "title": f"视频{i}", "plays": i} for i in range(10)]
        self.assertEqual(len(client.normalize_sources(raw, limit=3)), 3)
        self.assertEqual(len(client.normalize_sources(raw)), 10)

    def test_top_n_plays_chart_data_sorts_descending(self):
        sources = [
            {"title": "低播放", "author": "x", "plays": 10},
            {"title": "高播放", "author": "y", "plays": 500},
        ]
        df = client.top_n_plays_chart_data(sources, top_n=10)
        self.assertEqual(list(df["title"]), ["高播放", "低播放"])

    def test_top_n_plays_chart_data_empty_when_no_sources(self):
        self.assertTrue(client.top_n_plays_chart_data([]).empty)

    def test_top_n_plays_chart_data_truncates_long_titles_for_display(self):
        long_title = "手把手教你快速打造自己的专属智能体，一次性搞懂AI大模型智能体开发，学完薪资翻倍！"
        sources = [{"title": long_title, "author": "x", "plays": 10}]
        df = client.top_n_plays_chart_data(sources)
        self.assertEqual(df.iloc[0]["title"], long_title)
        self.assertLessEqual(len(df.iloc[0]["title_short"]), 24)
        self.assertTrue(df.iloc[0]["title_short"].endswith("…"))

    def test_top_n_plays_chart_data_keeps_short_titles_unchanged(self):
        df = client.top_n_plays_chart_data([{"title": "短标题", "author": "x", "plays": 10}])
        self.assertEqual(df.iloc[0]["title_short"], "短标题")

    def test_author_aggregation_chart_data_sums_plays_per_author(self):
        sources = [
            {"author": "作者A", "plays": 100},
            {"author": "作者A", "plays": 50},
            {"author": "作者B", "plays": 30},
        ]
        df = client.author_aggregation_chart_data(sources)
        row_a = df[df["author"] == "作者A"].iloc[0]
        self.assertEqual(row_a["plays"], 150)
        self.assertEqual(row_a["video_count"], 2)

    def test_tag_frequency_chart_data_counts_occurrences(self):
        sources = [
            {"tags": ["AI", "Agent"]},
            {"tags": ["AI"]},
            {"tags": []},
        ]
        df = client.tag_frequency_chart_data(sources)
        counts = dict(zip(df["tag"], df["count"]))
        self.assertEqual(counts, {"AI": 2, "Agent": 1})

    def test_tag_frequency_chart_data_empty_when_no_tags(self):
        self.assertTrue(client.tag_frequency_chart_data([{"tags": []}]).empty)

    def test_published_date_scatter_data_drops_unparseable_dates(self):
        sources = [
            {"title": "有效日期", "published_at": "2026-08-01 12:00:00", "plays": 10},
            {"title": "未知日期", "published_at": "未知", "plays": 5},
        ]
        df = client.published_date_scatter_data(sources)
        self.assertEqual(list(df["title"]), ["有效日期"])

    def test_build_ranking_table_orders_and_labels_columns(self):
        sources = [
            {"title": "视频一", "author": "作者一", "plays": 100, "likes": 10, "published_at": "2026-08-01", "link": "https://x.com/1"},
        ]
        table = client.build_ranking_table(sources)
        self.assertEqual(
            list(table.columns), ["排名", "标题", "作者", "播放量", "点赞数", "发布日期", "视频链接"]
        )
        self.assertEqual(table.iloc[0]["排名"], 1)

    def test_build_ranking_table_uses_none_for_missing_link(self):
        table = client.build_ranking_table([{"title": "无链接视频", "author": "x", "plays": 1, "likes": 0, "published_at": "未知", "link": ""}])
        self.assertIsNone(table.iloc[0]["视频链接"])

    def test_normalize_rank_videos_fills_defaults(self):
        videos = client.normalize_rank_videos(
            [{"video_id": "BV1", "title": "视频一", "plays": "1000", "tname": "数码"}]
        )
        self.assertEqual(len(videos), 1)
        self.assertEqual(videos[0]["plays"], 1000)
        self.assertEqual(videos[0]["tname"], "数码")
        self.assertEqual(videos[0]["author"], "未知作者")

    def test_build_rank_table_orders_and_labels_columns(self):
        videos = [
            {"title": "视频一", "tname": "数码", "author": "作者一", "plays": 100, "likes": 10, "published_at": "2026-08-01", "link": "https://x.com/1"},
        ]
        table = client.build_rank_table(videos)
        self.assertEqual(
            list(table.columns),
            ["排名", "标题", "细分题材", "作者", "播放量", "点赞数", "发布日期", "视频链接"],
        )

    def test_subcategory_aggregation_chart_data_sorts_by_plays(self):
        subcategories = [
            {"tname": "数码", "video_count": 5, "total_plays": 100},
            {"tname": "计算机技术", "video_count": 2, "total_plays": 900},
        ]
        df = client.subcategory_aggregation_chart_data(subcategories)
        self.assertEqual(list(df["tname"]), ["计算机技术", "数码"])

    def test_subcategory_aggregation_chart_data_empty(self):
        self.assertTrue(client.subcategory_aggregation_chart_data([]).empty)


if __name__ == "__main__":
    unittest.main()
