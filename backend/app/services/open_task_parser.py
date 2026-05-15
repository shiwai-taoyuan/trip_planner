"""开放任务自然语言解析工具。"""

import re
from typing import Set

SUPPORTED_CITIES = [
    "北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "重庆", "西安", "武汉",
    "苏州", "天津", "长沙", "青岛", "厦门", "哈尔滨", "长春", "沈阳", "昆明", "贵阳",
    "福州", "济南", "郑州", "合肥", "南昌", "海口", "三亚", "乌鲁木齐", "拉萨", "呼和浩特",
    "银川", "兰州", "太原", "石家庄", "大连", "无锡", "宁波", "佛山", "东莞", "珠海",
    "南宁", "桂林", "洛阳", "开封", "丽江", "大理", "张家界", "敦煌", "香港", "澳门",
]

WEATHER_KEYWORDS = {"天气", "气温", "温度", "下雨", "晴", "阴", "多云", "预报"}
HOTEL_KEYWORDS = {"酒店", "住宿", "宾馆", "民宿", "旅馆"}
WEB_SEARCH_KEYWORDS = {"搜索", "查一下", "最新", "新闻", "官网", "百科", "是什么", "怎么", "如何"}


def detect_intents(query: str) -> Set[str]:
    """从自然语言中识别意图。"""
    intents: Set[str] = set()
    if any(keyword in query for keyword in WEATHER_KEYWORDS):
        intents.add("weather")
    if any(keyword in query for keyword in HOTEL_KEYWORDS):
        intents.add("hotel")
    if any(keyword in query for keyword in WEB_SEARCH_KEYWORDS):
        intents.add("web_search")
    return intents


def extract_city(query: str, preferred_city: str = "") -> str:
    """提取城市,优先使用调用方传入值。"""
    city = preferred_city.strip()
    if city:
        return city

    city_pattern = "|".join(SUPPORTED_CITIES)
    match = re.search(rf"({city_pattern})(市)?", query)
    if match:
        return match.group(1)
    return "北京"


def build_hotel_keyword(query: str) -> str:
    """根据语义拼接酒店检索关键词。"""
    if "经济" in query:
        return "经济型 酒店"
    if "豪华" in query or "高端" in query:
        return "豪华 酒店"
    if "民宿" in query:
        return "民宿"
    return "酒店"
