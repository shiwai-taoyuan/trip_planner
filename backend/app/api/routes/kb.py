"""本地知识库管理与检索路由。"""

from typing import List

from fastapi import APIRouter
from pydantic import BaseModel, Field

from ...services.knowledge_base_service import get_knowledge_base_service

router = APIRouter(prefix="/kb", tags=["知识库"])


class KBSearchRequest(BaseModel):
    """知识库搜索请求。"""

    query: str = Field(..., description="检索查询")
    top_k: int = Field(default=6, ge=1, le=20, description="返回条数")
    city: str = Field(default="", description="城市过滤")
    scope: List[str] = Field(default=[], description="检索范围(目录名)")


@router.post("/reindex", summary="重建知识库索引")
async def reindex_kb():
    """全量重建本地知识库索引。"""
    service = get_knowledge_base_service()
    result = service.reindex()
    return {
        "success": True,
        "message": "知识库索引重建完成",
        "data": result,
    }


@router.get("/stats", summary="获取知识库状态")
async def get_kb_stats():
    """获取知识库统计信息。"""
    service = get_knowledge_base_service()
    return {
        "success": True,
        "message": "获取成功",
        "data": service.stats(),
    }


@router.post("/search", summary="搜索知识库")
async def search_kb(request: KBSearchRequest):
    """调试检索结果。"""
    service = get_knowledge_base_service()
    data = service.search(
        query=request.query,
        top_k=request.top_k,
        city=request.city or None,
        scope=request.scope,
    )
    return {
        "success": True,
        "message": "检索完成",
        "data": data,
    }

