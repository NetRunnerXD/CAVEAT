"use client";

import * as React from "react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import type { ProsecutorFlag, Severity } from "@/lib/schemas";
import type { EvidenceSelection } from "@/components/brief/EvidenceDrawer";

const SEVERITY_ORDER: Record<Severity, number> = {
  CRITICAL: 0,
  HIGH: 1,
  MODERATE: 2,
};

const SEVERITY_STYLE: Record<Severity, { card: string; variant: "critical" | "high" | "moderate" }> =
  {
    CRITICAL: { card: "border-l-4 border-l-rose-600", variant: "critical" },
    HIGH: { card: "border-l-4 border-l-amber-500", variant: "high" },
    MODERATE: { card: "border-l-4 border-l-slate-400", variant: "moderate" },
  };

const VECTOR_LABEL: Record<ProsecutorFlag["vector"], string> = {
  V1_CLINICAL: "Clinical prosecutor",
  V2_SHORTAGE: "Shortage mutator",
  V3_HERB: "Herb guardian",
};

export function ProsecutorFlagList({
  flags,
  onEvidence,
}: {
  flags: ProsecutorFlag[];
  onEvidence: (selection: EvidenceSelection) => void;
}) {
  const [filter, setFilter] = React.useState<Severity | "ALL">("ALL");

  const counts = React.useMemo(() => {
    const next: Record<Severity, number> = { CRITICAL: 0, HIGH: 0, MODERATE: 0 };
    for (const flag of flags) next[flag.severity] += 1;
    return next;
  }, [flags]);

  const visible = React.useMemo(
    () =>
      flags
        .filter((flag) => filter === "ALL" || flag.severity === filter)
        .sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity]),
    [flags, filter],
  );

  if (flags.length === 0) {
    return (
      <p className="rounded-md border border-slate-200 bg-white p-6 text-sm text-slate-500">
        No clinical flag fired. That means none of the label rules bound to a real
        FDA label in this build matched this patient, not that the regimen is safe.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-1.5">
        {(["ALL", "CRITICAL", "HIGH", "MODERATE"] as const).map((option) => (
          <button
            key={option}
            type="button"
            onClick={() => setFilter(option)}
            className={cn(
              "rounded border px-2.5 py-1 text-xs font-medium transition-colors",
              filter === option
                ? "border-slate-900 bg-slate-900 text-white"
                : "border-slate-300 bg-white text-slate-600 hover:bg-slate-50",
            )}
          >
            {option === "ALL"
              ? `All ${flags.length}`
              : `${option.charAt(0)}${option.slice(1).toLowerCase()} ${counts[option]}`}
          </button>
        ))}
      </div>

      {visible.map((flag) => {
        const style = SEVERITY_STYLE[flag.severity];
        return (
          <div
            key={flag.id}
            className={cn(
              "rounded-lg border border-slate-200 bg-white p-4 shadow-sm",
              style.card,
            )}
          >
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={style.variant}>{flag.severity}</Badge>
              <Badge variant="default">{VECTOR_LABEL[flag.vector]}</Badge>
            </div>
            <h4 className="mt-2 text-sm font-semibold text-slate-900">{flag.title}</h4>
            <p className="mt-1 text-sm leading-relaxed text-slate-700">
              {flag.mechanism}
            </p>
            <p className="mt-2 text-sm leading-relaxed text-slate-900">
              <span className="font-medium">Recommended action. </span>
              {flag.recommended_action}
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-1.5">
              {flag.evidence_refs.map((ref) => (
                <button
                  key={ref}
                  type="button"
                  onClick={() =>
                    onEvidence({
                      title: flag.title,
                      focusRef: ref,
                      refs: flag.evidence_refs,
                      evidence: flag.evidence,
                    })
                  }
                >
                  <Badge variant="citation" className="max-w-[22rem] truncate py-1">
                    {ref}
                  </Badge>
                </button>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
