"use client";

import * as React from "react";
import { AlertCircle, FlaskConical, Network, Replace } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { PatientIntakeForm } from "@/components/intake/PatientIntakeForm";
import { RiskSummaryBanner } from "@/components/brief/RiskSummaryBanner";
import { ProsecutorFlagList } from "@/components/brief/ProsecutorFlagList";
import {
  EvidenceDrawer,
  type EvidenceSelection,
} from "@/components/brief/EvidenceDrawer";
import { SubstituteTable } from "@/components/mutator/SubstituteTable";
import { SabotageFlowGraph } from "@/components/graph/SabotageFlowGraph";
import { ProvenanceNotice } from "@/components/ProvenanceNotice";
import { useRedTeamAnalysis } from "@/hooks/useRedTeamAnalysis";
import { EMPTY_REQUEST, type TrapPreset } from "@/lib/presets";
import type { AnalyzeRequest } from "@/lib/schemas";

export default function RedTeamWorkbench() {
  const [request, setRequest] = React.useState<AnalyzeRequest>(EMPTY_REQUEST);
  const [preset, setPreset] = React.useState<TrapPreset | null>(null);
  const [evidence, setEvidence] = React.useState<EvidenceSelection | null>(null);
  const [tab, setTab] = React.useState("brief");
  const analysis = useRedTeamAnalysis();
  const result = analysis.data;

  function run(next: AnalyzeRequest) {
    setRequest(next);
    setEvidence(null);
    analysis.mutate(next);
  }

  function loadPreset(next: TrapPreset) {
    setPreset(next);
    setRequest(next.request);
    analysis.reset();
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* ------------------------------------------- left rail, 4 columns */}
      <aside className="lg:col-span-4">
        <div className="lg:sticky lg:top-20">
          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">
              Patient and proposed regimen
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Everything here is sent to the engine as written. Nothing is inferred.
            </p>
            <div className="mt-4">
              <PatientIntakeForm
                request={request}
                onChange={setRequest}
                onSubmit={run}
                onPreset={loadPreset}
                isRunning={analysis.isPending}
              />
            </div>
          </div>

          {preset && (
            <div className="mt-4 rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-sm font-medium text-slate-900">{preset.label}</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                {preset.summary}
              </p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {(["V1_CLINICAL", "V2_SHORTAGE", "V3_HERB"] as const).map((vector) => (
                  <Badge
                    key={vector}
                    variant={preset.triggers.includes(vector) ? "high" : "default"}
                  >
                    {vector === "V1_CLINICAL"
                      ? "Clinical"
                      : vector === "V2_SHORTAGE"
                        ? "Shortage"
                        : "Herb"}
                    {preset.triggers.includes(vector) ? " fires" : " quiet"}
                  </Badge>
                ))}
              </div>
              {preset.quietVectorNote && (
                <p className="mt-2 text-xs leading-relaxed text-slate-500">
                  {preset.quietVectorNote}
                </p>
              )}
            </div>
          )}
        </div>
      </aside>

      {/* -------------------------------------- right workspace, 8 columns */}
      <section className="flex flex-col gap-4 lg:col-span-8">
        {analysis.isError && (
          <div className="flex items-start gap-2 rounded-lg border border-rose-300 bg-rose-50 p-4">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-700" />
            <div>
              <p className="text-sm font-semibold text-rose-900">
                Nothing was rendered, because the answer did not pass validation
              </p>
              <p className="mt-1 text-sm text-rose-800">{analysis.error.message}</p>
            </div>
          </div>
        )}

        {!result && !analysis.isPending && !analysis.isError && (
          <div className="rounded-lg border border-dashed border-slate-300 bg-white p-10 text-center">
            <FlaskConical className="mx-auto h-8 w-8 text-slate-300" />
            <p className="mt-3 text-sm font-medium text-slate-700">
              Nothing has been run yet
            </p>
            <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">
              Load a demo trap case or fill in the patient on the left, then run the
              red team. Three vectors argue against the regimen: FDA label rules,
              shortage substitution and herb interference.
            </p>
          </div>
        )}

        {analysis.isPending && (
          <div className="rounded-lg border border-slate-200 bg-white p-10 text-center">
            <p className="text-sm text-slate-500">
              Running the clinical prosecutor, the shortage mutator and the herb
              guardian…
            </p>
          </div>
        )}

        {result && (
          <>
            <RiskSummaryBanner result={result} />

            <Tabs value={tab} onValueChange={setTab}>
              <TabsList>
                <TabsTrigger value="brief">
                  <AlertCircle className="h-4 w-4" />
                  Prosecutor brief
                  <Badge variant="default">{result.prosecutor_flags.length}</Badge>
                </TabsTrigger>
                <TabsTrigger value="substitutes">
                  <Replace className="h-4 w-4" />
                  Shortage substitutes
                  <Badge variant="default">{result.shortage_substitutes.length}</Badge>
                </TabsTrigger>
                <TabsTrigger value="graph">
                  <Network className="h-4 w-4" />
                  Herb-chemo pathway
                  <Badge variant="default">{result.herb_sabotage_alerts.length}</Badge>
                </TabsTrigger>
              </TabsList>

              <TabsContent value="brief">
                <ProsecutorFlagList
                  flags={result.prosecutor_flags}
                  onEvidence={setEvidence}
                />
              </TabsContent>

              <TabsContent value="substitutes">
                <SubstituteTable
                  result={result}
                  isRunning={analysis.isPending}
                  onRetest={(substitute) =>
                    run({
                      ...request,
                      proposed_regimen_id: substitute.regimen_id,
                    })
                  }
                />
              </TabsContent>

              <TabsContent value="graph">
                <SabotageFlowGraph
                  subgraph={result.sabotage_subgraph}
                  alerts={result.herb_sabotage_alerts}
                />
              </TabsContent>
            </Tabs>

            <ProvenanceNotice notice={result.data_provenance} />
          </>
        )}
      </section>

      <EvidenceDrawer selection={evidence} onClose={() => setEvidence(null)} />
    </div>
  );
}
