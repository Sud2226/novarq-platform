"use client";
import { money, titleCase } from "@/lib/format";

// One series (value per stage): single brand hue, no legend, direct value labels,
// 4px rounded data-end anchored at the baseline, hover tooltip with count + value.
export function PipelineChart({ stages }: { stages: { stage: string; count: number; value: number }[] }) {
  const max = Math.max(1, ...stages.map((s) => s.value));
  return (
    <div className="space-y-2" role="table" aria-label="Pipeline value by stage">
      {stages.map((s) => (
        <div key={s.stage} role="row" className="group grid grid-cols-[96px_1fr_120px] items-center gap-3" title={`${titleCase(s.stage)}: ${s.count} opportunities, ${money(s.value)}`}>
          <div role="cell" className="text-xs text-slate-600">{titleCase(s.stage)}</div>
          <div role="cell" className="h-5 rounded-r bg-slate-100">
            <div className="h-5 rounded-r-[4px] bg-brand-500 transition-[width] group-hover:bg-brand-600" style={{ width: `${(s.value / max) * 100}%`, minWidth: s.value ? 4 : 0 }} />
          </div>
          <div role="cell" className="text-right text-xs tabular-nums text-slate-700">{money(s.value)} <span className="text-slate-400">· {s.count}</span></div>
        </div>
      ))}
    </div>
  );
}
