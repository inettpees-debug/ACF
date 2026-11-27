import TaskPageLayout, { Kpi } from "../components/TaskPageLayout";
import { tasks } from "../data/site";
import { usePageTitle } from "../hooks";

/* Key results, transcribed from the group's report (Task_2_CEO_Compensation_V5)
   and verified against the analysis output (results_v5/results.json). */

const partA = [
  { spec: "Pooled OLS, raw data", beta: "0.049", gamma: "0.350", n: "19,727" },
  { spec: "Pooled OLS, winsorized 1/99", beta: "0.826", gamma: "0.358", n: "19,727" },
  { spec: "Median regression (bootstrap)", beta: "0.043", gamma: "—", n: "19,727" },
  { spec: "Firm fixed effects, winsorized", beta: "0.64", gamma: "0.34", n: "19,591" },
];

export default function Task2() {
  const task = tasks[1];
  usePageTitle("02 · CEO Compensation");

  return (
    <TaskPageLayout
      task={task}
      kpis={
        <>
          <Kpi
            label="SAMPLE"
            value="19,938"
            sub="FIRM-YEARS · 2,600 FIRMS · 2000–2010"
          />
          <Kpi
            label="SIZE ELASTICITY"
            value="0.350"
            sub="+10% ASSETS ≈ +3.4% TOTAL PAY"
          />
          <Kpi
            label="PAY SENSITIVITY"
            value="$0.053"
            sub="PER $1,000 MARKET VALUE · $0.152 WINSORIZED"
          />
          <Kpi
            label="SALARY + BONUS"
            value="$0.017"
            sub="PER $1,000 · JENSEN–MURPHY (1990): $0.0135"
          />
        </>
      }
      pager={{
        prev: { to: "/task-1", label: "01 · M&A Event Study" },
        next: { to: "/task-3", label: "03 · CSR & Governance" },
      }}
    >
      <section className="task-section" id="assignment">
        <h2 className="enter">The assignment</h2>
        {task.brief.map((p, i) => (
          <p key={i} className="task-paragraph enter">
            {p}
          </p>
        ))}
      </section>

      <section className="task-section">
        <h2 className="enter">The result in one paragraph</h2>
        <p className="task-paragraph enter">
          Bigger firms pay their CEOs more, and no other result in the analysis
          is as clear or as stable: a 10% larger asset base goes with about 3.4%
          higher total compensation (elasticity 0.350), and this number barely
          moves in any specification. Profitability also raises pay, but how
          much depends almost entirely on a handful of firms with tiny asset
          bases: its coefficient is 0.049 in the raw data and 0.826 once all
          variables are winsorized at the 1st and 99th percentiles, and the
          winsorized number is the one the group trusts more. For a CEO who
          stays in office, pay rises by about 5.3 cents for every $1,000 of
          additional market value (15.2 cents after winsorizing), most of it
          through equity grants. The analysis finds no robust gender difference
          in either relationship; the one significant contrast rests on a
          single observation.
        </p>
      </section>

      <section className="task-section">
        <h2 className="enter">Key results by part of the assignment</h2>
        <div className="ex-table-wrap enter">
          <table className="ex-table">
            <thead>
              <tr>
                <th scope="col">Part</th>
                <th scope="col">Question</th>
                <th scope="col">Result</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="is-key">(a)</td>
                <td>Profitability and size in the pay-level equation</td>
                <td className="is-strong">
                  Both positive and significant; size estimated far more
                  precisely and far more robustly
                </td>
              </tr>
              <tr>
                <td className="is-key">(b)</td>
                <td>Pay sensitivity to shareholder value</td>
                <td className="is-strong">
                  $0.053 per $1,000 of market value ($0.152 winsorized);
                  salary plus bonus alone moves by $0.017
                </td>
              </tr>
              <tr>
                <td className="is-key">(c)</td>
                <td>Male versus female CEOs</td>
                <td className="is-strong">
                  No robust gender difference; the one significant contrast
                  rests on a single observation
                </td>
              </tr>
              <tr>
                <td className="is-key">(d)</td>
                <td>Omitted variables and a transformation</td>
                <td className="is-strong">
                  Firm fixed effects leave the size elasticity at 0.34 and
                  lower the winsorized profitability effect to 0.64
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="task-section">
        <h2 className="enter">The pay-level equation across specifications</h2>
        <div className="ex-table-wrap enter">
          <table className="ex-table">
            <thead>
              <tr>
                <th scope="col">Specification</th>
                <th scope="col">β (profitability)</th>
                <th scope="col">γ (size elasticity)</th>
                <th scope="col">N</th>
              </tr>
            </thead>
            <tbody>
              {partA.map((row) => (
                <tr key={row.spec}>
                  <td className="is-key">{row.spec}</td>
                  <td className="is-strong">{row.beta}</td>
                  <td className="is-accent">{row.gamma}</td>
                  <td>{row.n}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="task-paragraph enter">
          The dependent variable is log total compensation (ln tdc1). The size
          elasticity is the one number that stays put across every
          specification; the profitability coefficient is the one that does
          not, which is why the report discusses outlier treatment before
          interpreting it.
        </p>
      </section>

      <section className="task-section">
        <h2 className="enter">Figures from the report</h2>
        <div className="stage-grid enter">
          <div className="stage-main">
            <figure className="report-figure">
              <img
                src="/figures/task2-pay-vs-size.png"
                alt="Scatter of log compensation against firm size with the fitted pay-size relationship"
                loading="lazy"
              />
              <figcaption>
                Pay and firm size. Reproduced from the group&apos;s report
                (Figure 1).
              </figcaption>
            </figure>
          </div>
          <div className="stage-main">
            <figure className="report-figure">
              <img
                src="/figures/task2-sensitivity.png"
                alt="Sensitivity of the estimated relationships to winsorizing and estimator choice"
                loading="lazy"
              />
              <figcaption>
                Sensitivity of the estimates. Reproduced from the group&apos;s
                report (Figure 2).
              </figcaption>
            </figure>
          </div>
        </div>
      </section>
    </TaskPageLayout>
  );
}
