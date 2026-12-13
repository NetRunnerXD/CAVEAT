"use client";

import { Badge } from "@/components/ui/badge";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from "@/components/ui/sheet";
import { SheetHeader } from "@/components/ui/sheet";
import type { EvidenceRef } from "@/lib/schemas";

export type EvidenceSelection = {
  title: string;
  /** The citation that was clicked, so it can be shown first. */
  focusRef: string;
  refs: string[];
  evidence: EvidenceRef[];
};

const KIND_LABEL: Record<EvidenceRef["kind"], string> = {
  openfda_label: "OpenFDA drug label",
  openfda_faers: "OpenFDA FAERS report counts",
  hemonc_concept: "HemOnc concept",
  imppat_phytochemical: "IMPPAT phytochemical",
  cyp450_model: "CYP450 inhibition model",
  spec_assertion: "Build specification assertion",
};

function provenanceBadge(provenance: EvidenceRef["provenance"]) {
  if (provenance === "real_download")
    return <Badge variant="real">Real download</Badge>;
  if (provenance === "SYNTHETIC_FIXTURE")
    return <Badge variant="fixture">Synthetic fixture, not real data</Badge>;
  return <Badge variant="default">From the specification</Badge>;
}

export function EvidenceDrawer({
  selection,
  onClose,
}: {
  selection: EvidenceSelection | null;
  onClose: () => void;
}) {
  const rows = selection
    ? [...selection.evidence].sort((a, b) =>
        a.ref === selection.focusRef ? -1 : b.ref === selection.focusRef ? 1 : 0,
      )
    : [];
  const uncited = selection
    ? selection.refs.filter((ref) => !selection.evidence.some((e) => e.ref === ref))
    : [];

  return (
    <Sheet open={selection !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent>
        {selection && (
          <>
            <SheetHeader>
              <SheetTitle>{selection.title}</SheetTitle>
              <SheetDescription>
                The source behind this finding, quoted as it was captured.
              </SheetDescription>
            </SheetHeader>

            <div className="flex flex-col gap-3">
              {rows.map((row) => (
                <div
                  key={row.ref}
                  className={
                    row.ref === selection.focusRef
                      ? "rounded-md border-2 border-slate-400 bg-slate-50 p-3"
                      : "rounded-md border border-slate-200 p-3"
                  }
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="default">{KIND_LABEL[row.kind]}</Badge>
                    {provenanceBadge(row.provenance)}
                  </div>
                  <p className="mt-2 break-all font-mono text-xs text-slate-500">
                    {row.ref}
                  </p>
                  {row.text ? (
                    <blockquote className="mt-2 border-l-2 border-slate-300 pl-3 text-sm leading-relaxed text-slate-800">
                      {row.text}
                    </blockquote>
                  ) : (
                    <p className="mt-2 text-sm text-slate-500">
                      This source carries no quotable text; the identifier is the
                      whole of it.
                    </p>
                  )}
                </div>
              ))}

              {uncited.length > 0 && (
                <div className="rounded-md border border-amber-300 bg-amber-50 p-3">
                  <p className="text-xs font-semibold text-amber-900">
                    {uncited.length} citation
                    {uncited.length === 1 ? " has" : "s have"} no source text in this
                    response
                  </p>
                  <ul className="mt-1 flex flex-col gap-0.5">
                    {uncited.map((ref) => (
                      <li key={ref} className="break-all font-mono text-xs text-amber-900">
                        {ref}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}
