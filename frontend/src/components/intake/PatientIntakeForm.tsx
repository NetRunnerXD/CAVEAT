"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { Play, RotateCcw } from "lucide-react";
import { fetchRegimens } from "@/lib/api";
import {
  BIOMARKER_OPTIONS,
  COMORBIDITY_OPTIONS,
  EMPTY_REQUEST,
  TRAP_PRESETS,
  TREATMENT_LINES,
  type TrapPreset,
} from "@/lib/presets";
import type { AnalyzeRequest } from "@/lib/schemas";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Label, Select } from "@/components/ui/field";
import { HerbMultiSelect } from "@/components/intake/HerbMultiSelect";
import { StockoutTagPicker } from "@/components/intake/StockoutTagPicker";

type Props = {
  request: AnalyzeRequest;
  onChange: (next: AnalyzeRequest) => void;
  onSubmit: (request: AnalyzeRequest) => void;
  onPreset: (preset: TrapPreset) => void;
  isRunning: boolean;
};

const MED_SUGGESTIONS = [
  "warfarin",
  "acenocoumarol",
  "phenytoin",
  "clarithromycin",
  "fluconazole",
  "omeprazole",
];

export function PatientIntakeForm({
  request,
  onChange,
  onSubmit,
  onPreset,
  isRunning,
}: Props) {
  const { data: catalog } = useQuery({
    queryKey: ["catalog", "regimens"],
    queryFn: () => fetchRegimens(),
    staleTime: 10 * 60 * 1000,
  });

  const conditions = catalog?.conditions ?? [];
  const regimens = React.useMemo(
    () =>
      (catalog?.regimens ?? []).filter(
        (r) => r.condition_id === request.patient.cancer_condition_id,
      ),
    [catalog, request.patient.cancer_condition_id],
  );
  const chosenRegimen = regimens.find(
    (r) => r.regimen_id === request.proposed_regimen_id,
  );

  function patch(next: Partial<AnalyzeRequest>) {
    onChange({ ...request, ...next });
  }
  function patchPatient(next: Partial<AnalyzeRequest["patient"]>) {
    onChange({ ...request, patient: { ...request.patient, ...next } });
  }
  function patchLabs(next: Partial<AnalyzeRequest["patient"]["labs"]>) {
    patchPatient({ labs: { ...request.patient.labs, ...next } });
  }

  function labNumber(raw: string): number | null {
    if (raw.trim() === "") return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  }

  function toggleIn(list: string[], item: string): string[] {
    return list.includes(item) ? list.filter((i) => i !== item) : [...list, item];
  }

  const ready =
    request.patient.cancer_condition_id !== "" &&
    request.proposed_regimen_id !== "";

  return (
    <form
      className="flex flex-col gap-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready) onSubmit(request);
      }}
    >
      {/* ------------------------------------------------ demo trap cases */}
      <div className="flex flex-col gap-2 rounded-md border border-slate-200 bg-slate-100/60 p-3">
        <Label htmlFor="preset">Load a demo trap case</Label>
        <Select
          id="preset"
          defaultValue=""
          onChange={(e) => {
            const preset = TRAP_PRESETS.find((p) => p.id === e.target.value);
            if (preset) onPreset(preset);
          }}
        >
          <option value="" disabled>
            Choose a pre-wired scenario
          </option>
          {TRAP_PRESETS.map((preset) => (
            <option key={preset.id} value={preset.id}>
              {preset.label}
            </option>
          ))}
        </Select>
        <p className="text-xs text-slate-500">
          Each case says which of the three vectors it trips, so an empty tab is
          never ambiguous.
        </p>
      </div>

      {/* ----------------------------------------------------- the patient */}
      <div className="grid grid-cols-2 gap-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="age">Age</Label>
          <Input
            id="age"
            type="number"
            min={0}
            max={120}
            value={request.patient.age}
            onChange={(e) => patchPatient({ age: Number(e.target.value) || 0 })}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="sex">Sex</Label>
          <Select
            id="sex"
            value={request.patient.sex}
            onChange={(e) =>
              patchPatient({ sex: e.target.value as AnalyzeRequest["patient"]["sex"] })
            }
          >
            <option value="F">F</option>
            <option value="M">M</option>
            <option value="O">Other</option>
          </Select>
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <Label htmlFor="condition">Cancer condition</Label>
        <Select
          id="condition"
          value={request.patient.cancer_condition_id}
          onChange={(e) =>
            onChange({
              ...request,
              patient: { ...request.patient, cancer_condition_id: e.target.value },
              proposed_regimen_id: "",
              stockout_drugs: [],
            })
          }
        >
          <option value="">Select a condition</option>
          {conditions.map((c) => (
            <option key={c.condition_id} value={c.condition_id}>
              {c.name}
            </option>
          ))}
        </Select>
      </div>

      <div className="flex flex-col gap-1.5">
        <Label htmlFor="regimen">Proposed regimen</Label>
        <Select
          id="regimen"
          value={request.proposed_regimen_id}
          disabled={regimens.length === 0}
          onChange={(e) => patch({ proposed_regimen_id: e.target.value })}
        >
          <option value="">
            {regimens.length === 0 ? "Select a condition first" : "Select a regimen"}
          </option>
          {regimens.map((r) => (
            <option key={r.regimen_id} value={r.regimen_id}>
              {r.name} ({r.treatment_line}, {r.intent})
            </option>
          ))}
        </Select>
        {chosenRegimen && (
          <p className="text-xs capitalize text-slate-500">
            {chosenRegimen.drugs.join(" · ")}
          </p>
        )}
      </div>

      <div className="flex flex-col gap-1.5">
        <Label htmlFor="line">Treatment line</Label>
        <Select
          id="line"
          value={request.patient.treatment_line}
          onChange={(e) => patchPatient({ treatment_line: e.target.value })}
        >
          {TREATMENT_LINES.map((line) => (
            <option key={line} value={line}>
              {line}
            </option>
          ))}
        </Select>
      </div>

      {/* -------------------------------------------------------- the labs */}
      <div className="flex flex-col gap-2">
        <Label>Organ function</Label>
        <div className="grid grid-cols-3 gap-2">
          <div className="flex flex-col gap-1">
            <Input
              aria-label="Creatinine clearance in mL per minute"
              type="number"
              step="0.1"
              placeholder="CrCl"
              value={request.patient.labs.crcl_ml_min ?? ""}
              onChange={(e) => patchLabs({ crcl_ml_min: labNumber(e.target.value) })}
            />
            <span className="text-[10px] text-slate-400">CrCl mL/min</span>
          </div>
          <div className="flex flex-col gap-1">
            <Input
              aria-label="Total bilirubin in mg per dL"
              type="number"
              step="0.1"
              placeholder="Bili"
              value={request.patient.labs.bilirubin_mg_dl ?? ""}
              onChange={(e) =>
                patchLabs({ bilirubin_mg_dl: labNumber(e.target.value) })
              }
            />
            <span className="text-[10px] text-slate-400">Bili mg/dL</span>
          </div>
          <div className="flex flex-col gap-1">
            <Input
              aria-label="Absolute neutrophil count, thousands per microlitre"
              type="number"
              step="0.1"
              placeholder="ANC"
              value={request.patient.labs.anc_k_ul ?? ""}
              onChange={(e) => patchLabs({ anc_k_ul: labNumber(e.target.value) })}
            />
            <span className="text-[10px] text-slate-400">ANC x10³/µL</span>
          </div>
        </div>
      </div>

      {/* ----------------------------------------------- comorbid and tests */}
      <div className="flex flex-col gap-2">
        <Label>Comorbidities</Label>
        <div className="flex flex-wrap gap-1.5">
          {COMORBIDITY_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() =>
                patchPatient({
                  comorbidities: toggleIn(
                    request.patient.comorbidities,
                    option.value,
                  ),
                })
              }
            >
              <Badge
                variant={
                  request.patient.comorbidities.includes(option.value)
                    ? "high"
                    : "default"
                }
                className="py-1"
              >
                {option.label}
              </Badge>
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <Label>Biomarkers already tested</Label>
        <div className="flex flex-wrap gap-1.5">
          {BIOMARKER_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() =>
                patchPatient({
                  biomarkers_tested: toggleIn(
                    request.patient.biomarkers_tested,
                    option.value,
                  ),
                })
              }
            >
              <Badge
                variant={
                  request.patient.biomarkers_tested.includes(option.value)
                    ? "clear"
                    : "default"
                }
                className="py-1"
              >
                {option.label}
              </Badge>
            </button>
          ))}
        </div>
        <p className="text-xs text-slate-500">
          Anything left unselected counts as not on file, which some label rules
          treat as a risk in itself.
        </p>
      </div>

      <div className="flex flex-col gap-2">
        <Label>Concurrent medication</Label>
        <div className="flex flex-wrap gap-1.5">
          {MED_SUGGESTIONS.map((med) => (
            <button
              key={med}
              type="button"
              onClick={() =>
                patchPatient({
                  concurrent_meds: toggleIn(request.patient.concurrent_meds, med),
                })
              }
            >
              <Badge
                variant={
                  request.patient.concurrent_meds.includes(med) ? "high" : "default"
                }
                className="py-1 capitalize"
              >
                {med}
              </Badge>
            </button>
          ))}
        </div>
      </div>

      <StockoutTagPicker
        allDrugs={catalog?.drugs ?? []}
        regimenDrugs={chosenRegimen?.drugs ?? []}
        value={request.stockout_drugs}
        onChange={(stockout_drugs) => patch({ stockout_drugs })}
      />

      <HerbMultiSelect
        value={request.patient_herbs}
        onChange={(patient_herbs) => patch({ patient_herbs })}
      />

      <div className="flex gap-2 pt-1">
        <Button type="submit" className="flex-1" disabled={!ready || isRunning}>
          <Play className="h-4 w-4" />
          {isRunning ? "Running three vectors…" : "Run the red team"}
        </Button>
        <Button
          type="button"
          variant="outline"
          size="icon"
          aria-label="Clear the form"
          onClick={() => onChange(EMPTY_REQUEST)}
        >
          <RotateCcw className="h-4 w-4" />
        </Button>
      </div>
      {!ready && (
        <p className="-mt-3 text-xs text-slate-400">
          Choose a condition and a regimen to run.
        </p>
      )}
    </form>
  );
}
