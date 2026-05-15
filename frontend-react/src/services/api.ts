import type { AssistantQueryResponse } from "../types";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export async function runOpenTask(query: string, city = ""): Promise<AssistantQueryResponse> {
  const response = await fetch(`${API_BASE}/api/assistant/query`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ query, city }),
  });

  const payload = (await response.json()) as AssistantQueryResponse | { detail?: string };
  if (!response.ok) {
    const detail = typeof payload === "object" && payload && "detail" in payload ? payload.detail : "";
    throw new Error(detail || "开放任务执行失败");
  }

  return payload as AssistantQueryResponse;
}
