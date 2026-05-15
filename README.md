# 智能旅行助手

一个全栈旅行规划项目：前端输入旅行需求，后端通过 LangGraph 编排、OpenAI 兼容 LLM 与高德 MCP 服务生成个性化行程。

## 功能特性

- AI 行程生成：根据城市、天数、偏好输出结构化行程
- 地图能力接入：支持 POI 搜索、天气查询、路线规划、POI 详情
- 结果可视化：前端展示每日计划与地图信息
- 自然语言开放任务：前端可直接输入自然语言执行天气查询、酒店查询、网络搜索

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

### 3. 启动 React 版开放任务助手（可选）

```bash
cd frontend-react
npm install
npm run dev
```

React 助手地址：`http://localhost:5174`

## 环境变量

至少需要配置以下变量：

- `AMAP_API_KEY`
- `LLM_API_KEY`（或 `OPENAI_API_KEY`）
- `LLM_BASE_URL`（或 `OPENAI_BASE_URL`）
- `LLM_MODEL_ID`（或 `OPENAI_MODEL`）

## 开放任务助手接口

新增接口：`POST /api/assistant/query`

请求示例：

```json
{
  "query": "帮我查下上海天气并推荐经济型酒店，再搜索最近旅游新闻",
  "city": ""
}
```

说明：

- 支持自然语言任务识别（当前支持 `weather`、`hotel`、`web_search`）
- 可自动从 query 中提取城市，未识别时默认 `北京`
- 返回结构化任务结果，方便前端直接渲染
- 项目同时提供 Vue 页面集成版与 `frontend-react` React 独立版

## 许可证

CC BY-NC-SA 4.0
