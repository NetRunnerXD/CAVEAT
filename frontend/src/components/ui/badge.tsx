import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium transition-colors",
  {
    variants: {
      variant: {
        default: "border-slate-300 bg-slate-100 text-slate-700",
        critical: "border-rose-300 bg-rose-50 text-rose-800",
        high: "border-amber-300 bg-amber-50 text-amber-900",
        moderate: "border-slate-300 bg-slate-100 text-slate-700",
        clear: "border-emerald-300 bg-emerald-50 text-emerald-800",
        fixture: "border-violet-300 bg-violet-50 text-violet-800",
        real: "border-sky-300 bg-sky-50 text-sky-800",
        citation:
          "cursor-pointer border-slate-300 bg-white font-mono text-slate-600 hover:border-slate-500 hover:bg-slate-50",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { badgeVariants };
