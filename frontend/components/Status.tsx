export function Status({ value }: { value?: string | null }) {
  const normalized = (value || "unknown").toLowerCase();
  const color =
    normalized.includes("pass") || normalized === "completed" || normalized === "ok"
      ? "text-pass"
      : normalized.includes("fail") || normalized === "error"
        ? "text-fail"
        : "text-warn";
  return <span className={`font-mono text-xs uppercase ${color}`}>{value || "—"}</span>;
}
