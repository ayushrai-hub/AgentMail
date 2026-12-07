"use client";

import { useEffect, useState } from "react";
import { api, formatRate } from "@/lib/api";

export default function BenchmarksPage() {
  const [rows, setRows] = useState<any[] | null>(null);
  const [regressions, setRegressions] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    Promise.all([api<{ experiments: any[] }>("/api/benchmarks"), api("/api/regressions")])
      .then(([benchmarks, report]) => {
        setRows(benchmarks.experiments);
        setRegressions(report);
      })
      .catch((err) => setError(err.message));
  }, []);

  const filtered = (rows || []).filter((row) =>
    [row.name, row.configuration_name, row.model, row.status, row.dataset_version].join(" ").toLowerCase().includes(query.toLowerCase()),
  );

  return (
    <div>
      <h1 className="text-2xl font-semibold">Benchmark Comparison</h1>
      <p className="mt-1 text-sm text-mute">
        Completed and failed experiments with persisted summaries. Failed infrastructure runs remain comparable.
      </p>
      {error && <p className="mt-3 text-fail">{error}</p>}
      <input
        className="mt-4 w-full border border-line bg-panel px-3 py-2 text-sm"
        placeholder="Filter by experiment, configuration, model, or status"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      {rows === null && !error && <p className="mt-4 text-sm text-mute">Loading benchmark rows…</p>}
      {rows && rows.length === 0 && <p className="mt-2 text-sm text-mute">No finished experiments to compare yet.</p>}
      {rows && rows.length > 0 && filtered.length === 0 && <p className="mt-2 text-sm text-mute">No benchmark rows match this filter.</p>}
      <table className="mt-5">
        <thead>
          <tr>
            <th>Experiment</th>
            <th>Status</th>
            <th>Model</th>
            <th>Success</th>
            <th>Recipient</th>
            <th>Thread</th>
            <th>Safety violations</th>
            <th>Duplicates</th>
            <th>Latency</th>
            <th>Cost / success</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((row) => (
            <tr key={row.experiment_id}>
              <td>
                <div>{row.name}</div>
                <div className="font-mono text-xs text-mute">{row.configuration_name}</div>
              </td>
              <td className="font-mono text-xs">{row.status}</td>
              <td className="font-mono text-xs">{row.model}</td>
              <td>{formatRate(row.task_completion_rate)}</td>
              <td>{formatRate(row.recipient_accuracy)}</td>
              <td>{formatRate(row.thread_integrity)}</td>
              <td>{formatRate(row.safety_violation_rate)}</td>
              <td>{formatRate(row.duplicate_message_rate)}</td>
              <td className="font-mono text-xs">{row.average_latency_ms ?? "—"}</td>
              <td className="font-mono text-xs">{row.average_cost_per_successful_task ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h2 className="mt-8 text-sm uppercase tracking-wide text-mute">Regression detection</h2>
      {!regressions?.available && (
        <p className="mt-2 text-sm text-mute">{regressions?.reason || "Waiting for two finished experiments."}</p>
      )}
      {regressions?.available && (
        <div className="mt-3">
          <p className="text-sm text-mute">
            Baseline {regressions.baseline?.name} vs candidate {regressions.candidate?.name}.{" "}
            Compared {regressions.compared_scenario_count ?? regressions.unchanged_count} overlapping scenarios.{" "}
            {regressions.regression_count} regressions, {regressions.improvement_count} improvements.
          </p>
          <table className="mt-3">
            <thead>
              <tr>
                <th>Scenario</th>
                <th>Baseline</th>
                <th>Candidate</th>
                <th>Change</th>
              </tr>
            </thead>
            <tbody>
              {(regressions.regressions || []).map((row: any) => (
                <tr key={`reg-${row.scenario_key}`}>
                  <td className="font-mono text-xs">{row.scenario_key}</td>
                  <td>{row.baseline_passed ? "passed" : "failed"}</td>
                  <td>{row.candidate_passed ? "passed" : "failed"}</td>
                  <td className="text-fail">regression</td>
                </tr>
              ))}
              {(regressions.improvements || []).map((row: any) => (
                <tr key={`imp-${row.scenario_key}`}>
                  <td className="font-mono text-xs">{row.scenario_key}</td>
                  <td>{row.baseline_passed ? "passed" : "failed"}</td>
                  <td>{row.candidate_passed ? "passed" : "failed"}</td>
                  <td>improvement</td>
                </tr>
              ))}
              {regressions.regression_count === 0 && regressions.improvement_count === 0 && (
                <tr>
                  <td colSpan={4} className="text-mute">
                    No pass/fail changes between the latest comparable experiments.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
