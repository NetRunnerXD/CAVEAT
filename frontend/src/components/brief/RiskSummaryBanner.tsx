"use client";

import { AlertTriangle, CheckCircle2, ShieldAlert, Timer } from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import type { RedTeamResponse } from "@/lib/schemas";

const RISK_STYLE: Record<
  RedTeamResponse["overall_risk"],
  { bar: string; text: string; label: string }
> = {
  CRITICAL: {
    bar: "border-rose-300 bg-rose-50",
    text: "text-rose-900",
    label: "Critical",
  },
  HIGH: {
    bar: "border-amber-300 bg-amber-50",
    text: "text-amber-900",
    label: "High",
  },
  MODERATE: {
    bar: "border-slate-300 bg-slate-100",
    text: "text-slate-800",
    label: "Moderate",
  },
  CLEAR: {
    bar: "border-emerald-300 bg-emerald-50",
    text: "text-emerald-900",
    label: "Clear",
  },
};

export function RiskSummaryBanner({ result }: { result: RedTeamResponse }) {
  const style = RISK_STYLE[result.overall_risk];
  const Icon = result.overall_risk === "CLEAR" ? CheckCircle2 : ShieldAlert;

  const counts = [
    { label: "Clinical flags", value: result.prosecutor_flags.length },
    { label: "Stockout substitutes", value: result.shortage_substitutes.length },
    { label: "Herb sabotage alerts", value: result.herb_sabotage_alerts.length },
  ];

  return (
    <div className={cn("rounded-lg border p-4", style.bar)}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <Icon className={cn("mt-0.5 h-6 w-6 shrink-0", style.text)} />
          <div>
            <p className={cn("text-lg font-semibold leading-tight", style.text)}>
              {style.label} risk
            </p>
            <p className="text-sm text-slate-600">
              {result.proposed_regimen_name ?? result.request_echo.proposed_regimen_id}
              {result.proposed_regimen_drugs.length > 0 && (
                <span className="capitalize">
                  {" · "}
                  {result.proposed_regimen_drugs.join(", ")}
                </span>
              )}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1 text-xs text-slate-500">
          <Timer className="h-3.5 w-3.5" />
          {result.elapsed_ms} ms
        </div>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-3">
        {counts.map((count) => (
          <div
            key={count.label}
            className="rounded-md border border-white/70 bg-white/80 px-3 py-2"
          >
            <p className="text-2xl font-semibold tabular-nums text-slate-900">
              {count.value}
            </p>
            <p className="text-xs text-slate-500">{count.label}</p>
          </div>
        ))}
      </div>

      {result.unresolved_checks.length > 0 && (
        <div className="mt-4 flex gap-2 rounded-md border border-slate-300 bg-white/80 px-3 py-2">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
          <div className="flex flex-col gap-1">
            <p className="text-xs font-semibold text-slate-700">
              {result.unresolved_checks.length} check
              {result.unresolved_checks.length === 1 ? "" : "s"} could not run
            </p>
            <ul className="flex flex-col gap-1">
              {result.unresolved_checks.map((check) => (
                <li key={check} className="text-xs text-slate-600">
                  {check}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Badge variant={result.llm_verification.status === "CLEAR" ? "clear" : "default"}>
          Written brief: {result.llm_verification.status.replace("_", " ").toLowerCase()}
        </Badge>
        {result.llm_verification.citation_check_passed === true && (
          <Badge variant="clear">Every citation checked against the input</Badge>
        )}
        {result.llm_verification.invented_source_ids.length > 0 && (
          <Badge variant="critical">
            {result.llm_verification.invented_source_ids.length} invented citation
            {result.llm_verification.invented_source_ids.length === 1 ? "" : "s"},
            narrative discarded
          </Badge>
        )}
      </div>
      {result.llm_verification.detail && (
        <p className="mt-2 text-xs text-slate-600">{result.llm_verification.detail}</p>
      )}
      {result.llm_verification.narrative && (
        <p className="mt-2 whitespace-pre-wrap rounded-md border border-white/70 bg-white/80 p-3 text-sm text-slate-800">
          {result.llm_verification.narrative}
        </p>
      )}
    </div>
  );
}
