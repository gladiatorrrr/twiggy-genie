import { shortArgs, type ToolStatus, type ToolTrace as Trace } from "../lib/chat";
import { TOOL_LABELS } from "../lib/format";

const BADGES: Record<ToolStatus, string> = {
  running: "Running",
  ok: "Allowed",
  blocked: "Blocked",
  error: "Refused",
};

function Badge({ status }: { status: ToolStatus }) {
  return <span className={`badge badge-${status}`}>{BADGES[status]}</span>;
}

/** What Genie did this turn, one card per tool call. Opens by itself when something was refused. */
export function ToolTrace({ tools, running }: { tools: Trace[]; running: boolean }) {
  const refused = tools.some((t) => t.status === "blocked" || t.status === "error");
  return (
    <details className="trace" open={refused || undefined}>
      <summary>
        <span className="trace-title">
          {running && tools.some((t) => t.status === "running") ? "Genie is working" : "What Genie did"}
        </span>
        <span className="trace-steps">
          {tools.map((tool) => (
            <span key={tool.id} className={`step step-${tool.status}`} title={`${tool.name}: ${BADGES[tool.status]}`}>
              {tool.name}
            </span>
          ))}
        </span>
      </summary>
      <ol className="trace-cards">
        {tools.map((tool) => (
          <li key={tool.id} className={`tool-card tool-${tool.status}`}>
            <div className="tool-head">
              <span className="tool-label">{TOOL_LABELS[tool.name] ?? "Tool"}</span>
              <code className="tool-name">{tool.name}</code>
              <Badge status={tool.status} />
            </div>
            {shortArgs(tool.args) && <code className="tool-args">{shortArgs(tool.args)}</code>}
            {tool.summary && <p className="tool-summary">{tool.summary}</p>}
          </li>
        ))}
      </ol>
    </details>
  );
}
