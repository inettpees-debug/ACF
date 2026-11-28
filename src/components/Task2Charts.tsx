import { useState, type MouseEvent } from "react";
import { useChartTip, ChartFrame } from "./ChartKit";
import task2charts from "../data/task2-charts.json";

/* ---------------------------------------------------------------------------
   Task 02 figures, redrawn from the group's analysis output in the same
   interactive style as the Task 01 explorer charts.
   Figure 1: the pay-size relation, raw vs winsorized (scatter + fit line).
   Figure 2: coefficient plot with firm-clustered 95% confidence intervals.
   The scatter is a deterministic subsample (every 25th of 19,727
   observations) for display; fit lines and coefficients use the full data,
   exactly as in the group's own figure code (make_figures_v5.py).
--------------------------------------------------------------------------- */

interface ChartSpec {
  points: [number, number][];
  slope: number;
  intercept: number;
  xDomain: [number, number];
  yDomain: [number, number];
  xTicks: number[];
  yTicks: number[];
}

interface CoefRow {
  label: string;
  p: { b: number; lo: number; hi: number };
  s: { b: number; lo: number; hi: number };
}

const charts = task2charts as unknown as {
  meta: { nFull: number; step: number; nShown: number };
  raw: ChartSpec;
  cap: ChartSpec;
  coefRows: CoefRow[];
};

const MINUS = "\u2212";

function fmt(v: number, digits = 2): string {
  return v.toFixed(digits).replace("-", MINUS);
}

/* --- Figure 1: the pay-size relation ---------------------------------------- */

function ScatterPanel({
  spec,
  show,
  hide,
  onHover,
  hoverIdx,
}: {
  spec: ChartSpec;
  show: ReturnType<typeof useChartTip>["show"];
  hide: ReturnType<typeof useChartTip>["hide"];
  onHover: (i: number | null) => void;
  hoverIdx: number | null;
}) {
  const W = 430;
  const H = 300;
  const padL = 40;
  const padR = 12;
  const padT = 14;
  const padB = 34;
  const [x0d, x1d] = spec.xDomain;
  const [y0d, y1d] = spec.yDomain;
  const x = (v: number) => padL + ((v - x0d) / (x1d - x0d)) * (W - padL - padR);
  const y = (v: number) => padT + ((y1d - v) / (y1d - y0d)) * (H - padT - padB);
  const fitAt = (v: number) => spec.slope * v + spec.intercept;
  return (
    <svg className="ex-chart" viewBox={`0 0 ${W} ${H}`} style={{ background: "var(--bg-surface-2)", borderRadius: 4 }}>
      <line className="zero-line" x1={padL} y1={y(0)} x2={W - padR} y2={y(0)} />
      <line className="zero-line" x1={x(0)} y1={padT} x2={x(0)} y2={H - padB} />
      {spec.yTicks.map((v) => (
        <g key={`y${v}`}>
          <line className="gridline" x1={padL} y1={y(v)} x2={W - padR} y2={y(v)} />
          <text className="axis-label" x={padL - 5} y={y(v) + 3} textAnchor="end">
            {v}
          </text>
        </g>
      ))}
      {spec.xTicks.map((v) => (
        <text key={`x${v}`} className="axis-label" x={x(v)} y={H - padB + 14} textAnchor="middle">
          {v}
        </text>
      ))}
      <text className="axis-label" x={W - padR} y={H - 4} textAnchor="end">
        Net income / total assets
      </text>
      <text
        className="axis-label"
        transform={`rotate(-90 12 ${padT + (H - padT - padB) / 2})`}
        x={12}
        y={padT + (H - padT - padB) / 2}
        textAnchor="middle"
      >
        Log annual compensation
      </text>
      {spec.points.map((p, i) => (
        <circle
          key={i}
          className={hoverIdx === i ? "scatter-dot is-hover" : "scatter-dot"}
          cx={x(p[0])}
          cy={y(p[1])}
          r={hoverIdx === i ? 3.5 : 1.6}
        />
      ))}
      <path
        className="fit-line"
        d={`M${x(x0d)},${y(fitAt(x0d))}L${x(x1d)},${y(fitAt(x1d))}`}
      />
      {spec.points.map((p, i) => (
        <circle
          key={`hit-${i}`}
          cx={x(p[0])}
          cy={y(p[1])}
          r={5}
          fill="transparent"
          onMouseMove={(e: MouseEvent<SVGCircleElement>) => {
            onHover(i);
            show(e, [`ROA ${fmt(p[0], 3)}`, `Log compensation ${fmt(p[1], 2)}`]);
          }}
          onMouseLeave={() => {
            onHover(null);
            hide();
          }}
        />
      ))}
    </svg>
  );
}

export function Task2Scatter() {
  const { tip, show, hide } = useChartTip();
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  return (
    <ChartFrame
      tip={tip}
      label="The pay-size relation: log compensation against profitability, raw and winsorized"
    >
      <div className="chart-duo">
        <div className="chart-panel">
          <ScatterPanel
            spec={charts.raw}
            show={show}
            hide={hide}
            onHover={setHoverIdx}
            hoverIdx={hoverIdx}
          />
          <p className="chart-caption">A · Raw regression variables</p>
        </div>
        <div className="chart-panel">
          <ScatterPanel
            spec={charts.cap}
            show={show}
            hide={hide}
            onHover={setHoverIdx}
            hoverIdx={hoverIdx}
          />
          <p className="chart-caption">B · Variables capped at 1% and 99%</p>
        </div>
      </div>
      <div className="ex-chart-labels">
        <span>grey dots: {charts.meta.nShown} of {charts.meta.nFull.toLocaleString()} observations shown (every {charts.meta.step}th)</span>
        <span>amber line: fitted pay-level equation, full data</span>
      </div>
    </ChartFrame>
  );
}

/* --- Figure 2: coefficient plot --------------------------------------------- */

const COEF_PANELS: { key: "p" | "s"; title: string; domain: [number, number]; ticks: number[] }[] = [
  { key: "p", title: "Profitability coefficient", domain: [0, 1.05], ticks: [0, 0.25, 0.5, 0.75, 1] },
  { key: "s", title: "Size elasticity", domain: [0.15, 0.46], ticks: [0.2, 0.25, 0.3, 0.35, 0.4, 0.45] },
];

export function Task2Coefficients() {
  const { tip, show, hide } = useChartTip();
  const [hover, setHover] = useState<string | null>(null);
  const W = 720;
  const H = 234;
  const padL = 190;
  const padR = 14;
  const padT = 16;
  const padB = 30;
  const panelW = (W - padL - padR) / 2 - 14;
  const rowH = 36;
  return (
    <ChartFrame
      tip={tip}
      label="Coefficient estimates with firm-clustered 95% confidence intervals across specifications"
    >
      <svg className="ex-chart" viewBox={`0 0 ${W} ${H}`}>
        {COEF_PANELS.map((panel, j) => {
          const px = padL + j * (panelW + 28);
          const x = (v: number) => px + ((v - panel.domain[0]) / (panel.domain[1] - panel.domain[0])) * panelW;
          return (
            <g key={panel.key}>
              <line className="zero-line" x1={px} y1={H - padB} x2={px + panelW} y2={H - padB} />
              {panel.ticks.map((v) => (
                <text key={v} className="axis-label" x={x(v)} y={H - padB + 14} textAnchor="middle">
                  {v}
                </text>
              ))}
              {charts.coefRows.map((row, k) => {
                const term = row[panel.key];
                const cy = padT + k * rowH + 12;
                const isHover = hover === `${panel.key}-${k}`;
                return (
                  <g key={row.label}>
                    {j === 0 && (
                      <text
                        className="axis-label"
                        x={padL - 8}
                        y={cy + 3}
                        textAnchor="end"
                        fill={isHover ? "var(--text-primary)" : "var(--text-secondary)"}
                      >
                        {row.label}
                      </text>
                    )}
                    <line x1={x(term.lo)} y1={cy} x2={x(term.hi)} y2={cy} stroke="var(--border-strong)" strokeWidth={1.4} />
                    <line x1={x(term.lo)} y1={cy - 4} x2={x(term.lo)} y2={cy + 4} stroke="var(--border-strong)" strokeWidth={1.4} />
                    <line x1={x(term.hi)} y1={cy - 4} x2={x(term.hi)} y2={cy + 4} stroke="var(--border-strong)" strokeWidth={1.4} />
                    <circle cx={x(term.b)} cy={cy} r={isHover ? 5 : 3.4} fill="var(--accent-primary)" />
                  </g>
                );
              })}
            </g>
          );
        })}
        <text className="axis-label" x={W - padR} y={H - 2} textAnchor="end">
          Point estimates and firm-clustered 95% confidence intervals
        </text>
        {COEF_PANELS.map((panel, j) =>
          charts.coefRows.map((row, k) => {
            const term = row[panel.key];
            const cy = padT + k * rowH + 12;
            const px = padL + j * (panelW + 28);
            const x = (v: number) => px + ((v - panel.domain[0]) / (panel.domain[1] - panel.domain[0])) * panelW;
            return (
              <rect
                key={`${panel.key}-${k}-hit`}
                x={Math.min(x(term.lo), x(term.b)) - 8}
                y={cy - rowH / 2}
                width={Math.max(x(term.hi), x(term.b)) - Math.min(x(term.lo), x(term.b)) + 16}
                height={rowH}
                fill="transparent"
                onMouseMove={(e) => {
                  setHover(`${panel.key}-${k}`);
                  show(e, [
                    row.label,
                    `${panel.title}: ${fmt(term.b, 3)}`,
                    `95% CI [${fmt(term.lo, 3)}, ${fmt(term.hi, 3)}]`,
                  ]);
                }}
                onMouseLeave={() => {
                  setHover(null);
                  hide();
                }}
              />
            );
          }),
        )}
      </svg>
      <div className="ex-chart-labels">
        <span>left panel: profitability coefficient</span>
        <span>right panel: size elasticity</span>
        <span>amber dot: point estimate · whiskers: firm-clustered 95% CI</span>
      </div>
    </ChartFrame>
  );
}
