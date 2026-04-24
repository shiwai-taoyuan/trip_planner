# 智能旅行助手

一个全栈旅行规划项目：前端输入旅行需求，后端通过 LangGraph 编排、OpenAI 兼容 LLM 与高德 MCP 服务生成个性化行程。

## 功能特性

- AI 行程生成：根据城市、天数、偏好输出结构化行程
- 地图能力接入：支持 POI 搜索、天气查询、路线规划、POI 详情
- 结果可视化：前端展示每日计划与地图信息

## 技术栈

- 后端：FastAPI、LangGraph、FastMCP、httpx
- 前端：Vue 3、TypeScript、Vite、Ant Design Vue
- 地图：高德地图 MCP（`amap-mcp-server`）

## 项目结构

```text
trip-planner/
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   ├── api/
│   │   ├── models/
│   │   └── services/
│   └── requirements.txt
├── frontend/
│   ├── src/
│   └── package.json
└── README.md
```

## 快速开始

### 1. 启动后端

```bash
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.api.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. 启动前端

```bash
cd frontend
npm install
npm run dev
```

前端默认地址：`http://localhost:5173`  
后端接口文档：`http://localhost:8000/docs`

## 环境变量

至少需要配置以下变量：

- `AMAP_API_KEY`
- `LLM_API_KEY`（或 `OPENAI_API_KEY`）
- `LLM_BASE_URL`（或 `OPENAI_BASE_URL`）
- `LLM_MODEL_ID`（或 `OPENAI_MODEL`）

## 许可证

CC BY-NC-SA 4.0
