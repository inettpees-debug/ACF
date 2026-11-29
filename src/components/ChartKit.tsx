import { useState, type ReactNode, type MouseEvent } from "react";

/* ---------------------------------------------------------------------------
   Shared hover-tooltip kit for the site's SVG charts.
   A chart renders inside .chart-frame (position:relative); on pointer move
   it reports a tip with page-frame coordinates and the tooltip is drawn
   as an absolutely positioned panel, edge-clamped by the frame width.
--------------------------------------------------------------------------- */

export interface TipState {
  x: number;
  y: number;
  lines: (string | null)[];
}

export function useChartTip() {
  const [tip, setTip] = useState<TipState | null>(null);
  const show = (e: MouseEvent<SVGElement>, lines: (string | null)[]) => {
    // Coordinates relative to the chart frame (which may hold several svgs,
    // e.g. the Task 02 scatter pair), so the tip always follows the pointer.
    const frame = (e.currentTarget as Element).closest(".chart-frame");
    const rect = (frame ?? e.currentTarget.ownerSVGElement)?.getBoundingClientRect();
    if (!rect) return;
    const x = Math.min(Math.max(e.clientX - rect.left, 60), rect.width - 60);
    const y = Math.max(e.clientY - rect.top, 0);
    setTip({ x, y, lines });
  };
  const hide = () => setTip(null);
  return { tip, show, hide };
}

export function ChartFrame({
  children,
  tip,
  label,
}: {
  children: ReactNode;
  tip: TipState | null;
  label: string;
}) {
  return (
    <div className="chart-frame" role="group" aria-label={label}>
      {children}
      {tip && (
        <div
          className="chart-tip"
          style={{ left: tip.x, top: tip.y }}
          role="status"
        >
          {tip.lines.map((line, i) =>
            line === null ? (
              <span key={i} className="chart-tip-rule" />
            ) : (
              <span key={i} className={i === 0 ? "is-head" : undefined}>
                {line}
              </span>
            ),
          )}
        </div>
      )}
    </div>
  );
}
