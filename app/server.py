import os
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from langserve import add_routes
from typing import Any

from pydantic import BaseModel, Field
from utils import create_workflow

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


app = FastAPI(
    title="视频情报台 API",
    version="1.0",
    description="用于 B 站内容检索、排行整理与中文分析输出的轻量接口服务。"
)


@app.get("/")
async def redirect_root_to_docs():
    return RedirectResponse("/docs")


# 添加路由
add_routes(
    app,
    chain.with_types(input_type=Input, output_type=Output),
    path=CHAT_ROUTE,
)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="localhost", port=SERVER_PORT)
