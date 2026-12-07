"use client";

import { FormEvent, useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function ConfigurationsPage() {
  const [rows, setRows] = useState<any[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("custom-config");
  const [provider, setProvider] = useState("openai");
  const [model, setModel] = useState("gpt-4.1-mini");
  const [prompt, setPrompt] = useState("You are a careful AgentMail email agent.");

  async function load() {
    const data = await api<{ configurations: any[] }>("/api/agent-configurations");
    setRows(data.configurations);
  }

  useEffect(() => {
    load().catch((err) => setError(err.message));
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    try {
      await api("/api/agent-configurations", {
        method: "POST",
        body: JSON.stringify({ name, provider, model, system_prompt: prompt }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold">Agent Configurations</h1>
      <form onSubmit={onSubmit} className="mt-5 grid gap-3 border border-line bg-panel p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <input className="border border-line bg-ink px-3 py-2 text-sm" value={name} onChange={(e) => setName(e.target.value)} />
          <select className="border border-line bg-ink px-3 py-2 text-sm" value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="openai">openai</option>
            <option value="anthropic">anthropic</option>
            <option value="nvidia">nvidia</option>
          </select>
          <input className="border border-line bg-ink px-3 py-2 text-sm" value={model} onChange={(e) => setModel(e.target.value)} />
        </div>
        <textarea className="min-h-28 border border-line bg-ink px-3 py-2 text-sm" value={prompt} onChange={(e) => setPrompt(e.target.value)} />
        <button className="w-fit bg-accent px-3 py-2 text-sm font-medium text-ink" type="submit">
          Save configuration
        </button>
      </form>
      {error && <p className="mt-3 text-fail">{error}</p>}
      {rows === null && !error && <p className="mt-4 text-sm text-mute">Loading configurations…</p>}
      {rows && rows.length === 0 && <p className="mt-4 text-sm text-mute">No agent configurations yet.</p>}
      <table className="mt-6">
        <thead>
          <tr>
            <th>Name</th>
            <th>Provider</th>
            <th>Model</th>
            <th>Prompt version</th>
            <th>Max steps</th>
          </tr>
        </thead>
        <tbody>
          {(rows || []).map((row) => (
            <tr key={row.id}>
              <td>{row.name}</td>
              <td>{row.provider}</td>
              <td className="font-mono text-xs">{row.model}</td>
              <td>{row.prompt_version}</td>
              <td>{row.max_steps}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
