"""旅行规划API路由"""

import json
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, HTTPException
from ...models.schemas import (
    TripRequest,
    TripPlanResponse,
    TripPlan,
)
from ...agents.trip_planner_agent import (
    get_trip_planner_agent,
    TripPlannerTimeoutException,
)

router = APIRouter(prefix="/trip", tags=["旅行规划"])


def _save_and_print_trip_plan(trip_plan: TripPlan, city: str, is_fallback: bool) -> None:
    """将旅行计划保存为JSON并打印到控制台"""
    plan_data = trip_plan.model_dump()
    plan_json = json.dumps(plan_data, ensure_ascii=False, indent=2)

    print("\n" + "=" * 60)
    print("🧾 旅行计划内容如下:")
    print(plan_json)
    print("=" * 60 + "\n")

    backend_root = Path(__file__).resolve().parents[3]
    output_dir = backend_root / "generated-plans"
    output_dir.mkdir(parents=True, exist_ok=True)

    safe_city = city.replace(" ", "_")
    suffix = "fallback" if is_fallback else "normal"
    file_name = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{safe_city}_{suffix}.json"
    file_path = output_dir / file_name

    file_path.write_text(plan_json, encoding="utf-8")
    print(f"💾 旅行计划已保存: {file_path}")


@router.post(
    "/plan",
    response_model=TripPlanResponse,
    summary="生成旅行计划",
    description="根据用户输入的旅行需求,生成详细的旅行计划"
)
async def plan_trip(request: TripRequest):
    """
    生成旅行计划

    Args:
        request: 旅行请求参数

    Returns:
        旅行计划响应
    """
    agent = None
    try:
        print(f"\n{'='*60}")
        print(f"📥 收到旅行规划请求:")
        print(f"   城市: {request.city}")
        print(f"   日期: {request.start_date} - {request.end_date}")
        print(f"   天数: {request.travel_days}")
        print(f"{'='*60}\n")

        # 获取Agent实例
        print("🔄 获取多智能体系统实例...")
        agent = get_trip_planner_agent()

        # 生成旅行计划
        print("🚀 开始生成旅行计划...")
        trip_plan = agent.plan_trip(request)
        _save_and_print_trip_plan(trip_plan, request.city, is_fallback=False)

        print("✅ 旅行计划生成成功,准备返回响应\n")

        return TripPlanResponse(
            success=True,
            message="旅行计划生成成功",
            data=trip_plan
        )

    except TripPlannerTimeoutException as e:
        print(f"⚠️ 旅行计划生成超时，将返回兜底行程: {str(e)}")
        if agent is None:
            agent = get_trip_planner_agent()
        fallback_plan = agent.create_fallback_plan(request)
        _save_and_print_trip_plan(fallback_plan, request.city, is_fallback=True)
        return TripPlanResponse(
            success=False,
            message="旅行计划生成超时，已返回兜底行程结果",
            data=fallback_plan
        )
    except Exception as e:
        print(f"❌ 生成旅行计划失败: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"生成旅行计划失败: {str(e)}"
        )


@router.get(
    "/health",
    summary="健康检查",
    description="检查旅行规划服务是否正常"
)
async def health_check():
    """健康检查"""
    try:
        # 检查Agent是否可用
        agent = get_trip_planner_agent()
        
        return {
            "status": "healthy",
            "service": "trip-planner",
            "agent_name": agent.agent.name,
            "tools_count": len(agent.agent.list_tools()),
            "orchestrator": "langgraph",
            "graph_nodes": len(getattr(agent, "graph_nodes", []))
        }
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"服务不可用: {str(e)}"
        )

