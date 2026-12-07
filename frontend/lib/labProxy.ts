export function backendApiUrl(path: string[], search = ""): string {
  const api = process.env.LAB_API_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8010";
  const suffix = path.map(encodeURIComponent).join("/");
  return `${api.replace(/\/$/, "")}/api/${suffix}${search}`;
}

export function labProxyHeaders(incoming: Headers): Headers {
  const headers = new Headers();
  const contentType = incoming.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  const token = process.env.LAB_API_TOKEN || "";
  if (token) headers.set("authorization", `Bearer ${token}`);
  return headers;
}
