"""后端内直接调用智能旅行助手脚本(不走HTTP)。

示例:
python backend/call_trip_planner.py \
  --city 北京 \
  --start-date 2026-05-01 \
  --end-date 2026-05-03 \
  --days 3 \
  --transportation 公共交通 \
  --accommodation 经济型酒店 \
  --preferences 历史文化,美食 \
  --free-text 希望减少排队时间 \
  --kb-scope city_guides,policies \
  --output backend/generated-plans/demo_plan.json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, timedelta
from pathlib import Path


def _bootstrap_path() -> None:
    """确保从仓库根目录执行时可导入 backend.app。"""
    repo_root = Path(__file__).resolve().parents[1]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))


def _parse_csv(raw: str) -> list[str]:
    return [item.strip() for item in (raw or "").split(",") if item.strip()]


def _default_dates() -> tuple[str, str]:
    """默认给出2天后出发的3天行程日期。"""
    start = date.today() + timedelta(days=2)
    end = start + timedelta(days=2)
    return start.isoformat(), end.isoformat()


def run() -> int:
    _bootstrap_path()
    default_start, default_end = _default_dates()

    parser = argparse.ArgumentParser(description="后端内直接调用智能旅行助手")
    parser.add_argument("--city", type=str, default="北京", help="目的地城市(默认: 北京)")
    parser.add_argument(
        "--start-date",
        type=str,
        default=default_start,
        help=f"开始日期 YYYY-MM-DD(默认: {default_start})",
    )
    parser.add_argument(
        "--end-date",
        type=str,
        default=default_end,
        help=f"结束日期 YYYY-MM-DD(默认: {default_end})",
    )
    parser.add_argument("--days", type=int, default=3, help="旅行天数(默认: 3)")
    parser.add_argument("--transportation", type=str, default="公共交通", help="交通方式")
    parser.add_argument("--accommodation", type=str, default="经济型酒店", help="住宿偏好")
    parser.add_argument("--preferences", type=str, default="历史文化,美食", help="偏好(逗号分隔)")
    parser.add_argument("--free-text", type=str, default="", help="额外要求")
    parser.add_argument(
        "--disable-private-kb",
        action="store_true",
        help="关闭私域知识库(默认开启)",
    )
    parser.add_argument("--kb-scope", type=str, default="", help="知识库范围(逗号分隔)")
    parser.add_argument(
        "--output",
        type=str,
        default="backend/generated-plans/direct_call_latest.json",
        help="输出JSON文件路径(默认自动写入 generated-plans)",
    )
    parser.add_argument("--log-level", type=str, default="INFO", help="日志级别")
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    from backend.app.agents.trip_planner_agent import get_trip_planner_agent
    from backend.app.models.schemas import TripRequest

    request = TripRequest(
        city=args.city,
        start_date=args.start_date,
        end_date=args.end_date,
        travel_days=args.days,
        transportation=args.transportation,
        accommodation=args.accommodation,
        preferences=_parse_csv(args.preferences),
        free_text_input=args.free_text,
        use_private_kb=not bool(args.disable_private_kb),
        kb_scope=_parse_csv(args.kb_scope),
    )

    logging.info("开始调用智能旅行助手: city=%s days=%s", request.city, request.travel_days)
    planner = get_trip_planner_agent()
    trip_plan = planner.plan_trip(request)
    payload = trip_plan.model_dump()

    print(json.dumps(payload, ensure_ascii=False, indent=2))

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        logging.info("已写入结果文件: %s", output_path)

    return 0


if __name__ == "__main__":
    raise SystemExit(run())
