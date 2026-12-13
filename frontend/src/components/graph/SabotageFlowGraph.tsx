"use client";

import * as React from "react";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Badge } from "@/components/ui/badge";
import type { HerbSabotageAlert, SabotageSubgraph } from "@/lib/schemas";

const COLUMN_X = [0, 260, 520, 780];
const ROW_HEIGHT = 110;

const KIND_STYLE: Record<string, { ring: string; chip: string; caption: string }> = {
  IndianHerb: {
    ring: "border-emerald-400",
    chip: "bg-emerald-50 text-emerald-800",
    caption: "Herb",
  },
  Phytochemical: {
    ring: "border-teal-400",
    chip: "bg-teal-50 text-teal-800",
    caption: "Phytochemical",
  },
  MetabolicEnzyme: {
    ring: "border-sky-400",
    chip: "bg-sky-50 text-sky-800",
    caption: "CYP450 enzyme",
  },
  ChemoDrug: {
    ring: "border-slate-400",
    chip: "bg-slate-100 text-slate-800",
    caption: "Chemotherapy drug",
  },
};

type PathwayNodeData = {
  label: string;
  kind: string;
  provenance?: string | null;
};

function PathwayNode({ data }: NodeProps) {
  const node = data as PathwayNodeData;
  const style = KIND_STYLE[node.kind] ?? {
    ring: "border-slate-300",
    chip: "bg-slate-100 text-slate-700",
    caption: node.kind,
  };
  return (
    <div
      className={`w-48 rounded-lg border-2 bg-white px-3 py-2 shadow-sm ${style.ring}`}
    >
      <Handle type="target" position={Position.Left} className="!bg-slate-400" />
      <p className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-medium ${style.chip}`}>
        {style.caption}
      </p>
      <p className="mt-1 text-sm font-semibold leading-tight text-slate-900">
        {node.label}
      </p>
      {node.provenance === "SYNTHETIC_FIXTURE" && (
        <p className="mt-1 text-[10px] font-medium text-violet-700">
          synthetic fixture
        </p>
      )}
      <Handle type="source" position={Position.Right} className="!bg-slate-400" />
    </div>
  );
}

const nodeTypes = { pathway: PathwayNode };

const TOXICITY_COLOR = "#be123c"; // rose-700, toxicity amplification
const NEUTRALISATION_COLOR = "#7e22ce"; // purple-700, efficacy neutralisation

export function SabotageFlowGraph({
  subgraph,
  alerts,
}: {
  subgraph: SabotageSubgraph;
  alerts: HerbSabotageAlert[];
}) {
  const { nodes, edges } = React.useMemo(() => {
    const perColumn = new Map<number, number>();
    const flowNodes: Node[] = subgraph.nodes.map((node) => {
      const row = perColumn.get(node.column) ?? 0;
      perColumn.set(node.column, row + 1);
      return {
        id: node.id,
        type: "pathway",
        position: {
          x: COLUMN_X[Math.min(node.column, COLUMN_X.length - 1)],
          y: row * ROW_HEIGHT,
        },
        data: {
          label: node.label,
          kind: node.kind,
          provenance: node.provenance ?? null,
        },
        draggable: true,
      };
    });

    const flowEdges: Edge[] = subgraph.edges.map((edge) => {
      const colour =
        edge.failure_mode === "EFFICACY_NEUTRALIZATION"
          ? NEUTRALISATION_COLOR
          : edge.failure_mode === "TOXICITY_AMPLIFICATION"
            ? TOXICITY_COLOR
            : "#94a3b8";
      return {
        id: edge.id,
        source: edge.source,
        target: edge.target,
        type: "smoothstep",
        animated: edge.failure_mode !== null && edge.failure_mode !== undefined,
        label:
          edge.probability !== null && edge.probability !== undefined
            ? `${edge.label ?? edge.rel} p=${edge.probability.toFixed(3)}`
            : (edge.label ?? edge.rel),
        labelBgPadding: [6, 3] as [number, number],
        labelBgStyle: { fill: "#ffffff", fillOpacity: 0.9 },
        labelStyle: { fontSize: 11, fill: "#334155" },
        style: { stroke: colour, strokeWidth: 2 },
        markerEnd: { type: MarkerType.ArrowClosed, color: colour },
      };
    });

    return { nodes: flowNodes, edges: flowEdges };
  }, [subgraph]);

  if (subgraph.nodes.length === 0) {
    return (
      <p className="rounded-md border border-slate-200 bg-white p-6 text-sm text-slate-500">
        No herb reached a drug in this regimen. Either no herb was entered, or none
        of this regimen&apos;s drugs has a CYP450 clearance pathway on its FDA label,
        which is the only route the guardian can follow.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
        <span className="flex items-center gap-1.5">
          <span
            className="inline-block h-0.5 w-6"
            style={{ backgroundColor: TOXICITY_COLOR }}
          />
          Toxicity amplification
        </span>
        <span className="flex items-center gap-1.5">
          <span
            className="inline-block h-0.5 w-6"
            style={{ backgroundColor: NEUTRALISATION_COLOR }}
          />
          Efficacy neutralisation
        </span>
        <span className="text-slate-400">
          Herb → phytochemical → CYP450 enzyme → chemotherapy drug
        </span>
      </div>

      <div className="h-[420px] rounded-lg border border-slate-200 bg-slate-50">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          fitView
          fitViewOptions={{ padding: 0.2 }}
          proOptions={{ hideAttribution: false }}
          minZoom={0.3}
          maxZoom={1.6}
        >
          <Background color="#cbd5e1" gap={20} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      <div className="flex flex-col gap-3">
        {alerts.map((alert) => (
          <div
            key={`${alert.herb}-${alert.target_drug}`}
            className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
          >
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={alert.severity === "CRITICAL" ? "critical" : "high"}>
                {alert.severity}
              </Badge>
              <Badge
                variant={
                  alert.failure_mode === "EFFICACY_NEUTRALIZATION" ? "default" : "critical"
                }
              >
                {alert.failure_mode === "EFFICACY_NEUTRALIZATION"
                  ? "Efficacy neutralisation"
                  : "Toxicity amplification"}
              </Badge>
              <span className="text-xs tabular-nums text-slate-500">
                inhibition p={alert.inhibition_prob.toFixed(3)} · enzyme weight{" "}
                {alert.enzyme_weight.toFixed(2)} · path risk{" "}
                {alert.path_risk_score.toFixed(3)}
              </span>
            </div>
            <p className="mt-2 text-sm font-semibold text-slate-900">
              <span className="italic">{alert.herb}</span>
              {alert.herb_common_names.length > 0 && (
                <span className="font-normal text-slate-500">
                  {" "}
                  ({alert.herb_common_names.join(", ")})
                </span>
              )}
            </p>
            <p className="mt-1 text-sm leading-relaxed text-slate-700">
              {alert.mechanism}
            </p>
            <p className="mt-2 text-sm leading-relaxed text-slate-900">
              <span className="font-medium">Pause guidance. </span>
              {alert.pause_guidance}
            </p>
            <p className="mt-2 font-mono text-[10px] text-slate-400">
              {alert.model_version}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
