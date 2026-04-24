"""高德地图服务封装(MCP调用层)。"""

import json
import re
from typing import List, Dict, Any, Optional

from ..config import get_settings
from ..models.schemas import Location, POIInfo, WeatherInfo
from .amap_mcp_client import AmapMCPClient


class AmapService:
    """高德地图服务封装类"""

    def __init__(self):
        settings = get_settings()
        if not settings.amap_api_key:
            raise ValueError("高德地图API Key未配置,请在.env文件中设置AMAP_API_KEY")
        self.mcp = AmapMCPClient()

    @staticmethod
    def _parse_location(location_str: str) -> Optional[Location]:
        """将'经度,纬度'字符串解析为Location"""
        if not location_str or "," not in location_str:
            return None
        lng, lat = location_str.split(",", 1)
        try:
            return Location(longitude=float(lng), latitude=float(lat))
        except ValueError:
            return None

    @staticmethod
    def _to_int(value: Any) -> int:
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return 0

    def _extract_json_payload(self, payload: Any) -> Any:
        """将MCP返回值尽量转换为dict/list。"""
        if isinstance(payload, (dict, list)):
            return payload
        if not isinstance(payload, str):
            return payload

        text = payload.strip()
        if not text:
            return {}

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{[\s\S]*\}|\[[\s\S]*\]", text)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    return {"raw": text}
            return {"raw": text}

    @staticmethod
    def _unwrap_data(payload: Any) -> Any:
        """兼容不同包装层级的数据结构。"""
        if isinstance(payload, dict):
            if "data" in payload:
                return payload["data"]
            if "result" in payload:
                return payload["result"]
        return payload

    @staticmethod
    def _pick_list(payload: Any, keys: List[str]) -> List[Dict[str, Any]]:
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        if isinstance(payload, dict):
            for key in keys:
                value = payload.get(key)
                if isinstance(value, list):
                    return [item for item in value if isinstance(item, dict)]
        return []

    def _mcp_call(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        payload = self.mcp.call_tool(tool_name, arguments)
        payload = self._extract_json_payload(payload)
        return self._unwrap_data(payload)

    def list_tools(self) -> List[Dict[str, Any]]:
        """获取MCP工具清单。"""
        return self.mcp.list_tools()

    def search_poi(self, keywords: str, city: str, citylimit: bool = True) -> List[POIInfo]:
        """搜索POI"""
        try:
            data = self._mcp_call(
                "maps_text_search",
                {
                    "keywords": keywords,
                    "city": city,
                    "citylimit": str(citylimit).lower(),
                },
            )
            pois = self._pick_list(data, ["pois", "results", "items"])
            results: List[POIInfo] = []
            for poi in pois:
                location = self._parse_location(poi.get("location", ""))
                if not location:
                    continue
                results.append(
                    POIInfo(
                        id=str(poi.get("id", "")),
                        name=str(poi.get("name", "")),
                        type=str(poi.get("type", "")),
                        address=str(poi.get("address", "")),
                        location=location,
                        tel=poi.get("tel"),
                    )
                )
            return results
        except Exception as e:
            print(f"❌ POI搜索失败: {str(e)}")
            return []

    def get_weather(self, city: str) -> List[WeatherInfo]:
        """查询天气预报"""
        try:
            data = self._mcp_call("maps_weather", {"city": city})
            if not isinstance(data, dict):
                return []
            forecasts = data.get("forecasts", [])
            if not forecasts:
                return []
            casts = forecasts[0].get("casts", [])
            weather_list: List[WeatherInfo] = []
            for item in casts:
                weather_list.append(
                    WeatherInfo(
                        date=str(item.get("date", "")),
                        day_weather=str(item.get("dayweather", "")),
                        night_weather=str(item.get("nightweather", "")),
                        day_temp=self._to_int(item.get("daytemp")),
                        night_temp=self._to_int(item.get("nighttemp")),
                        wind_direction=str(item.get("daywind", "")),
                        wind_power=str(item.get("daypower", "")),
                    )
                )
            return weather_list
        except Exception as e:
            print(f"❌ 天气查询失败: {str(e)}")
            return []

    def geocode(self, address: str, city: Optional[str] = None) -> Optional[Location]:
        """地理编码(地址转坐标)"""
        try:
            params: Dict[str, Any] = {"address": address}
            if city:
                params["city"] = city
            data = self._mcp_call("maps_geo", params)
            if not isinstance(data, dict):
                return None
            geocodes = data.get("geocodes", [])
            if not geocodes:
                return None
            return self._parse_location(geocodes[0].get("location", ""))
        except Exception as e:
            print(f"❌ 地理编码失败: {str(e)}")
            return None

    def _build_route_payload(self, data: Dict[str, Any], route_type: str) -> Dict[str, Any]:
        if not isinstance(data, dict):
            return {}
        route = data.get("route", {})
        if route_type == "transit":
            transits = route.get("transits", [])
            if not transits:
                return {}
            best = transits[0]
            return {
                "distance": float(best.get("distance", 0)),
                "duration": int(float(best.get("duration", 0))),
                "route_type": route_type,
                "description": f"公共交通方案,总时长约{best.get('duration', 0)}秒",
            }

        paths = route.get("paths", [])
        if not paths:
            return {}
        best = paths[0]
        return {
            "distance": float(best.get("distance", 0)),
            "duration": int(float(best.get("duration", 0))),
            "route_type": route_type,
            "description": f"{route_type}路线,总时长约{best.get('duration', 0)}秒",
        }

    def plan_route(
        self,
        origin_address: str,
        destination_address: str,
        origin_city: Optional[str] = None,
        destination_city: Optional[str] = None,
        route_type: str = "walking",
    ) -> Dict[str, Any]:
        """规划路线"""
        try:
            if route_type == "driving":
                data = self._mcp_call(
                    "maps_direction_driving_by_address",
                    {
                        "origin_address": origin_address,
                        "destination_address": destination_address,
                        "origin_city": origin_city or "",
                        "destination_city": destination_city or "",
                    },
                )
            elif route_type == "transit":
                data = self._mcp_call(
                    "maps_direction_transit_integrated_by_address",
                    {
                        "origin_address": origin_address,
                        "destination_address": destination_address,
                        "city": origin_city or "",
                        "cityd": destination_city or origin_city or "",
                    },
                )
            else:
                data = self._mcp_call(
                    "maps_direction_walking_by_address",
                    {
                        "origin_address": origin_address,
                        "destination_address": destination_address,
                        "origin_city": origin_city or "",
                        "destination_city": destination_city or "",
                    },
                )
                route_type = "walking"

            return self._build_route_payload(data, route_type)
        except Exception as e:
            print(f"❌ 路线规划失败: {str(e)}")
            return {}

    def get_poi_detail(self, poi_id: str) -> Dict[str, Any]:
        """获取POI详情"""
        try:
            data = self._mcp_call(
                "maps_search_detail",
                {
                    "id": poi_id,
                },
            )
            if not isinstance(data, dict):
                return {"raw": data}
            pois = data.get("pois", [])
            return pois[0] if pois else {}
        except Exception as e:
            print(f"❌ 获取POI详情失败: {str(e)}")
            return {}


# 创建全局服务实例
_amap_service = None


def get_amap_service() -> AmapService:
    """获取高德地图服务实例(单例模式)"""
    global _amap_service
    
    if _amap_service is None:
        _amap_service = AmapService()
    
    return _amap_service

