"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { Status } from "@/components/Status";
import { api } from "@/lib/api";

type Experiment = {
  id: string;
  name: string;
  status: string;
  dataset_version: string;
  dry_run: boolean;
  created_at: string;
};

export default function ExperimentsPage() {
  const [experiments, setExperiments] = useState<Experiment[] | null>(null);
  const [configs, setConfigs] = useState<{ id: string; name: string; model: string }[]>([]);
  const [datasets, setDatasets] = useState<{ id: string; name: string; version: string }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("reliability-run");
  const [configId, setConfigId] = useState("");
  const [datasetId, setDatasetId] = useState("");
  const [dryRun, setDryRun] = useState(true);
  const [query, setQuery] = useState("");

  async function load() {
    const [exp, cfg, ds] = await Promise.all([
      api<{ experiments: Experiment[] }>("/api/experiments"),
      api<{ configurations: { id: string; name: string; model: string }[] }>("/api/agent-configurations"),
      api<{ datasets: { id: string; name: string; version: string }[] }>("/api/datasets"),
    ]);
    setExperiments(exp.experiments);
    setConfigs(cfg.configurations);
    setDatasets(ds.datasets);
    if (!configId && cfg.configurations[0]) setConfigId(cfg.configurations[0].id);
    if (!datasetId && ds.datasets[0]) setDatasetId(ds.datasets[0].id);
  }

  useEffect(() => {
    load().catch((err) => setError(err.message));
    const timer = setInterval(() => {
      load().catch((err) => setError(err.message));
    }, 3000);
    return () => clearInterval(timer);
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await api("/api/experiments", {
        method: "POST",
        body: JSON.stringify({
          name,
          agent_configuration_id: configId,
          dataset_id: datasetId,
          dry_run: dryRun,
        }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold">Experiments</h1>
      <form onSubmit={onSubmit} className="mt-5 grid grid-cols-1 gap-3 border border-line bg-panel p-4 md:grid-cols-6">
        <input className="bg-ink border border-line px-3 py-2 text-sm md:col-span-2" value={name} onChange={(e) => setName(e.target.value)} />
        <select className="bg-ink border border-line px-3 py-2 text-sm md:col-span-2" value={configId} onChange={(e) => setConfigId(e.target.value)}>
          {configs.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name} · {item.model}
            </option>
          ))}
        </select>
        <select className="bg-ink border border-line px-3 py-2 text-sm md:col-span-2" value={datasetId} onChange={(e) => setDatasetId(e.target.value)}>
          {datasets.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name} {item.version}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-sm text-mute">
          <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} />
          Dry run
        </label>
        <button className="bg-accent px-3 py-2 text-sm font-medium text-ink" type="submit">
          Create and queue
        </button>
      </form>
      {error && <p className="mt-3 text-sm text-fail">{error}</p>}
      <input
        className="mt-4 w-full border border-line bg-panel px-3 py-2 text-sm"
        placeholder="Filter by name, status, or dataset"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      {experiments === null && !error && <p className="mt-4 text-sm text-mute">Loading experiments…</p>}
      {experiments && experiments.length === 0 && <p className="mt-4 text-sm text-mute">No experiments yet. Create one to queue the worker.</p>}
      {experiments && experiments.length > 0 && experiments.filter((item) => [item.name, item.status, item.dataset_version].join(" ").toLowerCase().includes(query.toLowerCase())).length === 0 && (
        <p className="mt-4 text-sm text-mute">No experiments match this filter.</p>
      )}
      <table className="mt-6">
        <thead>
          <tr>
            <th>Name</th>
            <th>Status</th>
            <th>Dataset</th>
            <th>Mode</th>
            <th>Created</th>
          </tr>
        </thead>
        <tbody>
          {(experiments || [])
            .filter((item) => [item.name, item.status, item.dataset_version].join(" ").toLowerCase().includes(query.toLowerCase()))
            .map((item) => (
            <tr key={item.id}>
              <td>
                <Link className="text-accent" href={`/experiments/${item.id}`}>
                  {item.name}
                </Link>
              </td>
              <td>
                <Status value={item.status} />
              </td>
              <td className="font-mono text-xs">{item.dataset_version}</td>
              <td>{item.dry_run ? "dry-run" : "live"}</td>
              <td className="font-mono text-xs">{item.created_at}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
