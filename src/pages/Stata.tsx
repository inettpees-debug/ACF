import { useState } from "react";
import { Link } from "react-router-dom";
import { stataAssignmentSnippet, stataModule } from "../data/site";
import { Breadcrumbs } from "../components/TaskNav";
import { usePageTitle, useReveal } from "../hooks";

/* Real files supplied by the group; the professor's course data files are
   intentionally not redistributed with the site. */
const CODE_FILES = [
  {
    file: "task1-analysis.py",
    href: "/documents/task1-analysis.py",
    desc: "The event-study analysis script. It computes every number in the Task 01 report: data audit, per-deal market models, the four tests, and both sensitivity grids.",
  },
  {
    file: "task1-run-log.txt",
    href: "/documents/task1-run-log.txt",
    desc: "The full run log: input hashes, the audit, every deal's regression output, all tests and both sensitivity tables.",
  },
  {
    file: "task2-analysis.py",
    href: "/documents/task2-analysis.py",
    desc: "The compensation analysis script (V5): variable construction, sample decisions, all parts (a) to (d) and the robustness checks.",
  },
  {
    file: "task2-run-log.txt",
    href: "/documents/task2-run-log.txt",
    desc: "The run log of the compensation analysis.",
  },
];

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="copy-btn"
      onClick={() => {
        navigator.clipboard?.writeText(text).then(() => {
          setDone(true);
          window.setTimeout(() => setDone(false), 1600);
        });
      }}
    >
      {done ? "COPIED" : "COPY STATA CODE"}
    </button>
  );
}

export default function Stata() {
  const reveal = useReveal<HTMLDivElement>();
  usePageTitle("04 · Code & Run Logs");

  return (
    <div ref={reveal} className="task-page status-complete">
      <header className="task-header page-pad">
        <Breadcrumbs current="Module 04" />
        <div className="task-header-grid">
          <div className="task-header-main">
            <p className={"task-kicker mono enter is-in" /* taste-skill-ignore: rulebook kicker spec */}>
              Module 04 · Reproducibility appendix
            </p>
            <h1 className="task-title enter">Code &amp; run logs</h1>
            <p className="task-question enter">{stataModule.question}</p>
          </div>
          <div className="task-header-side enter">
            <p className="status-line">
              <span className="is-live">● {stataModule.statusLabel}</span>
            </p>
            <p className="meta">
              The professor encourages maximum clarity about how reported
              results are generated. Both analyses run on the professor&apos;s
              own course files; the data files themselves are not redistributed
              here.
            </p>
          </div>
        </div>
      </header>

      <div className="task-body page-pad">
        <section className="task-section">
          <h2 className="enter">The analysis scripts and their run logs</h2>
          <p className="task-paragraph enter">
            The group&apos;s analyses are Python scripts (pandas, statsmodels),
            run against the professor&apos;s supplied data files. Task 01 reads
            the acquisitions and share-price workbooks; Task 02 reads the
            Stata-format compensation file (execomp.dta) directly. Every number
            reported on this site comes from these scripts; the Task 01
            explorer is driven by their own computed output.
          </p>
          <div className="code-files enter">
            {CODE_FILES.map((f) => (
              <a
                key={f.file}
                className="code-file"
                href={f.href}
                download
              >
                <span className="mono code-file-name">{f.file}</span>
                <span className="code-file-desc">{f.desc}</span>
                <span className="mono code-file-cta">Download</span>
              </a>
            ))}
          </div>
          <p className="task-paragraph enter">
            A note on data: the share prices in Task 01 come from CRSP via
            WRDS, licensed to the university, so the raw price files stay off
            this site and the Moodle upload remains the authoritative copy for
            course members.
          </p>
        </section>

        <section className="task-section">
          <h2 className="enter">Variable construction, as assigned</h2>
          <p className="task-paragraph enter">
            Quoted from the professor&apos;s Task 2 instructions, so the
            transformations are inspectable next to the group&apos;s code:
          </p>
          <div className="code-block enter">
            <div className="code-block-head">
              <p className="code-block-title">assignment_variables.do</p>
              <CopyButton text={stataAssignmentSnippet} />
            </div>
            <pre>
              <code>{stataAssignmentSnippet}</code>
            </pre>
          </div>
          <p className="task-paragraph enter">
            The course data arrives in Stata format, and the professor&apos;s
            snippet is Stata; the group implemented the same transformations in
            Python (task2-analysis.py above), keeping the variable definitions
            exactly as assigned.
          </p>
        </section>

        <section className="task-section">
          <h2 className="enter">Where each number comes from</h2>
          <div className="ex-table-wrap enter">
            <table className="ex-table">
              <thead>
                <tr>
                  <th scope="col">Module</th>
                  <th scope="col">Figures on this site</th>
                  <th scope="col">Produced by</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td className="is-key">01 · Event study</td>
                  <td>
                    KPI strip, the explorer&apos;s full grid, views A to E
                  </td>
                  <td className="is-strong">
                    task1-analysis.py, run once; output dumped per control
                    setting
                  </td>
                </tr>
                <tr>
                  <td className="is-key">02 · CEO compensation</td>
                  <td>KPI strip, key results, both figures</td>
                  <td className="is-strong">
                    task2-analysis.py (V5) and the report&apos;s own figures
                  </td>
                </tr>
                <tr>
                  <td className="is-key">03 · CSR essay</td>
                  <td>Summary paragraph, verdicts, The Boardroom</td>
                  <td className="is-strong">
                    The essay itself; no computation involved
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <div className="task-foot page-pad">
        <div className="enter">
          <div className="pager-link">
            <span className="pager-dir">Next</span>
            <span className="pager-title">
              <Link to="/">Back to the overview</Link>
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
