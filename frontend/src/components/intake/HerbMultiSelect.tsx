"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { Leaf, X } from "lucide-react";
import { searchHerbs } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Input, Label } from "@/components/ui/field";

type Props = {
  value: string[];
  onChange: (next: string[]) => void;
};

/** Debounced autocomplete backed by GET /api/v1/catalog/herbs. */
export function HerbMultiSelect({ value, onChange }: Props) {
  const [term, setTerm] = React.useState("");
  const [debounced, setDebounced] = React.useState("");
  const [open, setOpen] = React.useState(false);

  React.useEffect(() => {
    const id = setTimeout(() => setDebounced(term), 250);
    return () => clearTimeout(id);
  }, [term]);

  const { data, isFetching } = useQuery({
    queryKey: ["catalog", "herbs", debounced],
    queryFn: () => searchHerbs(debounced),
    staleTime: 5 * 60 * 1000,
  });

  const options = (data ?? []).filter((h) => !value.includes(h.botanical_name));
  const anyFixture = (data ?? []).some((h) => h.provenance === "SYNTHETIC_FIXTURE");

  function add(name: string) {
    onChange([...value, name]);
    setTerm("");
    setDebounced("");
  }

  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor="herb-search">Herbal and ayurvedic use</Label>
      <div className="relative">
        <Leaf className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-emerald-600" />
        <Input
          id="herb-search"
          className="pl-8"
          placeholder="Botanical or common name, e.g. kali mirch"
          value={term}
          onChange={(e) => {
            setTerm(e.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          autoComplete="off"
        />
        {open && (options.length > 0 || isFetching) && (
          <ul className="absolute z-20 mt-1 max-h-64 w-full overflow-y-auto rounded-md border border-slate-200 bg-white py-1 shadow-lg">
            {isFetching && options.length === 0 && (
              <li className="px-3 py-2 text-xs text-slate-400">Searching…</li>
            )}
            {options.map((herb) => (
              <li key={herb.herb_id}>
                <button
                  type="button"
                  className="flex w-full flex-col items-start gap-0.5 px-3 py-2 text-left hover:bg-slate-50"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => add(herb.botanical_name)}
                >
                  <span className="text-sm font-medium text-slate-900">
                    {herb.botanical_name}
                  </span>
                  <span className="text-xs text-slate-500">
                    {herb.common_names.join(", ") || "no common names recorded"}
                    {" · "}
                    {herb.phytochemical_count} phytochemical
                    {herb.phytochemical_count === 1 ? "" : "s"}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {value.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {value.map((herb) => (
            <Badge key={herb} variant="default" className="gap-1 py-1">
              <span className="italic">{herb}</span>
              <button
                type="button"
                aria-label={`Remove ${herb}`}
                onClick={() => onChange(value.filter((h) => h !== herb))}
                className="text-slate-400 transition-colors hover:text-slate-900"
              >
                <X className="h-3 w-3" />
              </button>
            </Badge>
          ))}
        </div>
      )}

      {anyFixture && (
        <p className="text-xs text-violet-700">
          The herb catalogue is a labelled synthetic fixture. IMPPAT 2.0 could not be
          downloaded, so these entries stand in for its records.
        </p>
      )}
    </div>
  );
}
