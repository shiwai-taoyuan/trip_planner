"""FastAPI主应用"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from ..config import get_settings, validate_config, print_config
from ..services.knowledge_base_service import get_knowledge_base_service
from .routes import kb, trip, poi, map as map_routes, assistant

# 获取配置
settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)

# 创建FastAPI应用
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="基于LangGraph与OpenAI兼容LLM的智能旅行规划助手API",
    docs_url="/docs",
    redoc_url="/redoc"
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_cors_origins_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(trip.router, prefix="/api")
app.include_router(poi.router, prefix="/api")
app.include_router(map_routes.router, prefix="/api")
app.include_router(kb.router, prefix="/api")
app.include_router(assistant.router, prefix="/api")


@app.on_event("startup")
async def startup_event():
    """应用启动事件"""
    print("\n" + "="*60)
    print(f"🚀 {settings.app_name} v{settings.app_version}")
    print("="*60)
    
    # 打印配置信息
    print_config()
    
    # 验证配置
    try:
        validate_config()
        print("\n✅ 配置验证通过")
    except ValueError as e:
        print(f"\n❌ 配置验证失败:\n{e}")
        print("\n请检查.env文件并确保所有必要的配置项都已设置")
        raise

    if settings.kb_enabled and settings.kb_reindex_on_startup:
        print("\n📚 启动阶段: 开始构建本地知识库索引...")
        try:
            kb_service = get_knowledge_base_service()
            reindex_result = kb_service.reindex()
            print(
                "✅ 本地知识库索引构建完成: "
                f"chunk_count={reindex_result.get('chunk_count', 0)}, "
                f"vector_enabled={reindex_result.get('vector_enabled', False)}"
            )
        except Exception as e:
            print(f"❌ 本地知识库索引构建失败: {e}")
            raise
    elif settings.kb_enabled:
        print("\nℹ️  本地知识库已启用,但已关闭启动时自动重建(kb_reindex_on_startup=false)")
    else:
        print("\nℹ️  本地知识库已禁用(kb_enabled=false)")
    
    print("\n" + "="*60)
    print("📚 API文档: http://localhost:8000/docs")
    print("📖 ReDoc文档: http://localhost:8000/redoc")
    print("="*60 + "\n")


@app.on_event("shutdown")
async def shutdown_event():
    """应用关闭事件"""
    print("\n" + "="*60)
    print("👋 应用正在关闭...")
    print("="*60 + "\n")


@app.get("/")
async def root():
    """根路径"""
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "status": "running",
        "docs": "/docs",
        "redoc": "/redoc"
    }


@app.get("/health")
async def health():
    """健康检查"""
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.api.main:app",
        host=settings.host,
        port=settings.port,
        reload=True
    )

