import { useMemo, useState, type ReactNode } from "react";
import task1 from "../data/task1.json";
import { useChartTip, ChartFrame } from "./ChartKit";

/* ---------------------------------------------------------------------------
   The Task 01 explorer.
   Every number comes from the group's analysis script
   (analysis-adv-corp-fin-group-assignment-task-1.py), precomputed by running
   it directly and dumped into src/data/task1.json. Nothing is recomputed by
   a second implementation; the one exception is the per-day AAR path and
   the per-deal CAR sums, which are plain averages and sums of the script's
   abnormal returns. Structure and wording follow the colleague's handover.
--------------------------------------------------------------------------- */

type ModelId = "baseline" | "short" | "long" | "market-adjusted";
type OutlierId = "all" | "mad" | "winsor" | "kmi" | "so";

interface TestStats {
  n: number;
  caar: number | null;
  ciLo: number | null;
  ciHi: number | null;
  detect: number | null;
  median: number | null;
  pos: number | null;
  t: number;
  p: number | null;
  z: number;
  pz: number | null;
  ps: number | null;
  pw: number | null;
  disp?: number;
}

interface GridEntry {
  tests: Record<OutlierId, TestStats>;
  madDrops: number[];
  madTickers: string[];
  winsorLo: number | null;
  winsorHi: number | null;
}

interface ModelSummaryRow {
  stat: string;
  mean: number | null;
  median: number | null;
  sd: number | null;
  min: number | null;
  q25: number | null;
  q75: number | null;
  max: number | null;
}

interface PerDealModel {
  id: number;
  n: number;
  est: boolean;
  a: number | null;
  b: number | null;
  tb: number | null;
  r2: number | null;
}

interface ModelData {
  summary: ModelSummaryRow[];
  perDeal: PerDealModel[];
  ar: Record<string, (number | null)[]>;
}

interface Deal {
  id: number;
  acquirer: string;
  ticker: string;
  date0: string;
}

interface WalkDay {
  0: number;
  1: string;
  2: number | null;
  3: number | null;
  4: number | null;
  5: number | null;
}

interface WalkModel {
  scatter: [number, number][];
  days: WalkDay[];
  a: number | null;
  b: number | null;
  r2: number | null;
  n: number;
}

interface Task1Data {
  deals: Deal[];
  models: Record<ModelId, ModelData>;
  grid: Record<string, GridEntry>;
  walkthrough: Record<string, Record<ModelId, WalkModel>>;
  facts: Record<string, number | string>;
}

const data = task1 as unknown as Task1Data;

const DAYS = Array.from({ length: 21 }, (_, i) => i - 10);

const MODELS: { id: ModelId; label: string; note: string }[] = [
  {
    id: "baseline",
    label: "Market model, days −250 to −50",
    note: "Suggested in the brief; ends 50 days before the announcement so that rumors do not enter the benchmark.",
  },
  {
    id: "short",
    label: "Market model, days −150 to −50",
    note: "A shorter, more recent window, in case a firm's risk changed during the year before the deal.",
  },
  {
    id: "long",
    label: "Market model, days −250 to −11",
    note: "More data and closer to the event, ending just before the widest event window, at the risk of including a run-up.",
  },
  {
    id: "market-adjusted",
    label: "Market-adjusted model",
    note: "No estimation: the abnormal return is the stock's return minus the S&P 500 return (α = 0, β = 1). A check, not an alternative answer.",
  },
];

const OUTLIERS: { id: OutlierId; label: string; note: string }[] = [
  { id: "all", label: "All deals", note: "Every deal as measured." },
  {
    id: "mad",
    label: "MAD rule",
    note: "Drops extreme deals by a rule fixed before any result: more than 3 robust standard deviations from the median. The MAD is not inflated by the outliers it looks for.",
  },
  {
    id: "winsor",
    label: "Winsorized 5/95",
    note: "Keeps every deal but pulls the most extreme CARs in to the 5th and 95th percentiles.",
  },
  {
    id: "kmi",
    label: "Without Kinder Morgan",
    note: "Kinder Morgan's prices start in February 2011, so its market model rests on 121 instead of 201 returns.",
  },
  {
    id: "so",
    label: "Without Southern Co and Schlumberger 2015",
    note: "Their event days saw market moves of −3.94% and +3.90%, where an error in beta shifts the abnormal return most.",
  },
];

const WALK_DEALS: { id: 1 | 4 | 9; name: string; note: string }[] = [
  { id: 1, name: "AbbVie", note: "a clean case" },
  { id: 4, name: "Amgen", note: "announced on a Sunday, so day 0 is the Monday" },
  { id: 9, name: "Centene", note: "a 2-for-1 split at day −92 adjusted by the split ratio" },
];

/* --- formatting, report conventions (handover section 6) --------------------- */

const MINUS = "\u2212";

function num(value: number | null | undefined, digits: number): string {
  if (value === null || value === undefined) return "—";
  return value.toFixed(digits).replace("-", MINUS);
}

function pct(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined) return "—";
  return `${num(value * 100, digits)}%`;
}

function p3(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return num(value, 3);
}

function windowLabel(start: number, end: number): string {
  if (start === end) return `day ${start}`;
  const fmt = (v: number) =>
    v === 0 ? "0" : v > 0 ? `+${v}` : `${MINUS}${Math.abs(v)}`;
  return `${fmt(start)} to ${fmt(end)}`;
}

function gridKey(model: ModelId, start: number, end: number): string {
  return `${model}|s${start}e${end}`;
}

/* --- significance in words ---------------------------------------------------- */

function significanceInWords(t: TestStats): string {
  if (t.p === null) return "—";
  if (t.p < 0.05) {
    return `Significant at 5% under the main test (p = ${p3(t.p)}).`;
  }
  return `Not significant at 5% under the main test (p = ${p3(t.p)}).`;
}

/* --- where this appears in the report (handover section 7.1) -------------------- */

const REPORT_WINDOWS: [number, number][] = [
  [0, 0],
  [-1, 1],
  [-2, 2],
  [0, 1],
  [-5, 5],
  [-10, 10],
];

function whereInReport(model: ModelId, outlier: OutlierId, start: number, end: number): string {
  const isReportWindow = REPORT_WINDOWS.some(([s, e]) => s === start && e === end);
  const isBaselineWindow =
    (start === 0 && end === 0) || (start === -1 && end === 1) || (start === -2 && end === 2);
  if (model === "baseline" && outlier === "all") {
    if (start === 0 && end === 0)
      return "Table 5; Table 8, first row; Table 7, cell (day 0, −250 to −50)";
    if (start === -1 && end === 1)
      return "Table 6; Tables 9 and 10, first row; Table 7";
    if (start === -2 && end === 2)
      return "Table 6; Tables 9 and 10, first row; Table 7";
    if (isReportWindow) return "Table 7 (CAAR and cross-sectional p only)";
    return "Not in the report: computed with the same method";
  }
  if (outlier === "all") {
    if (isReportWindow)
      return `Table 7, row ${windowLabel(start, end)} (CAAR and cross-sectional p only)`;
    return "Not in the report: computed with the same method";
  }
  if (model === "baseline" && isBaselineWindow)
    return "Tables 8 to 10 (outlying observations)";
  return "Not in the report: computed with the same method";
}

/* --- charts ---------------------------------------------------------------------
   Every chart reacts to the pointer: a tooltip with the exact values and a
   highlight on the hovered element. Tooltips use the shared ChartKit. ---- */

function CiChart({ t }: { t: TestStats }) {
  const { tip, show, hide } = useChartTip();
  if (t.caar === null || t.ciLo === null || t.ciHi === null) return null;
  const lo = t.ciLo * 100;
  const hi = t.ciHi * 100;
  const caar = t.caar * 100;
  const pad = Math.max(Math.abs(lo), Math.abs(hi)) * 1.15;
  const W = 560;
  const H = 72;
  const x = (v: number) => 20 + ((v + pad) / (2 * pad)) * (W - 40);
  const zero = x(0);
  return (
    <ChartFrame tip={tip} label={`CAAR ${pct(t.caar)} with 95% confidence interval from ${pct(t.ciLo)} to ${pct(t.ciHi)}`}>
      <svg
        className="ex-chart"
        viewBox={`0 0 ${W} ${H}`}
      >
        <line className="gridline" x1={0} y1={H / 2} x2={W} y2={H / 2} />
        <line className="zero-line" x1={zero} y1={12} x2={zero} y2={H - 12} />
        <line
          x1={x(lo)}
          y1={H / 2}
          x2={x(hi)}
          y2={H / 2}
          stroke="var(--border-strong)"
          strokeWidth={2}
        />
        <line x1={x(lo)} y1={H / 2 - 7} x2={x(lo)} y2={H / 2 + 7} stroke="var(--border-strong)" strokeWidth={2} />
        <line x1={x(hi)} y1={H / 2 - 7} x2={x(hi)} y2={H / 2 + 7} stroke="var(--border-strong)" strokeWidth={2} />
        <circle
          cx={x(caar)}
          cy={H / 2}
          r={tip ? 7 : 5}
          fill="var(--accent-primary)"
        />
        <text className="axis-label" x={x(lo)} y={H - 4} textAnchor="middle">
          {pct(t.ciLo)}
        </text>
        <text className="axis-label" x={x(hi)} y={H - 4} textAnchor="middle">
          {pct(t.ciHi)}
        </text>
        <text className="axis-label" x={zero} y={12} textAnchor="middle">
          0
        </text>
        <rect
          x={Math.min(x(lo), x(caar)) - 12}
          y={0}
          width={Math.max(x(hi), x(caar)) - Math.min(x(lo), x(caar)) + 24}
          height={H}
          fill="transparent"
          onMouseMove={(e) =>
            show(e, [
              `CAAR ${pct(t.caar)}`,
              `95% CI [${pct(t.ciLo)}, ${pct(t.ciHi)}]`,
              `N ${t.n} · p = ${p3(t.p)}`,
            ])
          }
          onMouseLeave={hide}
        />
      </svg>
    </ChartFrame>
  );
}

function PathChart({
  aar,
  caarPath,
  start,
  end,
}: {
  aar: { day: number; aar: number | null; t: number | null }[];
  caarPath: { day: number; caar: number }[];
  start: number;
  end: number;
}) {
  const { tip, show, hide } = useChartTip();
  const [hoverDay, setHoverDay] = useState<number | null>(null);
  const W = 720;
  const H = 260;
  const padL = 44;
  const padR = 16;
  const padT = 14;
  const padB = 26;
  const x = (d: number) => padL + ((d + 10) / 20) * (W - padL - padR);
  const allVals = [
    ...aar.map((v) => v.aar ?? 0),
    ...caarPath.map((v) => v.caar),
  ];
  const maxAbs = Math.max(...allVals.map((v) => Math.abs(v)), 0.001) * 1.15;
  const y = (v: number) => padT + ((maxAbs - v) / (2 * maxAbs)) * (H - padT - padB);
  const bw = (W - padL - padR) / 21 / 2.2;
  const caarLine = caarPath
    .filter((p) => p.caar !== null)
    .map((p, i) => `${i === 0 ? "M" : "L"}${x(p.day).toFixed(1)},${y(p.caar).toFixed(1)}`)
    .join(" ");
  const colW = (W - padL - padR) / 21;
  return (
    <ChartFrame tip={tip} label="Average abnormal return per event day with the cumulative CAAR">
      <svg
        className="ex-chart"
        viewBox={`0 0 ${W} ${H}`}
      >
        <rect
          className="window-band"
          x={x(start)}
          y={padT}
          width={x(end) - x(start)}
          height={H - padT - padB}
        />
        <line className="zero-line" x1={padL} y1={y(0)} x2={W - padR} y2={y(0)} />
        {[-0.02, 0.02].map((g) => (
          <line key={g} className="gridline" x1={padL} y1={y(g)} x2={W - padR} y2={y(g)} />
        ))}
        {hoverDay !== null && (
          <line
            className="hover-guide"
            x1={x(hoverDay)}
            y1={padT}
            x2={x(hoverDay)}
            y2={H - padB}
          />
        )}
        {aar.map((v) => {
          if (v.aar === null) return null;
          const yy = y(0);
          const h = Math.abs(y(v.aar) - yy);
          const isHover = hoverDay === v.day;
          return (
            <rect
              key={v.day}
              className={isHover ? "bar-hover" : v.aar >= 0 ? "bar-pos" : "bar-neg"}
              x={x(v.day) - bw / 2}
              y={v.aar >= 0 ? y(v.aar) : yy}
              width={bw}
              height={Math.max(h, 1)}
            />
          );
        })}
        <path className="series" d={caarLine} />
        {hoverDay !== null && (
          <circle
            cx={x(hoverDay)}
            cy={y(caarPath[hoverDay + 10]?.caar ?? 0)}
            r={4}
            fill="var(--accent-primary)"
          />
        )}
        {DAYS.filter((d) => d % 5 === 0 || d === 0).map((d) => (
          <text key={d} className="axis-label" x={x(d)} y={H - 8} textAnchor="middle">
            {d === 0 ? "0" : d > 0 ? `+${d}` : String(d).replace("-", MINUS)}
          </text>
        ))}
        <text className="axis-label" x={padL - 6} y={y(maxAbs * 0.8) + 3} textAnchor="end">
          {pct(maxAbs * 0.8, 0)}
        </text>
        <text className="axis-label" x={padL - 6} y={y(0) + 3} textAnchor="end">
          0%
        </text>
        <text className="axis-label" x={padL - 6} y={y(-maxAbs * 0.8) + 3} textAnchor="end">
          {pct(-maxAbs * 0.8, 0)}
        </text>
        {aar.map((v) => (
          <rect
            key={`hit-${v.day}`}
            x={x(v.day) - colW / 2}
            y={padT}
            width={colW}
            height={H - padT - padB}
            fill="transparent"
            onMouseMove={(e) => {
              setHoverDay(v.day);
              const caar = caarPath[v.day + 10]?.caar ?? null;
              show(e, [
                `Day ${v.day === 0 ? "0" : v.day > 0 ? `+${v.day}` : String(v.day).replace("-", MINUS)}`,
                `AAR ${pct(v.aar)}`,
                `t = ${num(v.t, 2)}`,
                `CAAR from day ${MINUS}10: ${pct(caar)}`,
              ]);
            }}
            onMouseLeave={() => {
              setHoverDay(null);
              hide();
            }}
          />
        ))}
      </svg>
    </ChartFrame>
  );
}

function CarBars({
  cars,
  mean,
}: {
  cars: { id: number; label: string; car: number | null; dropped: boolean; note?: string; original?: number | null }[];
  mean: number | null;
}) {
  const { tip, show, hide } = useChartTip();
  const [hoverId, setHoverId] = useState<number | null>(null);
  const W = 720;
  const rowH = 13;
  const H = cars.length * rowH + 24;
  const padL = 210;
  const padR = 56;
  const maxAbs = Math.max(...cars.map((c) => Math.abs(c.car ?? 0)), 0.001) * 1.1;
  const x0 = padL + ((maxAbs) / (2 * maxAbs)) * (W - padL - padR);
  const x = (v: number) => padL + ((v + maxAbs) / (2 * maxAbs)) * (W - padL - padR);
  return (
    <ChartFrame tip={tip} label="Per-deal cumulative abnormal returns, sorted">
      <svg
        className="ex-chart"
        viewBox={`0 0 ${W} ${H}`}
      >
        <line className="zero-line" x1={x0} y1={4} x2={x0} y2={H - 20} />
        {mean !== null && (
          <line className="mean-line" x1={x(mean)} y1={4} x2={x(mean)} y2={H - 20} />
        )}
        {cars.map((c, i) => {
          const cy = i * rowH + 10;
          const v = c.car ?? 0;
          const w = Math.abs(x(v) - x0);
          const isHover = hoverId === c.id;
          return (
            <g key={c.id}>
              <text
                className="axis-label"
                x={padL - 8}
                y={cy + 3.5}
                textAnchor="end"
                fill={isHover ? "var(--text-primary)" : undefined}
              >
                {c.label}
              </text>
              <rect
                className={isHover ? "bar-hover" : c.dropped ? "bar-dropped" : v >= 0 ? "bar-pos" : "bar-neg"}
                x={v >= 0 ? x0 : x0 - w}
                y={cy - 3}
                width={Math.max(w, 1)}
                height={6}
              />
              <text
                className="axis-label"
                x={W - padR + 52}
                y={cy + 3.5}
                textAnchor="end"
                fill={c.dropped ? "var(--text-muted)" : "var(--text-secondary)"}
              >
                {pct(c.car)}
              </text>
            </g>
          );
        })}
        <text className="axis-label" x={padL - 8} y={H - 6} textAnchor="end">
          deal (day 0)
        </text>
        <text className="axis-label" x={x0} y={H - 6} textAnchor="middle">
          0
        </text>
        <text className="axis-label" x={W - padR + 52} y={H - 6} textAnchor="end">
          CAR
        </text>
        {cars.map((c, i) => (
          <rect
            key={`hit-${c.id}`}
            x={0}
            y={i * rowH}
            width={W}
            height={rowH}
            fill="transparent"
            onMouseMove={(e) => {
              setHoverId(c.id);
              show(e, [
                `Deal ${String(c.id).padStart(2, "0")} · ${c.label.split(" · ")[0].slice(3)} ${c.label.split(" · ")[1] ?? ""}`,
                `CAR ${pct(c.car)}`,
                c.dropped ? "dropped by the current rule" : null,
                c.original !== null && c.original !== undefined
                  ? `winsorized from ${pct(c.original)}`
                  : null,
              ]);
            }}
            onMouseLeave={() => {
              setHoverId(null);
              hide();
            }}
          />
        ))}
      </svg>
    </ChartFrame>
  );
}

function ScatterChart({ walk }: { walk: WalkModel }) {
  const { tip, show, hide } = useChartTip();
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const W = 560;
  const H = 340;
  const padL = 44;
  const padR = 16;
  const padT = 14;
  const padB = 30;
  const xs = walk.scatter.map((p) => p[0] ?? 0);
  const ys = walk.scatter.map((p) => p[1] ?? 0);
  const all = [...xs, ...ys];
  const min = Math.min(...all);
  const max = Math.max(...all);
  const x = (v: number) => padL + ((v - min) / (max - min)) * (W - padL - padR);
  const y = (v: number) => padT + ((max - v) / (max - min)) * (H - padT - padB);
  const a = walk.a ?? 0;
  const b = walk.b ?? 1;
  return (
    <ChartFrame tip={tip} label="Estimation-window stock returns against S&P 500 returns with the fitted line">
      <svg
        className="ex-chart"
        viewBox={`0 0 ${W} ${H}`}
      >
        <line className="zero-line" x1={padL} y1={y(0)} x2={W - padR} y2={y(0)} />
        <line className="zero-line" x1={x(0)} y1={padT} x2={x(0)} y2={H - padB} />
        {walk.scatter.map((p, i) => (
          <circle
            key={i}
            className={hoverIdx === i ? "scatter-dot is-hover" : "scatter-dot"}
            cx={x(p[0] ?? 0)}
            cy={y(p[1] ?? 0)}
            r={hoverIdx === i ? 4 : 1.8}
          />
        ))}
        <path
          className="fit-line"
          d={`M${x(min)},${y(a + b * min)}L${x(max)},${y(a + b * max)}`}
        />
        <text className="axis-label" x={W - padR} y={H - 8} textAnchor="end">
          S&P 500 return
        </text>
        <text className="axis-label" x={8} y={padT + 4}>
          stock return
        </text>
        {walk.scatter.map((p, i) => (
          <circle
            key={`hit-${i}`}
            cx={x(p[0] ?? 0)}
            cy={y(p[1] ?? 0)}
            r={6}
            fill="transparent"
            onMouseMove={(e) => {
              setHoverIdx(i);
              show(e, [
                `Market ${pct(p[0], 2)} · Stock ${pct(p[1], 2)}`,
              ]);
            }}
            onMouseLeave={() => {
              setHoverIdx(null);
              hide();
            }}
          />
        ))}
      </svg>
    </ChartFrame>
  );
}

/* --- the explorer ------------------------------------------------------------------ */

export default function Task1Explorer() {
  const [start, setStart] = useState(-2);
  const [end, setEnd] = useState(2);
  const [model, setModel] = useState<ModelId>("baseline");
  const [outlier, setOutlier] = useState<OutlierId>("all");
  const [walkDeal, setWalkDeal] = useState<1 | 4 | 9>(1);

  const entry = data.grid[gridKey(model, start, end)];
  const t = entry?.tests[outlier];
  const isSecondary = end - start + 1 > 5;

  const dealsById = useMemo(() => {
    const m = new Map<number, Deal>();
    for (const d of data.deals) m.set(d.id, d);
    return m;
  }, []);

  const modelData = data.models[model];

  /* View B: AAR path and CAAR from day −10, from the script's abnormal returns */
  const path = useMemo(() => {
    const drop = new Set<number>();
    if (outlier === "mad") for (const id of entry?.madDrops ?? []) drop.add(id);
    if (outlier === "kmi") drop.add(26);
    if (outlier === "so") {
      drop.add(37);
      drop.add(39);
    }
    const aar: { day: number; aar: number | null; t: number | null }[] = [];
    let caar = 0;
    const caarPath: { day: number; caar: number }[] = [];
    for (const day of DAYS) {
      const vals: number[] = [];
      for (const deal of data.deals) {
        if (drop.has(deal.id)) continue;
        const v = modelData.ar[String(deal.id)]?.[day + 10];
        if (typeof v === "number") vals.push(v);
      }
      const n = vals.length;
      if (n === 0) {
        aar.push({ day, aar: null, t: null });
        caarPath.push({ day, caar });
        continue;
      }
      const mean = vals.reduce((s, v) => s + v, 0) / n;
      const sd = Math.sqrt(
        vals.reduce((s, v) => s + (v - mean) ** 2, 0) / (n - 1),
      );
      aar.push({ day, aar: mean, t: sd > 0 ? mean / (sd / Math.sqrt(n)) : null });
      caar += mean;
      caarPath.push({ day, caar });
    }
    return { aar, caarPath };
  }, [model, outlier, entry, modelData]);

  /* View C: per-deal CARs over the selected window */
  const perDealCars = useMemo(() => {
    const drop = new Set<number>();
    if (outlier === "mad") for (const id of entry?.madDrops ?? []) drop.add(id);
    if (outlier === "kmi") drop.add(26);
    if (outlier === "so") {
      drop.add(37);
      drop.add(39);
    }
    const lo = entry?.winsorLo ?? null;
    const hi = entry?.winsorHi ?? null;
    const rows = data.deals.map((deal) => {
      let car: number | null = null;
      let original: number | null = null;
      for (let d = start; d <= end; d++) {
        const v = modelData.ar[String(deal.id)]?.[d + 10];
        if (typeof v === "number") car = (car ?? 0) + v;
      }
      if (car !== null && outlier === "winsor" && lo !== null && hi !== null) {
        const clamped = Math.min(Math.max(car, lo), hi);
        if (clamped !== car) {
          original = car;
          car = clamped;
        }
      }
      return {
        id: deal.id,
        label: `${String(deal.id).padStart(2, "0")} ${deal.ticker} · ${deal.date0}`,
        car,
        dropped: drop.has(deal.id),
        original,
      };
    });
    rows.sort((a, b) => (b.car ?? 0) - (a.car ?? 0));
    return rows;
  }, [model, outlier, entry, modelData, start, end]);

  const maxAbsT = Math.max(
    ...path.aar.map((v) => (v.t !== null ? Math.abs(v.t) : 0)),
  );
  const maxAbsTDay = path.aar.reduce(
    (best, v) => (v.t !== null && Math.abs(v.t) > Math.abs(best?.t ?? 0) ? v : best),
    path.aar[0],
  );

  const walk = data.walkthrough[String(walkDeal)]?.[model];

  return (
    <div className="explorer">
      <p className="explorer-note">
        This page accompanies the Task 1 report and uses the same data,
        method and numbers. The report is the group&apos;s answer; this page
        lets you change three of its choices and see how the results respond.
      </p>

      {/* --- Controls ------------------------------------------------------- */}
      <div className="explorer-layout">
      <aside className="ex-controls">
        <div className="ex-control">
          <p className="ex-legend">EVENT WINDOW</p>
          <div className="ex-options">
            <label className="ex-option" htmlFor="ex-start">
              from{" "}
              <select
                id="ex-start"
                className="ex-select"
                value={start}
                onChange={(e) => {
                  const v = Number(e.target.value);
                  setStart(v);
                  if (v > end) setEnd(v < 0 ? 0 : v);
                }}
              >
                {Array.from({ length: 11 }, (_, i) => i - 10).map((v) => (
                  <option key={v} value={v}>
                    {v === 0 ? "0" : v}
                  </option>
                ))}
              </select>
            </label>
            <label className="ex-option" htmlFor="ex-end">
              to{" "}
              <select
                id="ex-end"
                className="ex-select"
                value={end}
                onChange={(e) => {
                  const v = Number(e.target.value);
                  setEnd(v);
                  if (v < start) setStart(v > 0 ? 0 : v);
                }}
              >
                {Array.from({ length: 11 }, (_, i) => i).map((v) => (
                  <option key={v} value={v}>
                    {v === 0 ? "0" : `+${v}`}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="ex-presets">
            {(
              [
                { s: 0, e: 0, label: "day 0" },
                { s: -1, e: 1, label: "−1 to +1" },
                { s: -2, e: 2, label: "−2 to +2" },
              ] as const
            ).map((p) => (
              <button
                key={p.label}
                type="button"
                className={`ex-preset ${start === p.s && end === p.e ? "is-active" : ""}`}
                onClick={() => {
                  setStart(p.s);
                  setEnd(p.e);
                }}
              >
                {p.label}
              </button>
            ))}
          </div>
          <p className="ex-one-liner">
            The trading days around the announcement over which each deal&apos;s
            abnormal returns are added up. Day 0 is the first trading day on or
            after the announcement.
          </p>
          {isSecondary && (
            <p className="ex-one-liner">
              Longer windows add more noise and more overlap between deals, so
              an insignificant result here carries less weight.
            </p>
          )}
        </div>

        <div className="ex-control">
          <p className="ex-legend">NORMAL-RETURN MODEL</p>
          <p className="ex-control-q">
            How the return each stock would have had without the announcement
            is estimated.
          </p>
          <div className="ex-options">
            {MODELS.map((m) => (
              <label
                key={m.id}
                className={`ex-option ${model === m.id ? "is-active" : ""}`}
              >
                <input
                  type="radio"
                  name="ex-model"
                  value={m.id}
                  checked={model === m.id}
                  onChange={() => setModel(m.id)}
                />
                {m.label}
              </label>
            ))}
          </div>
          <p className="ex-one-liner">
            {MODELS.find((m) => m.id === model)?.note}
          </p>
        </div>

        <div className="ex-control">
          <p className="ex-legend">OUTLYING OBSERVATIONS</p>
          <p className="ex-control-q">
            How deals with extreme results are treated. Each option is a rule
            the group fixed before seeing any result.
          </p>
          <div className="ex-options">
            {OUTLIERS.map((o) => (
              <label
                key={o.id}
                className={`ex-option ${outlier === o.id ? "is-active" : ""}`}
              >
                <input
                  type="radio"
                  name="ex-outlier"
                  value={o.id}
                  checked={outlier === o.id}
                  onChange={() => setOutlier(o.id)}
                />
                {o.label}
              </label>
            ))}
          </div>
          <p className="ex-one-liner">
            {OUTLIERS.find((o) => o.id === outlier)?.note}
          </p>
          {outlier === "mad" && entry && entry.madTickers.length > 0 && (
            <p className="ex-one-liner">
              Dropped for the current window: {entry.madTickers.join(", ")}.
            </p>
          )}
        </div>

        <div className="ex-meta-row">
          <button
            type="button"
            className="ex-reset"
            onClick={() => {
              setStart(-2);
              setEnd(2);
              setModel("baseline");
              setOutlier("all");
            }}
          >
            Reset to the report&apos;s baseline
          </button>
          <p className="ex-where">
            Where this appears in the report:{" "}
            <strong>{whereInReport(model, outlier, start, end)}</strong>
          </p>
        </div>
      </aside>

      <div className="ex-views">
      {/* --- View A: CAAR and tests ---------------------------------------- */}
      {t && (
        <section className="ex-view" aria-label="CAAR and tests">
          <div className="ex-view-head">
            <h3 className="ex-view-title">A · CAAR and tests</h3>
            <p className="ex-view-sub">
              Average cumulative abnormal return (CAAR) across deals for the
              selected window, with the four tests used in the report.
            </p>
          </div>
          <p className="ex-verdict">{significanceInWords(t)}</p>
          <CiChart t={t} />
          <div className="ex-fact-row">
            <span>N {t.n}</span>
            <span>CAAR {pct(t.caar)}</span>
            <span>median CAR {pct(t.median)}</span>
            <span>positive {Math.round((t.pos ?? 0) * 100)}%</span>
            <span>95% CI [{pct(t.ciLo)}, {pct(t.ciHi)}]</span>
          </div>
          <div className="ex-table-wrap">
            <table className="ex-table">
              <thead>
                <tr>
                  <th scope="col">Test</th>
                  <th scope="col">Statistic</th>
                  <th scope="col">p-value</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td className="is-key">Cross-sectional t-test (main test)</td>
                  <td className="is-accent">{num(t.t, 2)}</td>
                  <td>{p3(t.p)}</td>
                </tr>
                <tr>
                  <td className="is-key">Time-series test (J1)</td>
                  <td>{num(t.z, 2)}</td>
                  <td>{p3(t.pz)}</td>
                </tr>
                <tr>
                  <td className="is-key">Sign test</td>
                  <td>—</td>
                  <td>{p3(t.ps)}</td>
                </tr>
                <tr>
                  <td className="is-key">Wilcoxon signed-rank test</td>
                  <td>—</td>
                  <td>{p3(t.pw)}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div className="ex-fact-row">
            {outlier === "all" && t.disp !== undefined && (
              <span>
                Dispersion ratio {t.disp.toFixed(1)}: announcements make returns
                more volatile than in the estimation window.
              </span>
            )}
            {t.detect !== null && (
              <span>
                Detectable effect (80% power) {pct(t.detect)}: no significant
                effect is not the same as no effect.
              </span>
            )}
          </div>
        </section>
      )}

      {/* --- View B: AAR path ------------------------------------------------ */}
      <section className="ex-view" aria-label="AAR path">
        <div className="ex-view-head">
          <h3 className="ex-view-title">B · AAR path</h3>
          <p className="ex-view-sub">
            How the abnormal return builds up day by day around the
            announcement. A leak would show before day 0, an announcement after
            the close on day +1.
          </p>
        </div>
        <PathChart aar={path.aar} caarPath={path.caarPath} start={start} end={end} />
        <div className="ex-chart-labels">
          <span>bars: AAR per day</span>
          <span>amber line: CAAR cumulated from day −10</span>
          <span>shaded: selected window</span>
        </div>
        <div className="ex-fact-row">
          <span>
            Largest |t| across days: {num(maxAbsT, 2)} on day{" "}
            {(maxAbsTDay?.day ?? 0) > 0 ? `+${maxAbsTDay.day}` : (maxAbsTDay?.day ?? 0)}
          </span>
          {model === "baseline" && outlier === "all" && (
            <span>
              Report (largest |t| 1.91, critical value 2.01): no single day is
              significant at 5%.
            </span>
          )}
        </div>
        {outlier === "winsor" && (
          <p className="ex-one-liner">
            Winsorizing applies to each deal&apos;s CAR over the selected
            window, not to daily abnormal returns, so the path shows all deals
            unchanged.
          </p>
        )}
        {outlier === "mad" && entry && entry.madTickers.length > 0 && (
          <p className="ex-one-liner">
            Deals dropped for the selected window are left out of the path.
          </p>
        )}
      </section>

      {/* --- View C: per-deal CARs ------------------------------------------- */}
      <section className="ex-view" aria-label="Per-deal CARs">
        <div className="ex-view-head">
          <h3 className="ex-view-title">C · Per-deal CARs</h3>
          <p className="ex-view-sub">
            Each acquirer&apos;s cumulative abnormal return over the selected
            window. The average hides large reactions in both directions, and a
            few deals can move it.
          </p>
        </div>
        <CarBars cars={perDealCars} mean={t?.caar ?? null} />
        <div className="ex-chart-labels">
          <span>amber line: the CAAR for the current settings</span>
          {outlier === "mad" && <span>hollow bars: dropped by the MAD rule</span>}
          {outlier === "winsor" && <span>values pulled to the 5th/95th percentile are recomputed; original values marked in the table below</span>}
        </div>
        <div className="ex-table-wrap">
          <table className="ex-table">
            <thead>
              <tr>
                <th scope="col">Deal</th>
                <th scope="col">Acquirer</th>
                <th scope="col">Day 0</th>
                <th scope="col">CAR {windowLabel(start, end)}</th>
                <th scope="col">Note</th>
              </tr>
            </thead>
            <tbody>
              {perDealCars.map((row) => {
                const deal = dealsById.get(row.id);
                const droppedRow = outlier === "mad" && (entry?.madDrops ?? []).includes(row.id);
                const kmiRow = outlier === "kmi" && row.id === 26;
                const soRow = outlier === "so" && (row.id === 37 || row.id === 39);
                const dropped = droppedRow || kmiRow || soRow;
                return (
                  <tr key={row.id} className={dropped ? "is-dropped" : ""}>
                    <td className="is-key">{String(row.id).padStart(2, "0")}</td>
                    <td>{deal?.acquirer}</td>
                    <td>{deal?.date0}</td>
                    <td className="is-strong">{pct(row.car)}</td>
                    <td>
                      {row.original !== null
                        ? `winsorized from ${pct(row.original)}`
                        : droppedRow
                          ? "dropped by the MAD rule"
                          : kmiRow
                            ? "dropped: short price history"
                            : soRow
                              ? "dropped: market moved on the event day"
                              : ""}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* --- View D: market model properties --------------------------------- */}
      <section className="ex-view" aria-label="Market model properties">
        <div className="ex-view-head">
          <h3 className="ex-view-title">D · Market model properties</h3>
          <p className="ex-view-sub">
            The fitted relation between each stock and the S&amp;P 500. β
            measures how strongly the stock moves with the market; the adjusted
            R² how much of its daily variation the market explains. The rest is
            the noise against which an announcement effect has to be detected.
            Responds to the normal-return model only.
          </p>
        </div>
        {model === "market-adjusted" ? (
          <p className="ex-verdict">
            Nothing is estimated: the model imposes α = 0 and β = 1.
          </p>
        ) : (
          <>
            <div className="ex-table-wrap">
              <table className="ex-table">
                <thead>
                  <tr>
                    <th scope="col">Parameter</th>
                    <th scope="col">Mean</th>
                    <th scope="col">Median</th>
                    <th scope="col">SD</th>
                    <th scope="col">Min</th>
                    <th scope="col">25%</th>
                    <th scope="col">75%</th>
                    <th scope="col">Max</th>
                  </tr>
                </thead>
                <tbody>
                  {modelData.summary.map((row) => {
                    const fmt = (v: number | null) => {
                      if (v === null) return "—";
                      if (row.stat === "alpha") return pct(v, 3);
                      if (row.stat === "sigma (daily)") return pct(v, 2);
                      return num(v, 2);
                    };
                    return (
                      <tr key={row.stat}>
                        <td className="is-key">
                          {row.stat === "adjusted R-squared"
                            ? "Adjusted R²"
                            : row.stat === "alpha"
                              ? "α (daily)"
                              : row.stat === "sigma (daily)"
                                ? "σ of abnormal return (daily)"
                                : row.stat}
                        </td>
                        <td>{fmt(row.mean)}</td>
                        <td>{fmt(row.median)}</td>
                        <td>{fmt(row.sd)}</td>
                        <td>{fmt(row.min)}</td>
                        <td>{fmt(row.q25)}</td>
                        <td>{fmt(row.q75)}</td>
                        <td>{fmt(row.max)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="ex-table-wrap">
              <table className="ex-table">
                <thead>
                  <tr>
                    <th scope="col">Deal</th>
                    <th scope="col">Acquirer</th>
                    <th scope="col">N estimation</th>
                    <th scope="col">α</th>
                    <th scope="col">β</th>
                    <th scope="col">t(β)</th>
                    <th scope="col">Adj. R²</th>
                  </tr>
                </thead>
                <tbody>
                  {modelData.perDeal.map((row) => {
                    const deal = dealsById.get(row.id);
                    return (
                      <tr key={row.id}>
                        <td className="is-key">{String(row.id).padStart(2, "0")}</td>
                        <td>{deal?.acquirer}</td>
                        <td>{row.n}</td>
                        <td>{pct(row.a, 3)}</td>
                        <td>{num(row.b, 2)}</td>
                        <td>{num(row.tb, 2)}</td>
                        <td>{num(row.r2, 2)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>

      {/* --- View E: one-deal walkthrough ------------------------------------- */}
      {walk && (
        <section className="ex-view" aria-label="One-deal walkthrough">
          <div className="ex-view-head">
            <h3 className="ex-view-title">E · One-deal walkthrough</h3>
            <p className="ex-view-sub">
              The whole calculation for one deal, from raw returns to its
              cumulative abnormal return.
            </p>
          </div>
          <div className="ex-deal-pick">
            {WALK_DEALS.map((d) => (
              <button
                key={d.id}
                type="button"
                className={`ex-preset ${walkDeal === d.id ? "is-active" : ""}`}
                onClick={() => setWalkDeal(d.id)}
              >
                {d.name}
              </button>
            ))}
            <span className="ex-one-liner">
              {WALK_DEALS.find((d) => d.id === walkDeal)?.note}. These three
              deals were recomputed by hand outside the script and matched it.
            </span>
          </div>
          <div className="ex-fact-row">
            <span>N estimation returns {walk.n}</span>
            {model !== "market-adjusted" ? (
              <>
                <span>α {pct(walk.a, 3)}</span>
                <span>β {num(walk.b, 2)}</span>
                <span>adj. R² {num(walk.r2, 2)}</span>
              </>
            ) : (
              <span>α = 0 and β = 1 imposed; the expected return is the S&amp;P 500 return.</span>
            )}
          </div>
          <ScatterChart walk={walk} />
          <div className="ex-chart-labels">
            <span>dots: estimation-window daily returns</span>
            <span>amber line: fitted model</span>
          </div>
          <div className="ex-table-wrap">
            <table className="ex-table">
              <thead>
                <tr>
                  <th scope="col">Event day</th>
                  <th scope="col">Date</th>
                  <th scope="col">Stock return</th>
                  <th scope="col">S&amp;P 500 return</th>
                  <th scope="col">Expected return</th>
                  <th scope="col">Abnormal return</th>
                  <th scope="col">Running CAR</th>
                </tr>
              </thead>
              <tbody>
                {(() => {
                  const rows: ReactNode[] = [];
                  let car = 0;
                  for (const d of walk.days) {
                    const day = d[0];
                    if (day < start || day > end) continue;
                    const ar = d[5];
                    if (typeof ar === "number") car += ar;
                    rows.push(
                      <tr key={day}>
                        <td className="is-key">{day === 0 ? "0" : day > 0 ? `+${day}` : String(day).replace("-", MINUS)}</td>
                        <td>{d[1]}</td>
                        <td>{pct(d[2])}</td>
                        <td>{pct(d[3])}</td>
                        <td>{pct(d[4])}</td>
                        <td className="is-strong">{pct(ar)}</td>
                        <td className="is-strong">{pct(car)}</td>
                      </tr>,
                    );
                  }
                  return rows;
                })()}
              </tbody>
            </table>
          </div>
          <p className="ex-one-liner">
            The table covers the selected event window; the running CAR starts
            at the window&apos;s first day.
          </p>
        </section>
      )}
      </div>
      </div>
    </div>
  );
}
