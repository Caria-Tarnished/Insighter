from __future__ import annotations

import html
import re
from datetime import datetime
from typing import Any, Iterable, Sequence, TypedDict

from bilibili_api import search


class VideoRecord(TypedDict):
    video_id: str
    title: str
    author: str
    category: str
    video_type: str
    url: str
    description: str
    plays: int
    danmakus: int
    favorites: int
    comments: int
    likes: int
    duration: str
    tags: list[str]
    published_at: str
    published_ts: int
    search_term: str


def _clean_text(value: Any) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _to_count(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return max(0, int(value))

    text = str(value or "").strip().replace(",", "")
    match = re.search(r"(\d+(?:\.\d+)?)\s*([万亿]?)", text)
    if match:
        number = float(match.group(1))
        multiplier = {"万": 10_000, "亿": 100_000_000}.get(match.group(2), 1)
        return max(0, int(number * multiplier))

    digits = re.sub(r"\D", "", text)
    return int(digits) if digits else 0


def _to_publication(value: Any) -> tuple[int, str]:
    try:
        timestamp = int(float(value))
    except (TypeError, ValueError):
        return 0, ""

    if timestamp <= 0:
        return 0, ""

    if timestamp > 10_000_000_000:
        timestamp //= 1000

    try:
        published_at = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")
    except (OverflowError, OSError, ValueError):
        return 0, ""
    return timestamp, published_at


def _deduplicate(records: Iterable[VideoRecord]) -> list[VideoRecord]:
    unique_records: list[VideoRecord] = []
    seen: set[str] = set()

    for record in records:
        identifier = record["video_id"] or record["url"] or record["title"]
        if not identifier or identifier in seen:
            continue
        seen.add(identifier)
        unique_records.append(record)

    return unique_records


def process_search_results(results: Iterable[dict[str, Any]], search_term: str = "") -> list[VideoRecord]:
    """Normalize Bilibili search result blocks into one record per video.

    Only ``result_type == "video"`` blocks are processed. Other block types
    (activity, bangumi, user, ...) share the same ``data``/``title`` shape
    but are not videos and lack fields like ``play``/``pubdate``, so mixing
    them in would silently produce fake zero-play records.
    """
    records: list[VideoRecord] = []

    for result in results:
        if result.get("result_type") != "video":
            continue

        for item in result.get("data") or []:
            title = _clean_text(item.get("title"))
            if not title:
                continue

            published_ts, published_at = _to_publication(item.get("pubdate"))
            tags = [tag.strip() for tag in str(item.get("tag") or "").split(",") if tag.strip()]
            video_id = str(item.get("bvid") or item.get("aid") or "")

            records.append(
                {
                    "video_id": video_id,
                    "title": title,
                    "author": _clean_text(item.get("author")) or "未知作者",
                    "category": _clean_text(item.get("typename")) or "未分类",
                    "video_type": _clean_text(item.get("type")) or "video",
                    "url": _clean_text(item.get("arcurl") or item.get("url")),
                    "description": _clean_text(item.get("description")),
                    "plays": _to_count(item.get("play")),
                    "danmakus": _to_count(item.get("video_review")),
                    "favorites": _to_count(item.get("favorites")),
                    "comments": _to_count(item.get("review")),
                    "likes": _to_count(item.get("like")),
                    "duration": _clean_text(item.get("duration")),
                    "tags": tags,
                    "published_at": published_at,
                    "published_ts": published_ts,
                    "search_term": search_term,
                }
            )

    return _deduplicate(records)


async def get_video_detail_info(keyword: str, page: int = 1) -> dict[str, Any]:
    """Return one raw search response for callers that need the original payload."""
    return await search.search(keyword=keyword, page=page)


async def bilibili_detail_pipeline(
    keywords: Sequence[str],
    max_pages: int = 1,
) -> list[VideoRecord]:
    """Search every keyword/page and return deduplicated structured video records."""
    clean_keywords = list(dict.fromkeys(keyword.strip() for keyword in keywords if keyword and keyword.strip()))
    if not clean_keywords:
        return []

    page_count = max(1, min(int(max_pages), 5))
    records: list[VideoRecord] = []
    failures: list[Exception] = []

    for keyword in clean_keywords:
        for current_page in range(1, page_count + 1):
            try:
                response = await search.search(keyword=keyword, page=current_page)
            except Exception as exc:
                failures.append(exc)
                print(f"B站搜索失败：keyword={keyword} page={current_page} error={exc}")
                continue

            page_records = process_search_results(response.get("result") or [], search_term=keyword)
            records.extend(page_records)
            print(
                f"B站搜索完成：keyword={keyword} page={current_page} "
                f"videos={len(page_records)}"
            )

    records = _deduplicate(records)
    if not records and failures:
        raise RuntimeError("B站搜索未返回可用视频，请稍后重试。") from failures[-1]

    return records


async def bilibili_detail_pipiline(keywords: Sequence[str], page: int = 1) -> list[VideoRecord]:
    """Backward-compatible alias for the original misspelled public function."""
    return await bilibili_detail_pipeline(keywords=keywords, max_pages=page)
