import assert from "node:assert/strict";
import test from "node:test";

const BASE = process.env.FRONTEND_URL || "http://localhost:3000";
const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8010";

async function page(path) {
  const response = await fetch(`${BASE}${path}`);
  const html = await response.text();
  return { status: response.status, html };
}

test("dashboard pages render", async () => {
  for (const [path, heading] of [
    ["/", "Overview"],
    ["/experiments", "Experiments"],
    ["/scenarios", "Scenario Library"],
    ["/configurations", "Agent Configurations"],
    ["/traces", "Execution Traces"],
    ["/failures", "Failure Analysis"],
    ["/benchmarks", "Benchmark Comparison"],
    ["/settings", "Settings"],
  ]) {
    const result = await page(path);
    assert.equal(result.status, 200, path);
    assert.match(result.html, new RegExp(heading));
  }
});

test("frontend bundle does not include backend secrets", async () => {
  const result = await page("/");
  assert.equal(result.html.includes("AGENTMAIL_API_KEY"), false);
  assert.equal(result.html.includes("OPENAI_API_KEY"), false);
  assert.equal(/am_us_[A-Za-z0-9]+/.test(result.html), false);
});

test("overview metrics come from the API", async () => {
  const response = await fetch(`${API}/api/overview`);
  assert.equal(response.status, 200);
  const data = await response.json();
  assert.equal(typeof data.total_experiments, "number");
  assert.ok("task_completion_rate" in data);
});
