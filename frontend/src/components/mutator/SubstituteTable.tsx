"use client";

import { ArrowRight, PackageX } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { RedTeamResponse, ShortageSubstitute } from "@/lib/schemas";

/**
 * Ranked alternatives, lowest survival penalty first, with a penalty bar so the
 * ranking is readable at a glance.
 */
export function SubstituteTable({
  result,
  onRetest,
  isRunning,
}: {
  result: RedTeamResponse;
  onRetest: (substitute: ShortageSubstitute) => void;
  isRunning: boolean;
}) {
  const substitutes = result.shortage_substitutes;
  const stockouts = result.request_echo.stockout_drugs;

  if (stockouts.length === 0) {
    return (
      <p className="rounded-md border border-slate-200 bg-white p-6 text-sm text-slate-500">
        No stockout was flagged, so the mutator had nothing to work around.
      </p>
    );
  }

  const maxPenalty = Math.max(0.0001, ...substitutes.map((s) => s.penalty_score));

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2">
        <PackageX className="h-4 w-4 text-rose-700" />
        <span className="text-sm text-rose-900">
          Out of stock:{" "}
          <span className="font-medium capitalize">{stockouts.join(", ")}</span>
        </span>
        <ArrowRight className="h-4 w-4 text-rose-400" />
        <span className="text-sm capitalize text-rose-900">
          blocks{" "}
          {result.proposed_regimen_name ?? result.request_echo.proposed_regimen_id}
        </span>
      </div>

      {substitutes.length === 0 ? (
        <p className="rounded-md border border-slate-200 bg-white p-6 text-sm text-slate-500">
          No alternative in the catalogue clears the stockout for this condition and
          treatment line.
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-left">
                <th className="px-3 py-2 font-medium text-slate-600">Regimen</th>
                <th className="px-3 py-2 font-medium text-slate-600">Agents</th>
                <th className="px-3 py-2 font-medium text-slate-600">
                  Evidence studies
                </th>
                <th className="px-3 py-2 font-medium text-slate-600">Penalty score</th>
                <th className="px-3 py-2 font-medium text-slate-600" />
              </tr>
            </thead>
            <tbody>
              {substitutes.map((sub, index) => (
                <tr
                  key={sub.regimen_id}
                  className="border-b border-slate-100 align-top last:border-0"
                >
                  <td className="px-3 py-3">
                    <p className="font-medium text-slate-900">{sub.regimen_name}</p>
                    <p className="text-xs text-slate-500">
                      {sub.treatment_line} · {sub.intent}
                      {index === 0 && " · lowest penalty"}
                    </p>
                  </td>
                  <td className="px-3 py-3 capitalize text-slate-700">
                    {sub.drugs.join(", ")}
                  </td>
                  <td className="px-3 py-3">
                    <p className="tabular-nums text-slate-900">
                      {sub.evidence_studies}
                    </p>
                    {sub.evidence_studies_provenance.includes("SYNTHETIC") && (
                      <Badge variant="fixture" className="mt-1">
                        fixture count
                      </Badge>
                    )}
                  </td>
                  <td className="px-3 py-3">
                    <p className="tabular-nums font-medium text-slate-900">
                      {sub.penalty_score.toFixed(3)}
                    </p>
                    <div className="mt-1 h-1.5 w-24 overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-slate-700"
                        style={{
                          width: `${Math.max(3, (sub.penalty_score / maxPenalty) * 100)}%`,
                        }}
                      />
                    </div>
                    <p className="mt-1 text-[10px] leading-tight text-slate-400">
                      intent {sub.penalty_breakdown.intent_gap.toFixed(2)} · evidence{" "}
                      {sub.penalty_breakdown.evidence_gap.toFixed(2)} · toxicity{" "}
                      {sub.penalty_breakdown.toxicity_delta.toFixed(2)}
                    </p>
                  </td>
                  <td className="px-3 py-3">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={isRunning}
                      onClick={() => onRetest(sub)}
                    >
                      Re-test substitute
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <p className="text-xs text-slate-500">
        Penalty is {substitutes[0]?.penalty_breakdown.formula ?? "the specification's weighted sum"}.
        Re-testing swaps the proposed regimen and runs the clinical and herb vectors
        again, so a substitute that introduces a new clash shows up at once.
      </p>
    </div>
  );
}
