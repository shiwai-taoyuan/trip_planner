"""高德地图 MCP 客户端封装。"""

import asyncio
import atexit
import json
import threading
from concurrent.futures import TimeoutError as FutureTimeoutError
from typing import Any, Dict, Optional

from fastmcp import Client

from ..config import get_settings


class AmapMCPClient:
    """通过 stdio 方式连接 amap-mcp-server 并调用工具。"""

    def __init__(self):
        settings = get_settings()
        if not settings.amap_api_key:
            raise ValueError("高德地图API Key未配置,请在.env文件中设置AMAP_API_KEY")

        self._mcp_config: Dict[str, Any] = {
            "mcpServers": {
                "amap": {
                    "command": "uvx",
                    "args": ["amap-mcp-server"],
                    "env": {"AMAP_MAPS_API_KEY": settings.amap_api_key},
                    "transport": "stdio",
                }
            }
        }
        self._timeout = settings.llm_timeout
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="amap-mcp-event-loop",
            daemon=True,
        )
        self._thread.start()
        atexit.register(self.close)

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    async def _call_tool_async(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        client = Client(self._mcp_config, timeout=self._timeout)
        async with client:
            result = await client.call_tool(tool_name, arguments or {}, raise_on_error=True)
            if getattr(result, "data", None) is not None:
                return result.data
            if getattr(result, "structured_content", None):
                return result.structured_content
            content = getattr(result, "content", None) or []
            text_list = []
            for block in content:
                text = getattr(block, "text", None)
                if text is not None:
                    text_list.append(text)
                else:
                    text_list.append(str(block))
            return "\n".join(text_list)

    async def _list_tools_async(self) -> Any:
        client = Client(self._mcp_config, timeout=self._timeout)
        async with client:
            return await client.list_tools()

    def _run_coro_in_loop(self, coro_factory) -> Any:
        """在常驻事件循环线程中执行协程。"""
        if self._loop.is_closed():
            raise RuntimeError("AmapMCPClient事件循环已关闭")
        future = asyncio.run_coroutine_threadsafe(coro_factory(), self._loop)
        try:
            return future.result(timeout=self._timeout + 5)
        except FutureTimeoutError as exc:
            future.cancel()
            raise TimeoutError(f"MCP调用超时(>{self._timeout}s)") from exc

    @staticmethod
    def _parse_if_json_string(value: Any) -> Any:
        if not isinstance(value, str):
            return value
        text = value.strip()
        if not text:
            return text
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    def call_tool(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
        """同步调用 MCP 工具并返回尽可能结构化的数据。"""
        payload = self._run_coro_in_loop(
            lambda: self._call_tool_async(tool_name, arguments or {})
        )
        return self._parse_if_json_string(payload)

    def list_tools(self) -> list[dict[str, Any]]:
        """返回 MCP 可用工具列表(精简字段用于调试展示)。"""
        tools = self._run_coro_in_loop(self._list_tools_async)
        result: list[dict[str, Any]] = []
        for tool in tools or []:
            result.append(
                {
                    "name": getattr(tool, "name", ""),
                    "description": getattr(tool, "description", ""),
                }
            )
        return result

    def close(self) -> None:
        """关闭后台事件循环线程。"""
        if not hasattr(self, "_loop"):
            return
        if self._loop.is_closed():
            return
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=1)
        if not self._loop.is_closed():
            self._loop.close()

