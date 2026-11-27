import TaskPageLayout, { Kpi } from "../components/TaskPageLayout";
import Task1Explorer from "../components/Task1Explorer";
import { tasks } from "../data/site";
import { usePageTitle } from "../hooks";

export default function Task1() {
  const task = tasks[0];
  usePageTitle("01 · M&A Event Study");

  return (
    <TaskPageLayout
        task={task}
        kpis={
          <>
            <Kpi label="AAR [0]" value="−0.31%" sub="ANNOUNCEMENT DAY · N = 49" />
            <Kpi label="CAAR [−1, +1]" value="−0.99%" sub="3-DAY WINDOW · P = 0.292" />
            <Kpi label="CAAR [−2, +2]" value="−1.12%" sub="5-DAY WINDOW · P = 0.258" />
            <Kpi label="SAMPLE" value="49 / 50" sub="DEALS · ONE EXCLUDED (NO PRICES)" />
          </>
        }
        pager={{ next: { to: "/task-2", label: "02 · CEO Compensation" } }}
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
            Across the 49 usable announcements, average abnormal returns are
            negative on the announcement day and over both requested event
            windows: −0.31% on day 0, −0.99% over days −1 to +1 and −1.12% over
            days −2 to +2. None of the four tests the group committed to
            rejects a zero mean at the 5% level under the baseline
            specification, and the 95% confidence interval over days −1 to +1
            runs from −2.86% to +0.88%. The sample points toward a small
            negative announcement response, but it does not provide
            statistically significant evidence of an average effect: the
            evidence neither establishes value creation nor value destruction
            for acquirer shareholders.
          </p>
        </section>

        <section className="task-section">
          <h2 className="enter">The explorer</h2>
          <p className="task-paragraph enter">
            The three controls below change choices the report made before
            seeing any result: the event window, the normal-return model and
            the outlier rule. Every number is computed by the group&apos;s own
            analysis script with the report&apos;s method, so each setting that
            appears in a report table reproduces the report&apos;s numbers
            exactly.
          </p>
          <Task1Explorer />
        </section>
      </TaskPageLayout>
  );
}
