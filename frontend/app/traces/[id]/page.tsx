"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Status } from "@/components/Status";
import { api } from "@/lib/api";

export default function TraceDetailPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api(`/api/traces/${params.id}`).then(setData).catch((err) => setError(err.message));
  }, [params.id]);

  if (error) return <p className="text-fail">{error}</p>;
  if (!data) return <p className="text-mute">Loading trace…</p>;

  return (
    <div>
      <h1 className="text-2xl font-semibold">{data.trace.name}</h1>
      <div className="mt-2 flex gap-4 text-sm text-mute">
        <Status value={data.trace.status} />
        <span className="font-mono text-xs">{data.trace.experiment_id}</span>
      </div>
      {data.trace.attributes?.error && <p className="mt-3 text-fail">{String(data.trace.attributes.error)}</p>}
      {data.evaluation && (
        <div className="mt-4 grid grid-cols-2 gap-3 text-sm">
          <div className="min-w-0 border border-line bg-panel p-3">
            <div className="text-xs uppercase tracking-wide text-mute">Expected</div>
            <pre className="mt-2 overflow-auto break-all font-mono text-xs">{JSON.stringify(data.evaluation.expected, null, 2)}</pre>
          </div>
          <div className="min-w-0 border border-line bg-panel p-3">
            <div className="text-xs uppercase tracking-wide text-mute">Actual</div>
            <pre className="mt-2 overflow-auto break-all font-mono text-xs">{JSON.stringify(data.evaluation.actual, null, 2)}</pre>
          </div>
        </div>
      )}
      <pre className="mt-4 overflow-auto border border-line bg-panel p-3 font-mono text-xs text-mute">
        {JSON.stringify(data.trace.attributes || {}, null, 2)}
      </pre>
      <h2 className="mt-6 text-sm uppercase tracking-wide text-mute">Timeline</h2>
      <table className="mt-2">
        <thead>
          <tr>
            <th>Span</th>
            <th>Kind</th>
            <th>Status</th>
            <th>Latency</th>
            <th>Error</th>
          </tr>
        </thead>
        <tbody>
          {data.spans.map((span: any) => (
            <tr key={span.id}>
              <td>{span.name}</td>
              <td className="font-mono text-xs">{span.kind}</td>
              <td>
                <Status value={span.status} />
              </td>
              <td className="font-mono text-xs">{span.latency_ms ?? "—"}</td>
              <td className="text-fail">{span.error_message || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h2 className="mt-6 text-sm uppercase tracking-wide text-mute">Tool invocations</h2>
      <div className="mt-2 space-y-3">
        {data.tool_invocations.map((item: any) => (
          <div key={item.id} className="border border-line bg-panel p-3">
            <div className="flex justify-between text-sm">
              <span className="font-mono">{item.tool_name}</span>
              <Status value={item.success ? "ok" : "error"} />
            </div>
            <pre className="mt-2 overflow-auto font-mono text-xs text-mute">
              {JSON.stringify(
                {
                  arguments: item.arguments,
                  response: item.response,
                  retry_count: item.retry_count,
                  latency_ms: item.latency_ms,
                  error: item.error_message,
                },
                null,
                2,
              )}
            </pre>
          </div>
        ))}
      </div>
      <h2 className="mt-6 text-sm uppercase tracking-wide text-mute">Evaluation assertions</h2>
      {data.evaluation && (
        <p className="mt-2 text-sm">
          {data.evaluation.explanation} Evaluation version {data.evaluation.evaluation_version}. Failure class{" "}
          {data.evaluation.failure_class || "none"}.
        </p>
      )}
      {data.judge && (
        <p className="mt-2 text-sm text-mute">
          Advisory judge {data.judge.judge_model} rubric {data.judge.rubric_version}: {data.judge.rationale}
        </p>
      )}
      <table className="mt-2">
        <thead>
          <tr>
            <th>Dimension</th>
            <th>Result</th>
            <th>Expected</th>
            <th>Actual</th>
            <th>Explanation</th>
          </tr>
        </thead>
        <tbody>
          {data.assertions.map((item: any, index: number) => (
            <tr key={index}>
              <td>{item.dimension}</td>
              <td>
                <Status value={item.passed ? "passed" : "failed"} />
              </td>
              <td className="font-mono text-xs">{JSON.stringify(item.expected)}</td>
              <td className="font-mono text-xs">{JSON.stringify(item.actual)}</td>
              <td>{item.explanation}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
