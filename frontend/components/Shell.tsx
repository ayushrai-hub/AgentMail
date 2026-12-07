"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV = [
  ["/", "Overview"],
  ["/experiments", "Experiments"],
  ["/scenarios", "Scenario Library"],
  ["/configurations", "Agent Configurations"],
  ["/traces", "Execution Traces"],
  ["/failures", "Failure Analysis"],
  ["/benchmarks", "Benchmark Comparison"],
  ["/settings", "Settings"],
];

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return (
    <div className="min-h-screen md:grid md:grid-cols-[240px_1fr]">
      <aside className="border-b border-line bg-panel px-4 py-5 md:border-b-0 md:border-r">
        <div className="mb-6">
          <div className="text-xs uppercase tracking-[0.16em] text-mute">AgentMail</div>
          <div className="mt-1 text-lg font-semibold">Reliability Lab</div>
        </div>
        <nav className="flex flex-wrap gap-1 md:block md:space-y-1">
          {NAV.map(([href, label]) => {
            const active = pathname === href || (href !== "/" && pathname.startsWith(href));
            return (
              <Link
                key={href}
                href={href}
                className={`block rounded px-3 py-2 text-sm ${
                  active ? "bg-ink text-paper" : "text-mute hover:text-paper"
                }`}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      </aside>
      <main className="min-w-0 overflow-x-auto px-4 py-6 md:px-8">{children}</main>
    </div>
  );
}
