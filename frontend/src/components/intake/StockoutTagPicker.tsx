"use client";

import * as React from "react";
import { PackageX } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/field";

type Props = {
  /** Every drug the catalogue knows, so a pharmacist can flag anything. */
  allDrugs: string[];
  /** The drugs in the regimen on the desk right now, offered first. */
  regimenDrugs: string[];
  value: string[];
  onChange: (next: string[]) => void;
};

/** Hospital pharmacy stockout selector. */
export function StockoutTagPicker({
  allDrugs,
  regimenDrugs,
  value,
  onChange,
}: Props) {
  const [showAll, setShowAll] = React.useState(false);

  function toggle(drug: string) {
    onChange(
      value.includes(drug) ? value.filter((d) => d !== drug) : [...value, drug],
    );
  }

  const others = allDrugs.filter((d) => !regimenDrugs.includes(d));
  const offStock = value.filter((d) => !regimenDrugs.includes(d));

  return (
    <div className="flex flex-col gap-2">
      <Label>Pharmacy stockouts</Label>
      {regimenDrugs.length === 0 ? (
        <p className="text-xs text-slate-400">
          Choose a regimen to flag its agents as out of stock.
        </p>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {regimenDrugs.map((drug) => {
            const selected = value.includes(drug);
            return (
              <button key={drug} type="button" onClick={() => toggle(drug)}>
                <Badge
                  variant={selected ? "critical" : "default"}
                  className="gap-1 py-1 capitalize"
                >
                  {selected && <PackageX className="h-3 w-3" />}
                  {drug}
                </Badge>
              </button>
            );
          })}
        </div>
      )}

      {offStock.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {offStock.map((drug) => (
            <button key={drug} type="button" onClick={() => toggle(drug)}>
              <Badge variant="critical" className="gap-1 py-1 capitalize">
                <PackageX className="h-3 w-3" />
                {drug}
              </Badge>
            </button>
          ))}
        </div>
      )}

      {others.length > 0 && (
        <>
          <button
            type="button"
            className="self-start text-xs text-slate-500 underline-offset-2 hover:underline"
            onClick={() => setShowAll((s) => !s)}
          >
            {showAll ? "Hide the rest of the formulary" : "Flag another agent"}
          </button>
          {showAll && (
            <div className="max-h-40 overflow-y-auto rounded-md border border-slate-200 p-2">
              <div className="flex flex-wrap gap-1.5">
                {others.map((drug) => (
                  <button key={drug} type="button" onClick={() => toggle(drug)}>
                    <Badge
                      variant={value.includes(drug) ? "critical" : "default"}
                      className="py-1 capitalize"
                    >
                      {drug}
                    </Badge>
                  </button>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
