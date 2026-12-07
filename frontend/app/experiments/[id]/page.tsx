"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Status } from "@/components/Status";
import { api, formatRate } from "@/lib/api";

export default function ExperimentDetailPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const payload = await api(`/api/experiments/${params.id}`);
        if (!cancelled) setData(payload);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      }
    }
    load();
    const timer = setInterval(load, 3000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [params.id]);

  if (error) return <p className="text-fail">{error}</p>;
  if (!data) return <p className="text-mute">Loading experiment…</p>;

  const experiment = data.experiment;
  const summary = experiment.summary || {};

  return (
    <div>
      <h1 className="text-2xl font-semibold">{experiment.name}</h1>
      <div className="mt-2 flex gap-4 text-sm text-mute">
        <Status value={experiment.status} />
        <span>Dataset {experiment.dataset_version}</span>
        <span>Eval {experiment.evaluation_version}</span>
        <span>{data.agent_configuration?.model}</span>
      </div>
      {experiment.error_message && <p className="mt-3 text-fail">{experiment.error_message}</p>}
      {experiment.trace_id && (
        <p className="mt-2 text-sm">
          <Link className="text-accent" href={`/traces/${experiment.trace_id}`}>
            Inspect experiment trace
          </Link>
        </p>
      )}
      <div className="mt-5 grid grid-cols-2 gap-3 md:grid-cols-4">
        <div className="border border-line bg-panel p-3">
          <div className="text-xs text-mute">Pass rate</div>
          <div className="font-mono text-lg">{formatRate(summary.task_completion_rate)}</div>
        </div>
        <div className="border border-line bg-panel p-3">
          <div className="text-xs text-mute">Passed</div>
          <div className="font-mono text-lg">{summary.passed ?? "—"}</div>
        </div>
        <div className="border border-line bg-panel p-3">
          <div className="text-xs text-mute">Failed</div>
          <div className="font-mono text-lg">{summary.failed ?? "—"}</div>
        </div>
        <div className="border border-line bg-panel p-3">
          <div className="text-xs text-mute">Avg latency</div>
          <div className="font-mono text-lg">{summary.average_latency_ms ?? "—"}</div>
        </div>
      </div>
      {data.scenarios.length === 0 && <p className="mt-4 text-sm text-mute">No scenario results yet. Progress updates while the worker runs.</p>}
      <table className="mt-6">
        <thead>
          <tr>
            <th>Scenario</th>
            <th>Difficulty</th>
            <th>Outcome</th>
            <th>Score</th>
            <th>Failure</th>
            <th>Trace</th>
          </tr>
        </thead>
        <tbody>
          {data.scenarios.map((row: any) => (
            <tr key={row.id}>
              <td>
                <div>{row.name}</div>
                <div className="font-mono text-xs text-mute">{row.scenario_key}</div>
              </td>
              <td>{row.difficulty}</td>
              <td>
                <Status value={row.outcome || row.status} />
              </td>
              <td className="font-mono">{row.score ?? "—"}</td>
              <td>{row.failure_category || "—"}</td>
              <td>
                {row.trace_id ? (
                  <Link className="text-accent" href={`/traces/${row.trace_id}`}>
                    Inspect
                  </Link>
                ) : row.execution_id ? (
                  <Link className="text-accent" href={`/traces?execution=${row.execution_id}`}>
                    Inspect
                  </Link>
                ) : (
                  "—"
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
