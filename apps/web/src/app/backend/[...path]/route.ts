import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const INTERNAL_API = process.env.INTERNAL_API_URL || "http://127.0.0.1:8000";

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const targetUrl = new URL(`${INTERNAL_API}/${path.join("/")}`);
  targetUrl.search = request.nextUrl.search;

  const forwardHeaders = new Headers();
  for (const h of ["authorization", "content-type", "range", "accept"]) {
    const val = request.headers.get(h);
    if (val) forwardHeaders.set(h, val);
  }

  const hasBody = !["GET", "HEAD"].includes(request.method);
  const init: RequestInit & { duplex?: "half" } = {
    method: request.method,
    headers: forwardHeaders,
    redirect: "manual",
    signal: request.signal,
  };
  if (hasBody && request.body) {
    init.body = request.body;
    init.duplex = "half";
  }

  const upstream = await fetch(targetUrl, init);

  const respHeaders = new Headers();
  for (const h of [
    "content-type",
    "content-length",
    "content-range",
    "accept-ranges",
    "content-disposition",
    "cache-control",
    "connection",
  ]) {
    const val = upstream.headers.get(h);
    if (val) respHeaders.set(h, val);
  }

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: respHeaders,
  });
}

export const GET = proxy;
export const HEAD = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const OPTIONS = proxy;
