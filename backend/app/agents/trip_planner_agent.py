"""基于LangGraph的智能旅行规划系统"""

import json
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, TypedDict

from langgraph.graph import END, StateGraph

from ..config import get_settings
from ..models.schemas import (
    Attraction,
    DayPlan,
    Hotel,
    Location,
    Meal,
    TripPlan,
    TripRequest,
)
from ..services.amap_service import get_amap_service
from ..services.knowledge_base_service import get_knowledge_base_service
from ..services.llm_service import get_llm


class TripPlannerException(Exception):
    """旅行规划异常基类"""


class TripPlannerTimeoutException(TripPlannerException):
    """旅行规划超时异常"""


class TripPlannerState(TypedDict, total=False):
    """LangGraph状态定义"""

    request: TripRequest
    attraction_data: List[Dict[str, Any]]
    weather_data: List[Dict[str, Any]]
    hotel_data: List[Dict[str, Any]]
    rag_context: List[Dict[str, Any]]
    planner_query: str
    planner_response: str


class AgentMetadata:
    """用于健康检查的轻量元信息对象"""

    def __init__(self, name: str, tools: List[str]):
        self.name = name
        self._tools = tools

    def list_tools(self) -> List[str]:
        return self._tools


PLANNER_AGENT_PROMPT = """你是行程规划专家。你的任务是根据景点、天气和酒店信息,生成详细旅行计划。

请严格按照以下JSON格式返回旅行计划:
```json
{
  "city": "城市名称",
  "start_date": "YYYY-MM-DD",
  "end_date": "YYYY-MM-DD",
  "days": [
    {
      "date": "YYYY-MM-DD",
      "day_index": 0,
      "description": "第1天行程概述",
      "transportation": "交通方式",
      "accommodation": "住宿类型",
      "hotel": {
        "name": "酒店名称",
        "address": "酒店地址",
        "location": {"longitude": 116.397128, "latitude": 39.916527},
        "price_range": "300-500元",
        "rating": "4.5",
        "distance": "距离景点2公里",
        "type": "经济型酒店",
        "estimated_cost": 400
      },
      "attractions": [
        {
          "name": "景点名称",
          "address": "详细地址",
          "location": {"longitude": 116.397128, "latitude": 39.916527},
          "visit_duration": 120,
          "description": "景点详细描述",
          "category": "景点类别",
          "ticket_price": 60
        }
      ],
      "meals": [
        {"type": "breakfast", "name": "早餐推荐", "description": "早餐描述", "estimated_cost": 30},
        {"type": "lunch", "name": "午餐推荐", "description": "午餐描述", "estimated_cost": 50},
        {"type": "dinner", "name": "晚餐推荐", "description": "晚餐描述", "estimated_cost": 80}
      ]
    }
  ],
  "weather_info": [
    {
      "date": "YYYY-MM-DD",
      "day_weather": "晴",
      "night_weather": "多云",
      "day_temp": 25,
      "night_temp": 15,
      "wind_direction": "南风",
      "wind_power": "1-3级"
    }
  ],
  "overall_suggestions": "总体建议",
  "budget": {
    "total_attractions": 180,
    "total_hotels": 1200,
    "total_meals": 480,
    "total_transportation": 200,
    "total": 2060
  }
}
```

注意:
1. 仅返回JSON,不要输出额外解释。
2. weather_info必须覆盖每一天。
3. 温度返回纯数字。
4. 每天安排2-3个景点。
5. 每天必须有早中晚三餐。
6. 必须包含预算汇总。
"""


class MultiAgentTripPlanner:
    """基于LangGraph编排的多智能体旅行规划系统"""

    def __init__(self):
        print("🔄 开始初始化LangGraph旅行规划系统...")
        settings = get_settings()
        self.settings = settings
        self.llm = get_llm()
        self.amap_service = get_amap_service()
        self.kb_service = get_knowledge_base_service()

        self.agent = AgentMetadata(
            name="langgraph-trip-planner",
            tools=["amap-mcp-server", "openai-compatible-llm", "local-knowledge-base"],
        )
        self.graph_nodes = [
            "search_attractions",
            "query_weather",
            "search_hotels",
            "retrieve_private_knowledge",
            "generate_plan",
        ]
        self.graph = self._build_graph()
        print(f"✅ LangGraph旅行规划系统初始化成功,节点数: {len(self.graph_nodes)}")

    def _build_graph(self):
        workflow = StateGraph(TripPlannerState)
        workflow.add_node("search_attractions", self._search_attractions_node)
        workflow.add_node("query_weather", self._query_weather_node)
        workflow.add_node("search_hotels", self._search_hotels_node)
        workflow.add_node("retrieve_private_knowledge", self._retrieve_private_knowledge_node)
        workflow.add_node("generate_plan", self._generate_plan_node)

        workflow.set_entry_point("search_attractions")
        workflow.add_edge("search_attractions", "query_weather")
        workflow.add_edge("query_weather", "search_hotels")
        workflow.add_edge("search_hotels", "retrieve_private_knowledge")
        workflow.add_edge("retrieve_private_knowledge", "generate_plan")
        workflow.add_edge("generate_plan", END)
        return workflow.compile()

    def _search_attractions_node(self, state: TripPlannerState) -> TripPlannerState:
        request = state["request"]
        keywords = request.preferences[0] if request.preferences else "热门景点"
        print("📍 节点1/5: 搜索景点...")
        pois = self.amap_service.search_poi(keywords=keywords, city=request.city, citylimit=True)
        return {"attraction_data": [poi.model_dump() for poi in pois]}

    def _query_weather_node(self, state: TripPlannerState) -> TripPlannerState:
        request = state["request"]
        print("🌤️  节点2/5: 查询天气...")
        weather = self.amap_service.get_weather(city=request.city)
        return {"weather_data": [item.model_dump() for item in weather]}

    def _search_hotels_node(self, state: TripPlannerState) -> TripPlannerState:
        request = state["request"]
        print("🏨 节点3/5: 搜索酒店...")
        hotel_keywords = f"{request.accommodation} 酒店".strip()
        hotels = self.amap_service.search_poi(keywords=hotel_keywords, city=request.city, citylimit=True)
        return {"hotel_data": [hotel.model_dump() for hotel in hotels]}

    def _retrieve_private_knowledge_node(self, state: TripPlannerState) -> TripPlannerState:
        request = state["request"]
        if not request.use_private_kb:
            print("📚 节点4/5: 已关闭私域知识库检索")
            return {"rag_context": []}
        print("📚 节点4/5: 检索私域知识库...")
        try:
            rag_context = self.kb_service.search_for_trip(request=request, top_k=self.settings.kb_top_k)
            return {"rag_context": rag_context}
        except Exception as e:
            print(f"⚠️ 私域知识检索失败,将继续无RAG模式: {str(e)}")
            return {"rag_context": []}

    def _generate_plan_node(self, state: TripPlannerState) -> TripPlannerState:
        request = state["request"]
        print("📋 节点5/5: 生成行程计划...")
        planner_query = self._build_planner_query(
            request=request,
            attractions=state.get("attraction_data", []),
            weather=state.get("weather_data", []),
            hotels=state.get("hotel_data", []),
            rag_context=state.get("rag_context", []),
        )
        planner_response = self._run_planner_with_retry(planner_query)
        return {
            "planner_query": planner_query,
            "planner_response": planner_response,
        }

    def plan_trip(self, request: TripRequest) -> TripPlan:
        """使用LangGraph协作生成旅行计划"""
        try:
            print(f"\n{'='*60}")
            print("🚀 开始LangGraph协作规划旅行...")
            print(f"目的地: {request.city}")
            print(f"日期: {request.start_date} 至 {request.end_date}")
            print(f"天数: {request.travel_days}天")
            print(f"偏好: {', '.join(request.preferences) if request.preferences else '无'}")
            print(f"{'='*60}\n")

            graph_result = self.graph.invoke({"request": request})
            planner_response = graph_result.get("planner_response", "")
            if not planner_response:
                raise ValueError("LangGraph未返回有效的行程规划结果")

            trip_plan = self._parse_response(planner_response, request)
            print(f"{'='*60}")
            print("✅ 旅行计划生成完成!")
            print(f"{'='*60}\n")
            return trip_plan
        except TripPlannerTimeoutException:
            raise
        except Exception as e:
            print(f"❌ 生成旅行计划失败: {str(e)}")
            return self._create_fallback_plan(request)

    def _build_planner_query(
        self,
        request: TripRequest,
        attractions: List[Dict[str, Any]],
        weather: List[Dict[str, Any]],
        hotels: List[Dict[str, Any]],
        rag_context: List[Dict[str, Any]],
    ) -> str:
        query = f"""请根据以下信息生成{request.city}的{request.travel_days}天旅行计划:

基本信息:
- 城市: {request.city}
- 日期: {request.start_date} 至 {request.end_date}
- 天数: {request.travel_days}天
- 交通方式: {request.transportation}
- 住宿偏好: {request.accommodation}
- 偏好: {', '.join(request.preferences) if request.preferences else '无'}

景点候选(JSON):
{json.dumps(attractions[:20], ensure_ascii=False, indent=2)}

天气信息(JSON):
{json.dumps(weather[:request.travel_days], ensure_ascii=False, indent=2)}

酒店候选(JSON):
{json.dumps(hotels[:20], ensure_ascii=False, indent=2)}

私域知识片段(高优先级参考,如冲突以该部分为准):
{self.kb_service.format_for_prompt(rag_context)}

约束:
1. 每天安排2-3个景点。
2. 每天必须包含早中晚三餐。
3. 酒店从候选中优先选择。
4. 必须返回可被JSON解析的完整对象。
5. 如果候选不足,可补充合理建议,但不要伪造明显不合理坐标。
6. 当使用私域知识时,优先使用其中明确给出的规则与事实。
"""
        if request.free_text_input:
            query += f"\n额外要求: {request.free_text_input}\n"
        return query

    def _run_planner_with_retry(self, planner_query: str) -> str:
        """执行行程规划并在超时场景下重试"""
        max_attempts = max(1, self.settings.llm_max_retries + 1)
        retry_delay = max(0.0, self.settings.llm_retry_delay_seconds)
        last_error: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            try:
                return self.llm.generate(
                    user_prompt=planner_query,
                    system_prompt=PLANNER_AGENT_PROMPT,
                    temperature=0.2,
                )
            except Exception as e:
                last_error = e
                if not self._is_timeout_error(e):
                    raise
                if attempt < max_attempts:
                    print(
                        f"⚠️  行程规划第{attempt}次请求超时，"
                        f"{retry_delay:.1f}秒后进行第{attempt + 1}次重试..."
                    )
                    time.sleep(retry_delay)

        raise TripPlannerTimeoutException(
            f"LLM调用超时，已重试{max_attempts - 1}次。"
            f"请稍后重试，或增大LLM_TIMEOUT(当前: {self.settings.llm_timeout}s)。"
        ) from last_error

    def _is_timeout_error(self, err: Exception) -> bool:
        """判断是否为超时相关异常(含包装异常)"""
        cursor = err
        checked = 0
        while cursor is not None and checked < 8:
            message = str(cursor).lower()
            if (
                "timed out" in message
                or "timeout" in message
                or "readtimeout" in message
                or "apitimeouterror" in message
            ):
                return True
            cursor = getattr(cursor, "__cause__", None) or getattr(cursor, "__context__", None)
            checked += 1
        return False

    def _parse_response(self, response: str, request: TripRequest) -> TripPlan:
        """解析模型响应为TripPlan"""
        try:
            if "```json" in response:
                json_start = response.find("```json") + 7
                json_end = response.find("```", json_start)
                json_str = response[json_start:json_end].strip()
            elif "```" in response:
                json_start = response.find("```") + 3
                json_end = response.find("```", json_start)
                json_str = response[json_start:json_end].strip()
            elif "{" in response and "}" in response:
                json_start = response.find("{")
                json_end = response.rfind("}") + 1
                json_str = response[json_start:json_end]
            else:
                raise ValueError("响应中未找到JSON数据")

            data = json.loads(json_str)
            return TripPlan(**data)
        except Exception as e:
            print(f"⚠️  解析响应失败: {str(e)}")
            print("   将使用备用方案生成计划")
            return self._create_fallback_plan(request)

    def _create_fallback_plan(self, request: TripRequest) -> TripPlan:
        """创建备用计划(当Agent失败时)"""
        start_date = datetime.strptime(request.start_date, "%Y-%m-%d")
        days = []
        for i in range(request.travel_days):
            current_date = start_date + timedelta(days=i)
            day_plan = DayPlan(
                date=current_date.strftime("%Y-%m-%d"),
                day_index=i,
                description=f"第{i + 1}天行程",
                transportation=request.transportation,
                accommodation=request.accommodation,
                hotel=Hotel(
                    name=f"{request.city}推荐酒店",
                    address=f"{request.city}市中心",
                    location=Location(longitude=116.4 + i * 0.01, latitude=39.9 + i * 0.01),
                    estimated_cost=300,
                ),
                attractions=[
                    Attraction(
                        name=f"{request.city}景点{j + 1}",
                        address=f"{request.city}市",
                        location=Location(
                            longitude=116.4 + i * 0.01 + j * 0.005,
                            latitude=39.9 + i * 0.01 + j * 0.005,
                        ),
                        visit_duration=120,
                        description=f"这是{request.city}的推荐景点",
                        category="景点",
                    )
                    for j in range(2)
                ],
                meals=[
                    Meal(type="breakfast", name=f"第{i + 1}天早餐", description="当地特色早餐", estimated_cost=25),
                    Meal(type="lunch", name=f"第{i + 1}天午餐", description="午餐推荐", estimated_cost=45),
                    Meal(type="dinner", name=f"第{i + 1}天晚餐", description="晚餐推荐", estimated_cost=70),
                ],
            )
            days.append(day_plan)

        return TripPlan(
            city=request.city,
            start_date=request.start_date,
            end_date=request.end_date,
            days=days,
            weather_info=[],
            overall_suggestions=f"这是为您规划的{request.city}{request.travel_days}日游兜底行程，建议出行前再次确认天气和景区开放时间。",
        )

    def create_fallback_plan(self, request: TripRequest) -> TripPlan:
        """对外暴露的兜底计划生成方法"""
        return self._create_fallback_plan(request)


_multi_agent_planner = None


def get_trip_planner_agent() -> MultiAgentTripPlanner:
    """获取旅行规划系统实例(单例模式)"""
    global _multi_agent_planner
    if _multi_agent_planner is None:
        _multi_agent_planner = MultiAgentTripPlanner()
    return _multi_agent_planner

