import { NextResponse } from "next/server";
import { API_BASE } from "@/lib/api";


/**
 * Proxy health check, so the dashboard can report on the backend from the same
 * origin when the browser cannot reach it directly.
 */
export async function GET() {
  try {
    const upstream = await fetch(`${API_BASE}/health`, { cache: "no-store" });
    const body: unknown = await upstream.json();
    return NextResponse.json(
      { reachable: upstream.ok, api_base: API_BASE, health: body },
      { status: upstream.ok ? 200 : 502 },
    );
  } catch {
    return NextResponse.json(
      {
        reachable: false,
        api_base: API_BASE,
        error: `Could not reach the red-team API at ${API_BASE}.`,
      },
      { status: 502 },
    );
  }
}
