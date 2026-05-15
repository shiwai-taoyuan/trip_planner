"""网络搜索服务(基于 DuckDuckGo Instant Answer API)。"""

from __future__ import annotations

from typing import Any, Dict, List

import requests


class WebSearchService:
    """轻量网络搜索封装。"""

    def __init__(self):
        self.base_url = "https://api.duckduckgo.com/"
        self.timeout = 12

    def search(self, query: str, max_results: int = 5) -> List[Dict[str, Any]]:
        """执行网络搜索并返回结构化结果。"""
        if not query.strip():
            return []

        params = {
            "q": query,
            "format": "json",
            "no_html": 1,
            "skip_disambig": 1,
            "kl": "cn-zh",
        }

        try:
            response = requests.get(
                self.base_url,
                params=params,
                timeout=self.timeout,
                headers={"User-Agent": "trip-planner/1.0"},
            )
            response.raise_for_status()
            payload = response.json()
        except Exception:
            # 网络受限或第三方接口异常时降级为空结果,避免影响主流程
            return []

        results: List[Dict[str, Any]] = []

        abstract_text = payload.get("AbstractText", "")
        abstract_url = payload.get("AbstractURL", "")
        heading = payload.get("Heading", "")
        if abstract_text:
            results.append(
                {
                    "title": heading or query,
                    "snippet": abstract_text,
                    "url": abstract_url,
                    "source": "duckduckgo",
                }
            )

        for item in payload.get("RelatedTopics", []):
            if len(results) >= max_results:
                break
            if isinstance(item, dict) and item.get("Text") and item.get("FirstURL"):
                results.append(
                    {
                        "title": item.get("Text", "").split(" - ")[0],
                        "snippet": item.get("Text", ""),
                        "url": item.get("FirstURL", ""),
                        "source": "duckduckgo",
                    }
                )
                continue
            nested_topics = item.get("Topics") if isinstance(item, dict) else None
            if isinstance(nested_topics, list):
                for nested in nested_topics:
                    if len(results) >= max_results:
                        break
                    if nested.get("Text") and nested.get("FirstURL"):
                        results.append(
                            {
                                "title": nested.get("Text", "").split(" - ")[0],
                                "snippet": nested.get("Text", ""),
                                "url": nested.get("FirstURL", ""),
                                "source": "duckduckgo",
                            }
                        )

        return results[:max_results]


_web_search_service: WebSearchService | None = None


def get_web_search_service() -> WebSearchService:
    """获取网络搜索服务单例。"""
    global _web_search_service
    if _web_search_service is None:
        _web_search_service = WebSearchService()
    return _web_search_service
