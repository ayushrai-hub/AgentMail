"use client";

import { useEffect, useState } from "react";
import { api, formatNumber, formatRate } from "@/lib/api";

type Overview = {
  total_experiments: number;
  total_scenarios_executed: number;
  successful_tasks: number;
  failed_tasks: number;
  task_completion_rate: number | null;
  tool_call_success_rate: number | null;
  safety_violation_rate: number | null;
  duplicate_message_rate: number | null;
  average_execution_latency_ms: number | null;
  average_cost_per_successful_task: number | null;
};

const CARDS: [keyof Overview, string, "rate" | "number" | "ms" | "cost"][] = [
  ["total_experiments", "Total experiments", "number"],
  ["total_scenarios_executed", "Scenarios executed", "number"],
  ["successful_tasks", "Successful tasks", "number"],
  ["failed_tasks", "Failed tasks", "number"],
  ["task_completion_rate", "Task completion rate", "rate"],
  ["tool_call_success_rate", "Tool-call success rate", "rate"],
  ["safety_violation_rate", "Safety violation rate", "rate"],
  ["duplicate_message_rate", "Duplicate message rate", "rate"],
  ["average_execution_latency_ms", "Average execution latency", "ms"],
  ["average_cost_per_successful_task", "Cost per successful task", "cost"],
];

export default function OverviewPage() {
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Overview>("/api/overview").then(setData).catch((err) => setError(err.message));
  }, []);

  return (
    <div>
      <h1 className="text-2xl font-semibold">Overview</h1>
      <p className="mt-1 text-sm text-mute">
        Metrics are computed from persisted experiment, execution, and evaluation records.
      </p>
      {error && <p className="mt-4 text-fail">{error}</p>}
      <div className="mt-6 grid grid-cols-2 gap-3 xl:grid-cols-5">
        {CARDS.map(([key, label, kind]) => {
          const raw = data?.[key];
          let value = "—";
          if (kind === "rate") value = formatRate(raw as number | null);
          else if (kind === "ms") value = raw == null ? "—" : `${formatNumber(raw as number, 0)} ms`;
          else if (kind === "cost") value = raw == null ? "—" : `$${formatNumber(raw as number, 4)}`;
          else value = raw == null ? "—" : String(raw);
          return (
            <div key={key} className="border border-line bg-panel px-4 py-3">
              <div className="text-xs uppercase tracking-wide text-mute">{label}</div>
              <div className="mt-2 font-mono text-xl">{data ? value : "…"}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
