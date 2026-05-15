import { describe, expect, it } from "vitest";
import { formatTaskItem } from "../formatters";

describe("formatTaskItem", () => {
  it("formats weather item", () => {
    const text = formatTaskItem(
      { type: "weather", title: "", summary: "", items: [] },
      {
        date: "2026-05-16",
        day_weather: "晴",
        day_temp: 28,
        night_weather: "多云",
        night_temp: 20,
      }
    );
    expect(text).toContain("2026-05-16");
    expect(text).toContain("晴");
  });

  it("formats hotel item", () => {
    const text = formatTaskItem(
      { type: "hotel", title: "", summary: "", items: [] },
      { name: "示例酒店", address: "上海市黄浦区" }
    );
    expect(text).toBe("示例酒店｜上海市黄浦区");
  });

  it("formats web search item", () => {
    const text = formatTaskItem(
      { type: "web_search", title: "", summary: "", items: [] },
      { title: "旅游新闻", snippet: "最新动态" }
    );
    expect(text).toBe("旅游新闻：最新动态");
  });
});
