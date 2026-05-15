export type TaskType = "weather" | "hotel" | "web_search" | string;

export interface AssistantTask {
  type: TaskType;
  title: string;
  summary: string;
  items: Record<string, unknown>[];
}

export interface AssistantResponseData {
  query: string;
  city: string;
  tasks: AssistantTask[];
  errors?: string[];
  supported_tasks?: string[];
  tips?: string[];
}

export interface AssistantQueryResponse {
  success: boolean;
  message: string;
  data: AssistantResponseData;
}
