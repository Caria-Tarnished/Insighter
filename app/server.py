import os
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from langserve import add_routes
from typing import Any

from pydantic import BaseModel, Field
from utils import create_workflow

from bilibili_tools.get_rank import aggregate_by_subcategory, get_category_rank

from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv())

CHAT_ROUTE = "/video_insight_chat"
SERVER_PORT = int(os.getenv("VIDEO_INSIGHT_PORT", "8001"))

# 初始化图节点的工作流
chain = create_workflow(os.getenv('OPENAI_API_KEY'),
                        os.getenv('model'),
                        )


class Input(BaseModel):
    input: str


class VideoSource(BaseModel):
    video_id: str = ""
    title: str
    author: str = "未知作者"
    category: str = "未分类"
    plays: int = 0
    danmakus: int = 0
    favorites: int = 0
    comments: int = 0
    likes: int = 0
    duration: str = ""
    tags: list[str] = Field(default_factory=list)
    published_at: str = "未知"
    link: str = ""
    preview: str = ""


class Output(BaseModel):
    input: str
    generation: str
    documents: list[Any]
    sources: list[VideoSource]


class RankVideoOut(BaseModel):
    video_id: str = ""
    title: str
    author: str = "未知作者"
    tname: str = "未分类"
    plays: int = 0
    likes: int = 0
    danmakus: int = 0
    comments: int = 0
    favorites: int = 0
    coins: int = 0
    shares: int = 0
    duration_seconds: int = 0
    published_at: str = "未知"
    link: str = ""


class SubcategoryStat(BaseModel):
    tname: str
    video_count: int
    total_plays: int


class CategoryRankOutput(BaseModel):
    category: str
    day: int
    videos: list[RankVideoOut]
    subcategories: list[SubcategoryStat]


app = FastAPI(
    title="视频情报台 API",
    version="1.0",
    description="用于 B 站内容检索、排行整理与中文分析输出的轻量接口服务。"
)


@app.get("/")
async def redirect_root_to_docs():
    return RedirectResponse("/docs")


@app.get("/category_rank", response_model=CategoryRankOutput)
async def category_rank(category: str, day: int = 7) -> CategoryRankOutput:
    """Keyword-free trending lookup: does not touch the LangGraph chain or the LLM."""
    try:
        records = await get_category_rank(category=category, day=day)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"B站排行榜获取失败：{exc}") from exc

    videos = [
        RankVideoOut(
            video_id=record["video_id"],
            title=record["title"],
            author=record["author"],
            tname=record["tname"],
            plays=record["plays"],
            likes=record["likes"],
            danmakus=record["danmakus"],
            comments=record["comments"],
            favorites=record["favorites"],
            coins=record["coins"],
            shares=record["shares"],
            duration_seconds=record["duration_seconds"],
            published_at=record["published_at"],
            link=record["url"],
        )
        for record in records
    ]
    subcategories = [SubcategoryStat(**item) for item in aggregate_by_subcategory(records)]
    return CategoryRankOutput(category=category, day=day, videos=videos, subcategories=subcategories)


# 添加路由
add_routes(
    app,
    chain.with_types(input_type=Input, output_type=Output),
    path=CHAT_ROUTE,
)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="localhost", port=SERVER_PORT)
