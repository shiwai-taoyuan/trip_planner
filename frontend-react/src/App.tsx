import { useMemo, useState } from "react";
import TaskResult from "./components/TaskResult";
import { runOpenTask } from "./services/api";
import type { AssistantQueryResponse } from "./types";

const SAMPLE_PROMPTS = [
  "查一下北京未来几天的天气",
  "推荐杭州舒适型酒店",
  "帮我看下深圳天气并推荐酒店",
  "搜索一下西安最近旅游新闻",
];

function App() {
  const [query, setQuery] = useState("");
  const [city, setCity] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [result, setResult] = useState<AssistantQueryResponse | null>(null);

  const disabled = useMemo(() => loading || !query.trim(), [loading, query]);

  async function handleSubmit() {
    if (!query.trim()) {
      setErrorMessage("请输入任务描述");
      return;
    }
    setErrorMessage("");
    setLoading(true);
    try {
      const payload = await runOpenTask(query.trim(), city.trim());
      setResult(payload);
      if (!payload.success) {
        setErrorMessage(payload.message);
      }
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "请求失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="page">
      <div className="container">
        <h1>开放任务助手（React 版）</h1>
        <p className="desc">支持天气查询、酒店查询、网络搜索，可组合执行。</p>

        <label>
          任务描述
          <textarea
            rows={4}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="例如：帮我查下上海天气并推荐经济型酒店，再搜索最近旅游新闻"
          />
        </label>

        <label>
          城市（可选）
          <input value={city} onChange={(e) => setCity(e.target.value)} placeholder="例如：上海" />
        </label>

        <div className="samples">
          {SAMPLE_PROMPTS.map((prompt) => (
            <button className="sample-btn" key={prompt} type="button" onClick={() => setQuery(prompt)}>
              {prompt}
            </button>
          ))}
        </div>

        <button className="primary-btn" type="button" disabled={disabled} onClick={handleSubmit}>
          {loading ? "执行中..." : "执行任务"}
        </button>

        {errorMessage ? <div className="error">{errorMessage}</div> : null}

        {result ? (
          <section className="result">
            <h2>{result.message}</h2>
            <p>城市：{result.data.city}</p>
            {result.data.errors?.length ? (
              <div className="warn">部分任务失败：{result.data.errors.join("；")}</div>
            ) : null}
            <TaskResult tasks={result.data.tasks} />
            {result.data.tips?.length ? <p className="tips">提示：{result.data.tips.join("；")}</p> : null}
          </section>
        ) : null}
      </div>
    </main>
  );
}

export default App;
