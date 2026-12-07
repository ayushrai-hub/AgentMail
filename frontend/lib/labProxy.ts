const HOP_BY_HOP_HEADERS = new Set([
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailers",
  "transfer-encoding",
  "upgrade",
  "host",
  "content-length",
]);

const FORWARDED_RESPONSE_HEADERS = new Set([
  "content-type",
  "cache-control",
  "etag",
  "last-modified",
  "content-disposition",
  "retry-after",
  "www-authenticate",
]);

const METHODS_WITHOUT_BODY = new Set(["GET", "HEAD", "OPTIONS"]);

export const LAB_PROXY_TIMEOUT_MS = Number(process.env.LAB_PROXY_TIMEOUT_MS || 60000);

type ProxyFetch = typeof fetch;

export function backendBaseUrl(): string | null {
  const bound = (process.env.BACKEND_INTERNAL_URL || "").trim();
  if (bound) return bound.replace(/\/$/, "");
  if (process.env.VERCEL) return null;
  const local = (process.env.LAB_API_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8010").trim();
  return local.replace(/\/$/, "");
}

function safePath(path: string[]): string[] | null {
  const cleaned: string[] = [];
  for (const segment of path) {
    if (!segment || segment === "." || segment === ".." || segment.includes("/") || segment.includes("\\")) {
      return null;
    }
    cleaned.push(segment);
  }
  return cleaned;
}

export function backendApiUrl(path: string[], search = ""): string | null {
  const base = backendBaseUrl();
  const cleaned = safePath(path);
  if (!base || cleaned === null) return null;
  const suffix = cleaned.map(encodeURIComponent).join("/");
  const query = !search || search.startsWith("?") ? search : `?${search}`;
  return suffix ? `${base}/api/${suffix}${query}` : `${base}/api${query}`;
}

export function backendHealthUrl(): string | null {
  const base = backendBaseUrl();
  return base ? `${base}/health` : null;
}

export function labProxyHeaders(incoming: Headers): Headers {
  const headers = new Headers();
  const contentType = incoming.get("content-type");
  const accept = incoming.get("accept");
  if (contentType) headers.set("content-type", contentType);
  if (accept) headers.set("accept", accept);
  const token = process.env.LAB_API_TOKEN || "";
  if (token) headers.set("authorization", `Bearer ${token}`);
  return headers;
}

function publicError(status: number, detail: string): Response {
  return new Response(JSON.stringify({ detail }), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function responseHeaders(upstream: Headers): Headers {
  const headers = new Headers();
  upstream.forEach((value, key) => {
    const name = key.toLowerCase();
    if (HOP_BY_HOP_HEADERS.has(name)) return;
    if (FORWARDED_RESPONSE_HEADERS.has(name)) headers.set(name, value);
  });
  if (!headers.has("content-type")) headers.set("content-type", "application/json");
  return headers;
}

function leaksSecret(value: string): boolean {
  const token = process.env.LAB_API_TOKEN || "";
  return Boolean(token && value.includes(token));
}

async function readRequestBody(request: Request): Promise<ArrayBuffer | undefined> {
  if (METHODS_WITHOUT_BODY.has(request.method.toUpperCase())) return undefined;
  const body = await request.arrayBuffer();
  return body.byteLength ? body : undefined;
}

export async function proxyToBackend(
  request: Request,
  targetUrl: string | null,
  options?: { fetchImpl?: ProxyFetch; timeoutMs?: number; attachLabToken?: boolean },
): Promise<Response> {
  if (!targetUrl) return publicError(503, "Backend is not configured");

  const fetchImpl = options?.fetchImpl ?? fetch;
  const timeoutMs = options?.timeoutMs ?? LAB_PROXY_TIMEOUT_MS;
  const headers = options?.attachLabToken === false ? new Headers() : labProxyHeaders(request.headers);
  if (options?.attachLabToken === false) {
    const contentType = request.headers.get("content-type");
    const accept = request.headers.get("accept");
    if (contentType) headers.set("content-type", contentType);
    if (accept) headers.set("accept", accept);
  }

  try {
    const upstream = await fetchImpl(targetUrl, {
      method: request.method,
      headers,
      body: await readRequestBody(request),
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(timeoutMs),
    });
    const payload = await upstream.arrayBuffer();
    const text = new TextDecoder().decode(payload);
    if (leaksSecret(text)) return publicError(502, "Upstream response was rejected");
    const proxiedHeaders = responseHeaders(upstream.headers);
    if (upstream.status === 204 || upstream.status === 205 || upstream.status === 304) {
      return new Response(null, { status: upstream.status, headers: proxiedHeaders });
    }
    return new Response(payload, {
      status: upstream.status,
      headers: proxiedHeaders,
    });
  } catch (error) {
    const name = error instanceof Error ? error.name : "";
    if (name === "TimeoutError" || name === "AbortError") {
      return publicError(504, "Upstream request timed out");
    }
    return publicError(502, "Upstream service unavailable");
  }
}

export async function proxyLabRequest(
  request: Request,
  path: string[],
  options?: { fetchImpl?: ProxyFetch; timeoutMs?: number },
): Promise<Response> {
  if (safePath(path) === null) return publicError(400, "Invalid API path");
  const search = new URL(request.url).search;
  return proxyToBackend(request, backendApiUrl(path, search), options);
}

export async function proxyHealthRequest(
  request: Request,
  options?: { fetchImpl?: ProxyFetch; timeoutMs?: number },
): Promise<Response> {
  return proxyToBackend(request, backendHealthUrl(), { ...options, attachLabToken: false });
}
