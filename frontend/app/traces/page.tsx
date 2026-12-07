"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useState } from "react";
import { Status } from "@/components/Status";
import { api } from "@/lib/api";

function TracesInner() {
  const params = useSearchParams();
  const execution = params.get("execution") || "";
  const [traces, setTraces] = useState<any[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [name, setName] = useState("");
  const [experimentId, setExperimentId] = useState("");
  const [executionId, setExecutionId] = useState(execution);

  async function load(filters: { status: string; name: string; experimentId: string; executionId: string }) {
    const query = new URLSearchParams();
    if (filters.experimentId) query.set("experiment_id", filters.experimentId);
    if (filters.executionId) query.set("execution_id", filters.executionId);
    if (filters.status) query.set("status", filters.status);
    if (filters.name) query.set("name", filters.name);
    const path = query.size ? `/api/traces?${query.toString()}` : "/api/traces";
    const data = await api<{ traces: any[] }>(path);
    setTraces(data.traces);
  }

  useEffect(() => {
    setExecutionId(execution);
    load({ status, name, experimentId, executionId: execution }).catch((err) => setError(err.message));
    // Initial load and execution query param only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [execution]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await load({ status, name, experimentId, executionId });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold">Execution Traces</h1>
      <form onSubmit={onSubmit} className="mt-4 grid grid-cols-1 gap-3 border border-line bg-panel p-4 md:grid-cols-5">
        <input
          className="border border-line bg-ink px-3 py-2 text-sm"
          placeholder="Experiment ID"
          value={experimentId}
          onChange={(e) => setExperimentId(e.target.value)}
        />
        <input
          className="border border-line bg-ink px-3 py-2 text-sm"
          placeholder="Execution ID"
          value={executionId}
          onChange={(e) => setExecutionId(e.target.value)}
        />
        <select className="border border-line bg-ink px-3 py-2 text-sm" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Any status</option>
          <option value="ok">ok</option>
          <option value="error">error</option>
          <option value="running">running</option>
        </select>
        <input
          className="border border-line bg-ink px-3 py-2 text-sm"
          placeholder="Name contains"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button className="border border-line bg-ink px-3 py-2 text-sm" type="submit">
          Apply filters
        </button>
      </form>
      {error && <p className="mt-3 text-fail">{error}</p>}
      {traces === null && !error && <p className="mt-3 text-sm text-mute">Loading traces…</p>}
      {traces && traces.length === 0 && <p className="mt-3 text-sm text-mute">No traces match the current filters.</p>}
      <table className="mt-5">
        <thead>
          <tr>
            <th>Name</th>
            <th>Status</th>
            <th>Experiment</th>
            <th>Started</th>
          </tr>
        </thead>
        <tbody>
          {(traces || []).map((trace) => (
            <tr key={trace.id}>
              <td>
                <Link className="text-accent" href={`/traces/${trace.id}`}>
                  {trace.name}
                </Link>
              </td>
              <td>
                <Status value={trace.status} />
              </td>
              <td className="font-mono text-xs">{trace.experiment_id}</td>
              <td className="font-mono text-xs">{trace.started_at}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function TracesPage() {
  return (
    <Suspense fallback={<p className="text-mute">Loading traces…</p>}>
      <TracesInner />
    </Suspense>
  );
}
