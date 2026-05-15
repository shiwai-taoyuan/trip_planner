import type { AssistantTask } from "../types";
import { formatTaskItem } from "../utils/formatters";

interface TaskResultProps {
  tasks: AssistantTask[];
}

function TaskResult({ tasks }: TaskResultProps) {
  if (!tasks.length) {
    return null;
  }

  return (
    <div className="task-list">
      {tasks.map((task, taskIdx) => (
        <section className="task-card" key={`${task.type}-${taskIdx}`}>
          <h3>
            {task.title} <small>{task.summary}</small>
          </h3>
          <ul>
            {task.items.map((item, itemIdx) => (
              <li key={itemIdx}>
                <p>{formatTaskItem(task, item)}</p>
                {task.type === "web_search" && item.url ? (
                  <a href={String(item.url)} target="_blank" rel="noopener noreferrer">
                    {String(item.url)}
                  </a>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

export default TaskResult;
