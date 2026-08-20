import os
import threading

import httpx
from langchain_core.runnables import RunnableLambda
from langchain_openai import ChatOpenAI

from bili_server.document_loader import DocumentLoader
from bili_server.graph import GraphState
from bili_server.nodes import GraphNodes
from langgraph.graph import END, StateGraph

DEFAULT_REMOTE_MODEL = "gpt-4o-mini"
DEFAULT_LOCAL_MODEL = "gemma3:4b"
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_TIMEOUT_SECONDS = 360.0

# A local Ollama instance processes one generation at a time reliably.
_OLLAMA_REQUEST_LOCK = threading.Lock()


def is_ollama_provider(base_url: str | None, provider: str | None) -> bool:
    provider_name = (provider or "").strip().lower()
    normalized_url = (base_url or "").strip().rstrip("/")

    return (
        provider_name == "ollama"
        or normalized_url.startswith("http://127.0.0.1:11434")
        or normalized_url.startswith("http://localhost:11434")
    )


def normalize_ollama_url(base_url: str | None) -> str:
    if not base_url:
        return DEFAULT_OLLAMA_URL

    normalized = base_url.strip().rstrip("/")
    if normalized.endswith("/v1"):
        normalized = normalized[:-3]
    return normalized


def get_positive_float_env(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


def create_ollama_runnable(model: str, base_url: str | None):
    ollama_url = normalize_ollama_url(base_url)
    model_name = model or os.getenv("model") or DEFAULT_LOCAL_MODEL
    num_predict = int(os.getenv("OLLAMA_NUM_PREDICT", "700"))
    keep_alive = os.getenv("OLLAMA_KEEP_ALIVE", "10m")
    timeout_seconds = get_positive_float_env(
        "OLLAMA_TIMEOUT_SECONDS", DEFAULT_OLLAMA_TIMEOUT_SECONDS
    )

    def invoke_ollama(prompt_value):
        prompt_text = prompt_value.to_string() if hasattr(prompt_value, "to_string") else str(prompt_value)
        payload = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt_text}],
            "stream": False,
            "options": {
                "temperature": 0,
                "num_predict": num_predict,
            },
            "keep_alive": keep_alive,
        }

        try:
            with _OLLAMA_REQUEST_LOCK:
                with httpx.Client(
                    timeout=httpx.Timeout(timeout_seconds), trust_env=False
                ) as client:
                    response = client.post(f"{ollama_url}/api/chat", json=payload)
                    response.raise_for_status()
                    data = response.json()
        except Exception as exc:
            raise RuntimeError(f"本地模型调用失败：{exc}") from exc

        message = data.get("message", {}).get("content", "").strip()
        if not message:
            raise RuntimeError("本地模型没有返回可用内容。")

        return message

    return RunnableLambda(invoke_ollama)


def create_chat_llm(api_key: str, model: str):
    """Create a chat model client compatible with local Ollama or OpenAI-style APIs."""

    base_url = os.getenv("OPENAI_BASE_URL") or None
    provider = os.getenv("LLM_PROVIDER") or None
    model_name = model or os.getenv("model") or DEFAULT_REMOTE_MODEL

    if is_ollama_provider(base_url, provider):
        return create_ollama_runnable(model=model_name, base_url=base_url)

    llm_kwargs = {
        "api_key": api_key,
        "model": model_name,
        "temperature": 0,
        "max_tokens": 1100,
        "timeout": 60,
    }

    if base_url:
        llm_kwargs["base_url"] = base_url
        if "deepseek" in base_url.lower():
            llm_kwargs["extra_body"] = {"thinking": {"type": "disabled"}}

    return ChatOpenAI(**llm_kwargs)


def create_parser_components(api_key: str, model: str):
    """
    创建轻量问答流程所需的组件。

    Args:
    api_key (str): 用于访问OpenAI服务的API密钥。

    Returns:
    dict: 包含检索器和模型实例的字典。
    """

    # 创建 retriever 实例，用于文档检索
    retriever = DocumentLoader()

    # 创建模型实例，支持本地 Ollama 或其他 OpenAI 兼容接口
    llm = create_chat_llm(api_key=api_key, model=model)

    # 返回轻量流程所需的组件，避免一次提问触发多轮模型评估
    return {
        "llm": llm,
        "retriever": retriever,
    }


def create_workflow(api_key: str, model: str):
    """
    创建并初始化工作流以及其组成的节点和边。

    Returns:
    StateGraph: 完全初始化和编译好的工作流对象。
    """

    components = create_parser_components(api_key, model)
    llm = components["llm"]
    retriever = components["retriever"]

    # 初始化图结构
    workflow = StateGraph(GraphState)

    # 创建图节点的实例
    graph_nodes = GraphNodes(llm, retriever)

    # 定义节点
    workflow.add_node("retrieve", graph_nodes.retrieve)  # retrieve documents
    workflow.add_node("generate", graph_nodes.generate)  # generate answers

    # 创建图
    workflow.set_entry_point("retrieve")
    workflow.add_edge("retrieve", "generate")
    workflow.add_edge("generate", END)

    # 编译图
    chain = workflow.compile()
    return chain


if __name__ == '__main__':
    from dotenv import load_dotenv, find_dotenv

    load_dotenv(find_dotenv())

    create_workflow(os.getenv('OPENAI_API_KEY'),
                    os.getenv('model'),
                    )
