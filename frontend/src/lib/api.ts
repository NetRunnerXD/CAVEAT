/**
 * Typed fetch client. Every response goes through its Zod schema, and an error
 * is normalised into one message the banner can show.
 */
import {
  AnalyzeRequest,
  HealthResponseSchema,
  HerbCatalogSchema,
  RedTeamResponseSchema,
  RegimenCatalogResponseSchema,
} from "@/lib/schemas";
import type { z } from "zod";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<S extends z.ZodType>(
  path: string,
  schema: S,
  init?: RequestInit,
): Promise<z.infer<S>> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError(
      `Could not reach the red-team API at ${API_BASE}. Start the backend with ` +
        `uvicorn app.main:app --port 8000.`,
    );
  }

  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
      else if (body.detail) detail = JSON.stringify(body.detail);
    } catch {
      // keep the status line
    }
    throw new ApiError(detail, response.status);
  }

  const parsed = schema.safeParse(await response.json());
  if (!parsed.success) {
    throw new ApiError(
      `The API returned a payload this dashboard will not render: ` +
        parsed.error.issues
          .slice(0, 3)
          .map((issue) => `${issue.path.join(".") || "(root)"} ${issue.message}`)
          .join("; "),
    );
  }
  return parsed.data;
}

export function analyze(payload: AnalyzeRequest) {
  return request("/api/v1/redteam/analyze", RedTeamResponseSchema, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function searchHerbs(q: string) {
  return request(
    `/api/v1/catalog/herbs?q=${encodeURIComponent(q)}&limit=25`,
    HerbCatalogSchema,
  );
}

export function fetchRegimens(condition?: string) {
  const suffix = condition ? `?condition=${encodeURIComponent(condition)}` : "";
  return request(`/api/v1/catalog/regimens${suffix}`, RegimenCatalogResponseSchema);
}

export function fetchHealth() {
  return request("/health", HealthResponseSchema);
}
