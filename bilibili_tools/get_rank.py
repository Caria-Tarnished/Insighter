from __future__ import annotations

import time
from typing import Any, TypedDict

from bilibili_api import hot as bili_hot

from bilibili_tools import get_bilibi


class RankVideoRecord(TypedDict):
    video_id: str
    title: str
    author: str
    tname: str
    tid: int
    url: str
    plays: int
    likes: int
    danmakus: int
    comments: int
    favorites: int
    coins: int
    shares: int
    duration_seconds: int
    published_at: str
    published_ts: int


# B站's official site-wide/category rank endpoints (bilibili_api.rank,
# video_zone.get_zone_top10) are frozen server-side — verified live: both
# return the identical snapshot dated ~2024-11 to ~2025-04 regardless of the
# day parameter. bilibili_api.hot.get_hot_videos() is the only endpoint in
# this library confirmed to return current data (checked live), but it has
# no category filter, so we fetch a shared pool and filter by tid ourselves.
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

# category key -> set of B站 tid values (parent + child sub-zones) belonging
# to it, extracted from bilibili_api.video_zone.get_zone_list()'s static
# category tree. "原创"/"新人" from the old RankType are dropped: they were
# content filters, not genres, and have no tid — unresolvable against this
# data source.
CATEGORY_TID_MAP: dict[str, set[int]] = {
    "technology": {95, 188, 230, 231, 232},
    "knowledge": {36, 122, 124, 201, 207, 208, 209, 228, 229},
    "game": {4, 17, 19, 65, 121, 136, 171, 172, 173},
    "life": {21, 138, 160, 161, 162, 239, 250, 251, 254},
    "ent": {5, 71, 137, 241, 242},
    "douga": {8},
    "music": {9},
    "dance": {10},
    "sports": {14},
    "car": {15},
    "food": {17},
    "animal": {18},
    "kichiku": {20},
    "fashion": {22},
    "cinephile": {25},
    "movie": {23},
    "tv": {11},
    "variety": {6},
    "documentary": {177},
    "bangumi": {13, 32, 33, 51, 152},
    "guochuang": {153, 167, 168, 169, 170, 195},
}

DEFAULT_CATEGORY_KEYS = ["technology", "knowledge", "game", "life", "ent"]

ALLOWED_DAY_WINDOWS = (3, 7, 30)

_POOL_PAGE_SIZE = 50
_POOL_PAGE_COUNT = 8  # ~400 items, fetched concurrently
_POOL_CACHE_TTL_SECONDS = 600
_pool_cache: dict[str, tuple[float, list[RankVideoRecord]]] = {}


def _process_hot_item(item: dict[str, Any]) -> RankVideoRecord:
    stat = item.get("stat") or {}
    owner = item.get("owner") or {}
    published_ts, published_at = get_bilibi._to_publication(item.get("pubdate"))
    bvid = str(item.get("bvid") or "")

    return {
        "video_id": bvid,
        "title": get_bilibi._clean_text(item.get("title")),
        "author": get_bilibi._clean_text(owner.get("name")) or "未知作者",
        "tname": get_bilibi._clean_text(item.get("tname")) or "未分类",
        "tid": int(item.get("tid") or 0),
        "url": f"https://www.bilibili.com/video/{bvid}" if bvid else "",
        "plays": get_bilibi._to_count(stat.get("view")),
        "likes": get_bilibi._to_count(stat.get("like")),
        "danmakus": get_bilibi._to_count(stat.get("danmaku")),
        "comments": get_bilibi._to_count(stat.get("reply")),
        "favorites": get_bilibi._to_count(stat.get("favorite")),
        "coins": get_bilibi._to_count(stat.get("coin")),
        "shares": get_bilibi._to_count(stat.get("share")),
        "duration_seconds": get_bilibi._to_count(item.get("duration")),
        "published_at": published_at,
        "published_ts": published_ts,
    }


async def _get_hot_pool(now_ts: float | None = None) -> list[RankVideoRecord]:
    """Shared, category-agnostic pool of currently-hot videos.

    Fetched once and cached; get_category_rank() filters this same pool by
    tid + published_ts, so every (category, day) combination is a cheap
    in-memory operation instead of a separate upstream call.
    """
    now_ts = now_ts if now_ts is not None else time.time()
    cached = _pool_cache.get("pool")
    if cached and now_ts - cached[0] < _POOL_CACHE_TTL_SECONDS:
        return cached[1]

    # Sequential, not asyncio.gather: concurrent calls to this endpoint were
    # verified live to collapse to duplicate/near-duplicate pages (all
    # requests racing on the same underlying session state), returning only
    # ~60 unique items instead of ~400. Sequential pagination is what
    # get_bilibi.bilibili_detail_pipeline already does, for the same reason.
    records: list[RankVideoRecord] = []
    seen_ids: set[str] = set()
    for page in range(1, _POOL_PAGE_COUNT + 1):
        data = await bili_hot.get_hot_videos(pn=page, ps=_POOL_PAGE_SIZE)
        for item in data.get("list") or []:
            record = _process_hot_item(item)
            if record["video_id"] and record["video_id"] in seen_ids:
                continue
            seen_ids.add(record["video_id"])
            records.append(record)
        if data.get("no_more"):
            break

    _pool_cache["pool"] = (now_ts, records)
    return records


async def get_category_rank(
    category: str, day: int = 7, now_ts: float | None = None
) -> list[RankVideoRecord]:
    """Trending videos for a B站 category within the last `day` days.

    No keyword involved — filters a shared hot-video pool by category (tid)
    and recency, both computed here rather than upstream (see module
    docstring for why: the official category-rank endpoints are frozen).
    """
    if category not in CATEGORY_TID_MAP:
        raise ValueError(f"未知分区：{category}")
    if day not in ALLOWED_DAY_WINDOWS:
        raise ValueError(f"时间窗口只支持 {ALLOWED_DAY_WINDOWS} 天")

    now_ts = now_ts if now_ts is not None else time.time()
    pool = await _get_hot_pool(now_ts=now_ts)

    tids = CATEGORY_TID_MAP[category]
    cutoff = now_ts - day * 86400
    matched = [
        record for record in pool if record["tid"] in tids and record["published_ts"] >= cutoff
    ]
    matched.sort(key=lambda record: record["plays"], reverse=True)
    return matched


def aggregate_by_subcategory(records: list[RankVideoRecord]) -> list[dict[str, Any]]:
    """Group rank records by their tname (sub-category) — this is the
    "哪个题材最火" view, computed for free from data already fetched."""
    grouped: dict[str, dict[str, Any]] = {}
    for record in records:
        tname = record["tname"]
        bucket = grouped.setdefault(tname, {"tname": tname, "video_count": 0, "total_plays": 0})
        bucket["video_count"] += 1
        bucket["total_plays"] += record["plays"]
    return sorted(grouped.values(), key=lambda item: item["total_plays"], reverse=True)
