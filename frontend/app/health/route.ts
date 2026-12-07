import { NextRequest } from "next/server";
import { proxyHealthRequest } from "@/lib/labProxy";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

async function proxy(request: NextRequest): Promise<Response> {
  return proxyHealthRequest(request);
}

export const GET = proxy;
export const OPTIONS = proxy;
