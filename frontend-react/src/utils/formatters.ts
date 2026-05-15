import type { AssistantTask } from "../types";

export function formatTaskItem(task: AssistantTask, item: Record<string, unknown>): string {
  if (task.type === "weather") {
    return `${item.date ?? ""}：${item.day_weather ?? ""} ${item.day_temp ?? ""}°C / ${item.night_weather ?? ""} ${item.night_temp ?? ""}°C`;
  }
  if (task.type === "hotel") {
    return `${item.name ?? "未知酒店"}｜${item.address ?? "地址未知"}`;
  }
  if (task.type === "web_search") {
    return `${item.title ?? "无标题"}：${item.snippet ?? "无摘要"}`;
  }
  return JSON.stringify(item);
}
