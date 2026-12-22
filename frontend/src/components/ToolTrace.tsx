import { Ban, ChevronDown, CircleCheck, CircleX, LoaderCircle, Wrench } from "lucide-react";

import { shortArgs, type ToolStatus, type ToolTrace as Trace } from "../lib/chat";
import { TOOL_LABELS } from "../lib/format";

const BADGES: Record<ToolStatus, string> = {
  running: "Running",
  ok: "Allowed",
  blocked: "Blocked",
  error: "Refused",
};
const ICONS = { running: LoaderCircle, ok: CircleCheck, blocked: Ban, error: CircleX };

function Badge({ status }: { status: ToolStatus }) {
  return <span className={`badge badge-${status}`}>{BADGES[status]}</span>;
}

/**
 * "How Genie did this": every tool call this turn, its arguments, and what Twiggy's code answered.
 * Opens by itself when something was refused, so the judges can see each check.
 */
export function ToolTrace({ tools, running }: { tools: Trace[]; running: boolean }) {
  const refused = tools.some((t) => t.status === "blocked" || t.status === "error");
  const working = running && tools.some((t) => t.status === "running");
  return (
    <details className="trace" open={refused || undefined}>
      <summary>
        <Wrench size={14} aria-hidden="true" />
        <span className="trace-title">{working ? "Genie is working" : "How Genie did this"}</span>
        <span className="trace-steps">
          {tools.map((tool) => (
            <span key={tool.id} className={`step step-${tool.status}`} title={`${tool.name}: ${BADGES[tool.status]}`}>
              {tool.name}
            </span>
          ))}
        </span>
        <ChevronDown className="chev" size={16} aria-hidden="true" />
      </summary>
      <ol className="trace-timeline">
        {tools.map((tool) => {
          const Icon = ICONS[tool.status];
          return (
            <li key={tool.id} className={`tool-card tool-${tool.status}`}>
              <span className="tool-dot">
                <Icon size={14} aria-hidden="true" className={tool.status === "running" ? "spin" : ""} />
              </span>
              <div className="tool-body">
                <div className="tool-head">
                  <span className="tool-label">{TOOL_LABELS[tool.name] ?? "Tool"}</span>
                  <code className="tool-name">{tool.name}</code>
                  <Badge status={tool.status} />
                </div>
                {shortArgs(tool.args) && <code className="tool-args">{shortArgs(tool.args)}</code>}
                {tool.summary && <p className="tool-summary">{tool.summary}</p>}
              </div>
            </li>
          );
        })}
      </ol>
    </details>
  );
}
