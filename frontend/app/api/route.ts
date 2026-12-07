import { NextRequest } from "next/server";
import { proxyLabRequest } from "@/lib/labProxy";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

async function proxy(request: NextRequest): Promise<Response> {
  return proxyLabRequest(request, []);
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const OPTIONS = proxy;
