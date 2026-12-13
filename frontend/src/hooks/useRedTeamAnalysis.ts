"use client";

import { useMutation } from "@tanstack/react-query";
import { analyze } from "@/lib/api";
import type { AnalyzeRequest, RedTeamResponse } from "@/lib/schemas";

/**
 * Runs an analysis. The response is validated inside the API client, so a
 * payload that does not match the contract arrives here as an error rather than
 * as half-rendered clinical advice.
 */
export function useRedTeamAnalysis() {
  return useMutation<RedTeamResponse, Error, AnalyzeRequest>({
    mutationKey: ["redteam", "analyze"],
    mutationFn: (payload) => analyze(payload),
  });
}
