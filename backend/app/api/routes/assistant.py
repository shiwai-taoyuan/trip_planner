"""自然语言开放任务路由。"""

from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ...services.amap_service import get_amap_service
from ...services.open_task_parser import build_hotel_keyword, detect_intents, extract_city
from ...services.web_search_service import get_web_search_service

router = APIRouter(prefix="/assistant", tags=["开放任务助手"])


class AssistantQueryRequest(BaseModel):
    """自然语言任务请求。"""

    query: str = Field(..., min_length=2, description="自然语言任务描述")
    city: str = Field(default="", description="可选城市,为空则尝试从query提取")


class AssistantQueryResponse(BaseModel):
    """自然语言任务响应。"""

    success: bool
    message: str
    data: Dict[str, Any]


@router.post(
    "/query",
    response_model=AssistantQueryResponse,
    summary="自然语言开放任务",
    description="通过自然语言执行开放任务(当前支持天气查询、酒店查询、网络搜索)",
)
async def query_open_task(request: AssistantQueryRequest):
    """执行自然语言开放任务。"""
    query_text = request.query.strip()
    if not query_text:
        raise HTTPException(status_code=400, detail="query不能为空")

    intents = detect_intents(query_text)
    city = extract_city(query_text, request.city)
    web_search_service = get_web_search_service()
    tasks: List[Dict[str, Any]] = []
    errors: List[str] = []

    try:
        if "weather" in intents:
            try:
                amap_service = get_amap_service()
                weather_data = [item.model_dump() for item in amap_service.get_weather(city)[:4]]
                tasks.append(
                    {
                        "type": "weather",
                        "title": f"{city}天气查询",
                        "summary": f"已返回{len(weather_data)}条天气预报",
                        "items": weather_data,
                    }
                )
            except Exception as e:
                errors.append(f"weather任务失败: {str(e)}")

        if "hotel" in intents:
            try:
                amap_service = get_amap_service()
                keyword = build_hotel_keyword(query_text)
                hotels = [item.model_dump() for item in amap_service.search_poi(keywords=keyword, city=city, citylimit=True)[:6]]
                tasks.append(
                    {
                        "type": "hotel",
                        "title": f"{city}酒店查询",
                        "summary": f"关键词: {keyword}，命中{len(hotels)}条",
                        "items": hotels,
                    }
                )
            except Exception as e:
                errors.append(f"hotel任务失败: {str(e)}")

        if "web_search" in intents:
            try:
                search_results = web_search_service.search(query_text, max_results=5)
                tasks.append(
                    {
                        "type": "web_search",
                        "title": "网络搜索",
                        "summary": f"已返回{len(search_results)}条网络结果",
                        "items": search_results,
                    }
                )
            except Exception as e:
                errors.append(f"web_search任务失败: {str(e)}")

        if not tasks:
            return AssistantQueryResponse(
                success=False,
                message="暂未识别到可执行任务，当前支持天气查询、酒店查询、网络搜索。",
                data={
                    "query": query_text,
                    "city": city,
                    "supported_tasks": ["weather", "hotel", "web_search"],
                    "tips": [
                        "试试：帮我查下上海这周天气",
                        "试试：推荐成都经济型酒店",
                        "试试：搜索一下南京最近旅游新闻",
                    ],
                    "errors": errors,
                    "tasks": [],
                },
            )

        return AssistantQueryResponse(
            success=True,
            message="任务执行成功",
            data={
                "query": query_text,
                "city": city,
                "errors": errors,
                "tasks": tasks,
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"开放任务执行失败: {str(e)}")
