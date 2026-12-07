"use client";

import { useEffect, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";

export default function FailuresPage() {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api("/api/failures").then(setData).catch((err) => setError(err.message));
  }, []);

  return (
    <div>
      <h1 className="text-2xl font-semibold">Failure Analysis</h1>
      {error && <p className="mt-3 text-fail">{error}</p>}
      <div className="mt-5 h-72 border border-line bg-panel p-3">
        {data ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data.by_category || []} margin={{ top: 8, right: 12, left: 0, bottom: 24 }}>
              <XAxis dataKey="category" stroke="#8b95a5" tick={{ fontSize: 11 }} />
              <YAxis stroke="#8b95a5" allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="count" fill="#e15d4c" isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <p className="text-sm text-mute">Loading failure counts…</p>
        )}
      </div>
      {data && (data.by_category || []).length === 0 && (
        <p className="mt-4 text-sm text-mute">No failed evaluations yet.</p>
      )}
      <table className="mt-6">
        <thead>
          <tr>
            <th>Failure category</th>
            <th>Count</th>
          </tr>
        </thead>
        <tbody>
          {(data?.by_category || []).map((row: any) => (
            <tr key={row.category}>
              <td>{row.category}</td>
              <td>{row.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <table className="mt-6">
        <thead>
          <tr>
            <th>Configuration</th>
            <th>Passed</th>
            <th>Failed</th>
          </tr>
        </thead>
        <tbody>
          {(data?.by_configuration || []).map((row: any) => (
            <tr key={row.agent_configuration_id}>
              <td>
                <div>{row.name || row.agent_configuration_id}</div>
                <div className="font-mono text-xs text-mute">{row.model || row.agent_configuration_id}</div>
              </td>
              <td>{row.passed}</td>
              <td>{row.failed}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
