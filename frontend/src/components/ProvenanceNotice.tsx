"use client";

import { Database } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { DataProvenanceNotice } from "@/lib/schemas";

const SOURCE_LABEL: Record<string, string> = {
  openfda: "OpenFDA drug labels and FAERS",
  hemonc_regimens: "HemOnc regimen groupings and study counts",
  hemonc_drug_and_condition_identity: "HemOnc drug and condition identity",
  imppat: "IMPPAT 2.0 herbs and phytochemicals",
  cyp450_bioassay: "PubChem CYP450 bioassay",
};

/**
 * What in this answer came from a real download and what did not. This stays
 * visible on every tab, because a fixture that is not labelled is worse than no
 * data at all.
 */
export function ProvenanceNotice({ notice }: { notice: DataProvenanceNotice }) {
  const entries = Object.entries(notice.sources);
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-center gap-2">
        <Database className="h-4 w-4 text-slate-500" />
        <h3 className="text-sm font-semibold text-slate-900">Where this data came from</h3>
      </div>

      <ul className="mt-3 flex flex-col gap-2">
        {entries.map(([key, provenance]) => (
          <li key={key} className="flex flex-wrap items-center gap-2">
            <Badge variant={provenance === "real_download" ? "real" : "fixture"}>
              {provenance === "real_download" ? "Real download" : "Synthetic fixture"}
            </Badge>
            <span className="text-sm text-slate-700">{SOURCE_LABEL[key] ?? key}</span>
            {notice.blocked_sources[key] && (
              <span className="w-full text-xs text-slate-500">
                {notice.blocked_sources[key]}
              </span>
            )}
          </li>
        ))}
      </ul>

      {notice.warning && (
        <p className="mt-3 rounded-md border border-violet-200 bg-violet-50 p-3 text-xs leading-relaxed text-violet-900">
          {notice.warning}
        </p>
      )}
    </div>
  );
}
