"use client";

import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";

export default function ScenariosPage() {
  const [scenarios, setScenarios] = useState<any[] | null>(null);
  const [datasets, setDatasets] = useState<any[]>([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  async function load() {
    const [scenarioData, datasetData] = await Promise.all([
      api<{ scenarios: any[] }>("/api/scenarios"),
      api<{ datasets: any[] }>("/api/datasets"),
    ]);
    setScenarios(scenarioData.scenarios);
    setDatasets(datasetData.datasets);
  }

  useEffect(() => {
    load().catch((err) => setError(err.message));
  }, []);

  const filtered = useMemo(() => {
    const q = query.toLowerCase();
    return (scenarios || []).filter((item) =>
      [item.scenario_key, item.name, item.category, item.difficulty].join(" ").toLowerCase().includes(q),
    );
  }, [scenarios, query]);

  async function exportDataset() {
    setError(null);
    try {
      const payload = await api<any>("/api/datasets/export");
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${payload.name}-v${payload.version}.json`;
      link.click();
      URL.revokeObjectURL(url);
      setStatus(`Exported ${payload.scenario_count} scenarios from version ${payload.version}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function importDataset(file: File) {
    setError(null);
    setStatus(null);
    try {
      const payload = JSON.parse(await file.text());
      const result = await api<any>("/api/datasets/import", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setStatus(
        result.imported
          ? `Imported ${result.scenario_count} scenarios as ${result.name} ${result.version}.`
          : result.reason,
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  const latest = datasets[0];

  return (
    <div>
      <h1 className="text-2xl font-semibold">Scenario Library</h1>
      {latest && (
        <p className="mt-2 text-sm text-mute">
          Dataset {latest.name} {latest.version} · {latest.scenario_count} scenarios · checksum {latest.checksum}
        </p>
      )}
      <div className="mt-4 flex flex-wrap gap-3">
        <button className="border border-line bg-panel px-3 py-2 text-sm" type="button" onClick={exportDataset}>
          Export dataset
        </button>
        <label className="border border-line bg-panel px-3 py-2 text-sm">
          Import dataset
          <input
            className="ml-2 text-xs"
            type="file"
            accept="application/json"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) importDataset(file);
            }}
          />
        </label>
      </div>
      <input
        className="mt-4 w-full border border-line bg-panel px-3 py-2 text-sm"
        placeholder="Filter by id, name, category, difficulty"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      {error && <p className="mt-3 text-fail">{error}</p>}
      {status && <p className="mt-3 text-sm text-mute">{status}</p>}
      {scenarios === null && !error && <p className="mt-3 text-sm text-mute">Loading persisted scenarios…</p>}
      {scenarios && scenarios.length === 0 && <p className="mt-3 text-sm text-mute">No persisted scenarios in the current dataset.</p>}
      {scenarios && scenarios.length > 0 && filtered.length === 0 && <p className="mt-3 text-sm text-mute">No scenarios match this filter.</p>}
      <table className="mt-4">
        <thead>
          <tr>
            <th>ID</th>
            <th>Name</th>
            <th>Category</th>
            <th>Difficulty</th>
            <th>Expected outcome</th>
            <th>Failure category</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((item) => (
            <tr key={item.id}>
              <td className="font-mono text-xs">{item.scenario_key}</td>
              <td>
                <div>{item.name}</div>
                <div className="text-xs text-mute">{item.description}</div>
              </td>
              <td>{item.category}</td>
              <td>{item.difficulty}</td>
              <td className="font-mono text-xs">{item.definition?.expected_final_outcome?.action}</td>
              <td>{item.failure_category}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
