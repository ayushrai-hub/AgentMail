import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const BASE = process.env.FRONTEND_URL || "http://localhost:3000";
const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8010";
const LAB_TOKEN = process.env.LAB_API_TOKEN || "";

function apiHeaders() {
  return LAB_TOKEN ? { Authorization: `Bearer ${LAB_TOKEN}` } : {};
}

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
  assert.equal(result.html.includes("NVIDIA_API_KEY"), false);
  assert.equal(/am_us_[A-Za-z0-9]+/.test(result.html), false);
  assert.equal(/nvapi-[A-Za-z0-9_\-]+/.test(result.html), false);
});

test("overview metrics come from the API", async () => {
  const response = await fetch(`${API}/api/overview`, { headers: apiHeaders() });
  assert.equal(response.status, 200);
  const data = await response.json();
  assert.equal(typeof data.total_experiments, "number");
  assert.ok("task_completion_rate" in data);
});

test("browser API client never reads a public lab token", () => {
  const source = readFileSync(new URL("../lib/api.ts", import.meta.url), "utf8");
  assert.equal(source.includes("NEXT_PUBLIC_LAB_API_TOKEN"), false);
  assert.equal(source.includes("Authorization"), false);
  assert.equal(source.includes("NEXT_PUBLIC_API_URL"), false);
  assert.equal(source.includes("localhost:8010"), false);
  assert.equal(source.includes("127.0.0.1"), false);
  assert.match(source, /fetch\(path/);
});

test("dashboard proxy loads overview without a browser lab token", async () => {
  const response = await fetch(`${BASE}/api/overview`);
  assert.equal(response.status, 200);
  const data = await response.json();
  assert.equal(typeof data.total_experiments, "number");
});

test("public health is served by the frontend proxy", async () => {
  const response = await fetch(`${BASE}/health`);
  assert.equal(response.status, 200);
  const data = await response.json();
  assert.equal(typeof data, "object");
});

test("docs and OpenAPI stay off the public frontend", async () => {
  for (const path of ["/docs", "/openapi.json", "/redoc"]) {
    const response = await fetch(`${BASE}${path}`);
    assert.notEqual(response.status, 200, path);
    const text = await response.text();
    assert.equal(text.includes("swagger"), false, path);
  }
});

test("dashboard HTML does not include the lab token", async () => {
  const result = await page("/");
  assert.equal(result.html.includes("NEXT_PUBLIC_LAB_API_TOKEN"), false);
  if (LAB_TOKEN) {
    assert.equal(result.html.includes(LAB_TOKEN), false);
  }
});
