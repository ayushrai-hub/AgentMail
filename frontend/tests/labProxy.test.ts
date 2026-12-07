import assert from "node:assert/strict";
import test from "node:test";
import {
  backendApiUrl,
  backendHealthUrl,
  labProxyHeaders,
  proxyHealthRequest,
  proxyLabRequest,
} from "../lib/labProxy.ts";

const ORIGINAL_ENV = {
  BACKEND_INTERNAL_URL: process.env.BACKEND_INTERNAL_URL,
  LAB_API_URL: process.env.LAB_API_URL,
  NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL,
  LAB_API_TOKEN: process.env.LAB_API_TOKEN,
  VERCEL: process.env.VERCEL,
};

function restoreEnv() {
  for (const [key, value] of Object.entries(ORIGINAL_ENV)) {
    if (value === undefined) delete process.env[key];
    else process.env[key] = value;
  }
}

function jsonResponse(body: unknown, init?: ResponseInit) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
}

test.afterEach(() => {
  restoreEnv();
});

test("builds FastAPI URLs from BACKEND_INTERNAL_URL and preserves query parameters", () => {
  process.env.BACKEND_INTERNAL_URL = "https://backend.internal.example/";
  delete process.env.LAB_API_URL;
  delete process.env.NEXT_PUBLIC_API_URL;
  assert.equal(
    backendApiUrl(["experiments"], "?status=queued&limit=10"),
    "https://backend.internal.example/api/experiments?status=queued&limit=10",
  );
  assert.equal(backendApiUrl([], ""), "https://backend.internal.example/api");
  assert.equal(backendHealthUrl(), "https://backend.internal.example/health");
});

test("local development falls back to the FastAPI origin when the binding is absent", () => {
  delete process.env.BACKEND_INTERNAL_URL;
  delete process.env.VERCEL;
  process.env.LAB_API_URL = "http://127.0.0.1:8010";
  assert.equal(backendApiUrl(["overview"]), "http://127.0.0.1:8010/api/overview");
});

test("Vercel requests require the private binding URL", () => {
  delete process.env.BACKEND_INTERNAL_URL;
  process.env.VERCEL = "1";
  assert.equal(backendApiUrl(["overview"]), null);
});

test("forwards the server lab token and never copies a browser Authorization header", () => {
  process.env.LAB_API_TOKEN = "server-lab-token";
  const headers = labProxyHeaders(new Headers({ authorization: "Bearer browser-token", accept: "application/json" }));
  assert.equal(headers.get("authorization"), "Bearer server-lab-token");
  assert.equal(headers.get("accept"), "application/json");
});

test("GET forwards query parameters and preserves status and content type", async () => {
  process.env.BACKEND_INTERNAL_URL = "https://backend.internal.example";
  process.env.LAB_API_TOKEN = "server-lab-token";
  const calls: Array<{ url: string; init?: RequestInit }> = [];
  const response = await proxyLabRequest(
    new Request("https://lab.example/api/traces?status=failed&limit=5"),
    ["traces"],
    {
      fetchImpl: async (url, init) => {
        calls.push({ url: String(url), init });
        return jsonResponse({ traces: [] }, { status: 206, headers: { "content-type": "application/json", "cache-control": "no-store" } });
      },
    },
  );
  assert.equal(calls[0]?.url, "https://backend.internal.example/api/traces?status=failed&limit=5");
  assert.equal(calls[0]?.init?.method, "GET");
  assert.equal(new Headers(calls[0]?.init?.headers).get("authorization"), "Bearer server-lab-token");
  assert.equal(response.status, 206);
  assert.equal(response.headers.get("content-type"), "application/json");
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.deepEqual(await response.json(), { traces: [] });
});

test("POST PUT PATCH and DELETE forward bodies", async () => {
  process.env.BACKEND_INTERNAL_URL = "https://backend.internal.example";
  process.env.LAB_API_TOKEN = "server-lab-token";
  for (const method of ["POST", "PUT", "PATCH", "DELETE"]) {
    const calls: Array<{ url: string; init?: RequestInit }> = [];
    const response = await proxyLabRequest(
      new Request("https://lab.example/api/settings/dry_run", {
        method,
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ value: true }),
      }),
      ["settings", "dry_run"],
      {
        fetchImpl: async (url, init) => {
          calls.push({ url: String(url), init });
          return jsonResponse({ ok: true });
        },
      },
    );
    assert.equal(calls[0]?.init?.method, method, method);
    assert.equal(await new Response(calls[0]?.init?.body as BodyInit).text(), JSON.stringify({ value: true }), method);
    assert.equal(response.status, 200, method);
  }
});

test("OPTIONS forwards the method without a body", async () => {
  process.env.BACKEND_INTERNAL_URL = "https://backend.internal.example";
  const calls: Array<{ init?: RequestInit }> = [];
  const response = await proxyLabRequest(
    new Request("https://lab.example/api/overview", { method: "OPTIONS" }),
    ["overview"],
    {
      fetchImpl: async (_url, init) => {
        calls.push({ init });
        return new Response(null, { status: 204 });
      },
    },
  );
  assert.equal(calls[0]?.init?.method, "OPTIONS");
  assert.equal(calls[0]?.init?.body, undefined);
  assert.equal(response.status, 204);
});

test("health proxy reaches FastAPI /health without attaching the lab token", async () => {
  process.env.BACKEND_INTERNAL_URL = "https://backend.internal.example";
  process.env.LAB_API_TOKEN = "server-lab-token";
  const calls: Array<{ url: string; init?: RequestInit }> = [];
  const response = await proxyHealthRequest(new Request("https://lab.example/health"), {
    fetchImpl: async (url, init) => {
      calls.push({ url: String(url), init });
      return jsonResponse({ status: "ok" });
    },
  });
  assert.equal(calls[0]?.url, "https://backend.internal.example/health");
  assert.equal(new Headers(calls[0]?.init?.headers).get("authorization"), null);
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { status: "ok" });
});

test("upstream 401 responses keep the backend status", async () => {
  process.env.BACKEND_INTERNAL_URL = "https://backend.internal.example";
  const response = await proxyLabRequest(new Request("https://lab.example/api/overview"), ["overview"], {
    fetchImpl: async () => jsonResponse({ detail: "Unauthorized" }, { status: 401 }),
  });
  assert.equal(response.status, 401);
  assert.deepEqual(await response.json(), { detail: "Unauthorized" });
});

test("timeouts and backend failures return generic errors without internal URLs or secrets", async () => {
  process.env.BACKEND_INTERNAL_URL = "https://backend.internal.example";
  process.env.LAB_API_TOKEN = "server-lab-token";
  const timedOut = await proxyLabRequest(new Request("https://lab.example/api/overview"), ["overview"], {
    timeoutMs: 5,
    fetchImpl: async (_url, init) =>
      new Promise((_, reject) => {
        init?.signal?.addEventListener("abort", () => {
          const error = new Error("aborted");
          error.name = "TimeoutError";
          reject(error);
        });
      }),
  });
  assert.equal(timedOut.status, 504);
  const timeoutBody = await timedOut.text();
  assert.equal(timeoutBody.includes("https://backend.internal.example"), false);
  assert.equal(timeoutBody.includes("server-lab-token"), false);

  const failed = await proxyLabRequest(new Request("https://lab.example/api/overview"), ["overview"], {
    fetchImpl: async () => {
      throw new Error("connect ECONNREFUSED https://backend.internal.example");
    },
  });
  assert.equal(failed.status, 502);
  const failedBody = await failed.text();
  assert.equal(failedBody.includes("https://backend.internal.example"), false);
  assert.equal(failedBody.includes("server-lab-token"), false);
});

test("rejects path traversal and drops hop-by-hop or redirect headers", async () => {
  process.env.BACKEND_INTERNAL_URL = "https://backend.internal.example";
  assert.equal(backendApiUrl(["..", "health"]), null);
  const blocked = await proxyLabRequest(new Request("https://lab.example/api/../health"), ["..", "health"]);
  assert.equal(blocked.status, 400);
  const response = await proxyLabRequest(new Request("https://lab.example/api/overview"), ["overview"], {
    fetchImpl: async () =>
      new Response("{}", {
        status: 302,
        headers: {
          "content-type": "application/json",
          location: "https://backend.internal.example/docs",
          connection: "close",
        },
      }),
  });
  assert.equal(response.status, 302);
  assert.equal(response.headers.get("location"), null);
  assert.equal(response.headers.get("connection"), null);
});
