import asyncio
import time
import unittest
from unittest.mock import AsyncMock, patch

from bilibili_tools import get_rank


def make_hot_item(bvid: str, title: str, view: int, tid: int, tname: str = "数码", pubdate: int = 1_800_000_000) -> dict:
    return {
        "bvid": bvid,
        "title": title,
        "tname": tname,
        "tid": tid,
        "owner": {"name": "测试作者"},
        "pubdate": pubdate,
        "duration": 600,
        "stat": {
            "view": view,
            "like": 10,
            "danmaku": 20,
            "reply": 30,
            "favorite": 40,
            "coin": 50,
            "share": 60,
        },
    }


class RankPipelineTests(unittest.TestCase):
    def setUp(self):
        get_rank._pool_cache.clear()

    def test_get_category_rank_processes_and_filters_by_category_and_recency(self):
        now = time.time()
        tech_tid = next(iter(get_rank.CATEGORY_TID_MAP["technology"]))
        pages = [
            {
                "list": [
                    make_hot_item("BV1", "科技视频", 1000, tid=tech_tid, pubdate=int(now - 86400)),
                    make_hot_item("BV2", "游戏视频", 500, tid=4, pubdate=int(now - 86400)),
                    make_hot_item("BV3", "过期科技视频", 200, tid=tech_tid, pubdate=int(now - 100 * 86400)),
                ],
                "no_more": True,
            }
        ]
        fake_get_hot_videos = AsyncMock(side_effect=pages)

        with patch.object(get_rank.bili_hot, "get_hot_videos", new=fake_get_hot_videos):
            records = asyncio.run(get_rank.get_category_rank("technology", day=7, now_ts=now))

        self.assertEqual([r["video_id"] for r in records], ["BV1"])
        record = records[0]
        self.assertEqual(record["title"], "科技视频")
        self.assertEqual(record["author"], "测试作者")
        self.assertEqual(record["plays"], 1000)
        self.assertEqual(record["comments"], 30)
        self.assertEqual(record["coins"], 50)
        self.assertEqual(record["url"], "https://www.bilibili.com/video/BV1")

    def test_unknown_category_raises(self):
        with self.assertRaises(ValueError):
            asyncio.run(get_rank.get_category_rank("not-a-real-category", day=7))

    def test_unsupported_day_raises(self):
        with self.assertRaises(ValueError):
            asyncio.run(get_rank.get_category_rank("technology", day=1))

    def test_pool_paginates_sequentially_until_no_more(self):
        pages = [
            {"list": [make_hot_item(f"BV{i}", f"视频{i}", i, tid=188)], "no_more": i == 2}
            for i in range(3)
        ]
        fake_get_hot_videos = AsyncMock(side_effect=pages)

        with patch.object(get_rank.bili_hot, "get_hot_videos", new=fake_get_hot_videos):
            pool = asyncio.run(get_rank._get_hot_pool(now_ts=1000.0))

        self.assertEqual(fake_get_hot_videos.call_count, 3)
        self.assertEqual(len(pool), 3)

    def test_pool_deduplicates_by_video_id(self):
        pages = [
            {"list": [make_hot_item("BV1", "视频一", 100, tid=188)], "no_more": False},
            {"list": [make_hot_item("BV1", "视频一重复", 100, tid=188)], "no_more": True},
        ]
        fake_get_hot_videos = AsyncMock(side_effect=pages)

        with patch.object(get_rank.bili_hot, "get_hot_videos", new=fake_get_hot_videos):
            pool = asyncio.run(get_rank._get_hot_pool(now_ts=1000.0))

        self.assertEqual(len(pool), 1)

    def test_pool_cache_hit_skips_second_fetch(self):
        pages = [{"list": [make_hot_item("BV1", "视频一", 100, tid=188)], "no_more": True}]
        fake_get_hot_videos = AsyncMock(side_effect=pages)

        with patch.object(get_rank.bili_hot, "get_hot_videos", new=fake_get_hot_videos):
            asyncio.run(get_rank._get_hot_pool(now_ts=1000.0))
            asyncio.run(get_rank._get_hot_pool(now_ts=1050.0))

        self.assertEqual(fake_get_hot_videos.call_count, 1)

    def test_pool_cache_expires_after_ttl(self):
        page = {"list": [make_hot_item("BV1", "视频一", 100, tid=188)], "no_more": True}
        fake_get_hot_videos = AsyncMock(side_effect=[page, page])

        with patch.object(get_rank.bili_hot, "get_hot_videos", new=fake_get_hot_videos):
            asyncio.run(get_rank._get_hot_pool(now_ts=1000.0))
            asyncio.run(get_rank._get_hot_pool(now_ts=1000.0 + get_rank._POOL_CACHE_TTL_SECONDS + 1))

        self.assertEqual(fake_get_hot_videos.call_count, 2)

    def test_aggregate_by_subcategory_groups_and_sorts(self):
        records = [
            {"tname": "数码", "plays": 100},
            {"tname": "计算机技术", "plays": 900},
            {"tname": "数码", "plays": 200},
        ]

        result = get_rank.aggregate_by_subcategory(records)

        self.assertEqual(result[0], {"tname": "计算机技术", "video_count": 1, "total_plays": 900})
        self.assertEqual(result[1], {"tname": "数码", "video_count": 2, "total_plays": 300})

    def test_aggregate_by_subcategory_empty_input(self):
        self.assertEqual(get_rank.aggregate_by_subcategory([]), [])


if __name__ == "__main__":
    unittest.main()
