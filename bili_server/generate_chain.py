import os
from langchain.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser

from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv())


def create_generate_chain(llm):
    """
    Creates a generate chain for answering bilibili-related questions.

    Args:
        llm (LLM): The language model to use for generating responses.

    Returns:
        A callable function that takes a context and a question as input and returns a string response.
    """
    generate_template = """
    你是一名中文视频情报助手，负责根据给定的 B 站检索上下文回答用户问题。

    请严格遵守以下规则：
    1. 只使用 <context></context> 中提供的信息作答，不要编造不存在的数据。
    2. 始终使用简体中文。
    3. 先直接给结果，再给必要的简要说明，不要复述题目。
    4. 如果用户要榜单、排序、对比、推荐，优先输出 Markdown 表格或编号列表。
    5. 除非用户明确要求写代码，否则不要输出 Python 代码。
    6. 如果上下文信息不足，请明确说明“当前检索结果不足以支持更准确的结论”。
    7. 回答保持信息充分，使用清晰的小标题、列表或表格组织内容，避免只有一句笼统结论。
    8. 如果上下文包含“本地已按播放量排序的榜单”，不要重复整张榜单，重点回答用户要求的总结、比较或建议。

    <context>
    {context}
    </context>

    <question>
    {input}
    </question>
    """

    generate_prompt = PromptTemplate(template=generate_template, input_variables=["context", "input"])

    # 没有StrOutputParser() 输出可能如下所示：
    # {
    #     "content": "This is the response from the LLM.",
    #     "metadata": {
    #         "confidence": 0.8,
    #         "response_time": 0.5
    #     }
    # }

    # 使用StrOutputParser() ，它看起来像这样：
    # This is the response from the LLM.

    # Create the generate chain
    generate_chain = generate_prompt | llm | StrOutputParser()

    return generate_chain
