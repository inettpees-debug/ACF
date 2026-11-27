# The Corporate Decision Lab

A group submission website for **Advanced Corporate Finance** (Prof. Dr. Burcin Yurtoglu,
Master in Entrepreneurship, deadline December 21, 2026).

**Business decisions. Evidence. Responsibility.** — three assignment tasks on five pages:

| Route | Content | Status |
|---|---|---|
| `/` | Homepage: greeting, guide, task index, team | Team photos + LinkedIn live |
| `/task-1` | Event study report + interactive explorer (3 controls, views A–E) | **Complete** |
| `/task-2` | CEO compensation: key results, figures, downloads | **Complete** |
| `/task-3` | CSR essay (summary + DOCX download) and **The Boardroom** game | **Complete** |
| `/stata` | Module 04: analysis scripts & run logs (reproducibility appendix) | **Scripts + logs live** |

The site is a static single-page app: **Vite + React + TypeScript**, no backend,
no tracking, no external accounts. The player name in the game is kept in
memory for the session only.

---

## Design system: Neo-Swiss Financial Terminal

The whole site follows the supplied design rulebook:

- **Palette** — obsidian canvas `#0B0C0E`, surfaces `#121418`/`#1A1D24`,
  Swiss off-white editorial zones `#F4F3EF`, signal amber `#FF6B00`
  (≈10% of any view), semantic green/red/blue for status.
- **Type** — Anton (display, uppercase), Plus Jakarta Sans (body, 68ch prose),
  JetBrains Mono (labels, numerals with `tabular-nums`). Loaded via Google
  Fonts; the game additionally self-hosts Pixelify Sans from
  `public/game/fonts/`.
- **Structure** — 64px blurred sticky nav with `01 // … 04 //` pillar pills,
  bento KPI strips on task pages, halftone-free terminal panels, kinetic wave
  motif in the hero (SVG, no images), off-white "guide" editorial zone.
- Only the game (`/task-3#boardroom`) uses the pixel look, per the brief.
  Its palette is isolated in `src/game/game.css` (`--g-*` tokens).

Brand-mandated deviations from the internal taste-skill sheet (mono labels,
`01//` numbering, kickers, hairline dividers, nav blur, amber glow) are marked
in source with `taste-skill-ignore` comments.

---

## The Boardroom game

A short branching narrative built on the assignment's two mini-cases
(emissions commitment, factory closure), with three shareholder-governance
perspectives, 3 rounds per case, perspective-aware consequences, and endings
plus a firing rule (`ruleOnFiring` in `src/game/story.ts`).

- **Art**: the team's approved pack from `THE BOARDROOM` lives in
  `public/game/` (backgrounds, BYTE expression sprites, UI icons, briefcase
  FX sheet, endings). Renderer: `src/game/spriteArt.ts`; component:
  `src/game/Boardroom.tsx`.
- **Canvas**: 192×108 logical pixels (per the pack's `STYLE_RULES.md`),
  nearest-neighbour rendering, integer display scales only. Dialogue is
  instant (no typewriter), per the pack's style rules. Talk/blink cycles and
  the briefcase animation respect `prefers-reduced-motion`.
- **Open question**: `public/game/endings/ending_winner.png` says
  "NICE CFO" while the player acts as CEO — flagged "still open" in the
  pack's STYLE_RULES.md, so it is currently **not** displayed. The win path
  shows the ending title + dialogue instead. Say the word and it can be
  wired in (or re-labelled) in minutes.

---

## Running and building

```bash
npm install        # install dependencies
npm run dev        # development server (http://localhost:5173)
npm run build      # production build into dist/
npm run preview    # serve the production build locally
```

## Publishing (private, as agreed)

1. Push this folder to the private GitHub repo (`inettpees-debug/ACF`):
   ```bash
   git init
   git add .
   git commit -m "The Corporate Decision Lab"
   git branch -M main
   git remote add origin git@github.com:inettpees-debug/ACF.git
   git push -u origin main
   ```
2. In Netlify: **Add new site → Import an existing project → GitHub → ACF**.
   `netlify.toml` already sets the build command and publish directory.
3. To keep it private on Netlify, use **Site configuration → Access & privacy**
   (password protection requires a paid Netlify plan) — or keep the site
   undeployed and share preview URLs from your own machine until submission.

---

## Where the results come from (important)

- **Task 01** — every number on `/task-1` is computed by the group's own
  analysis script (`public/documents/task1-analysis.py`), written by Felix and
  handed over with a specification. A driver ran the script once, dumped its
  output for every allowed control combination into
  **`src/data/task1.json`**, and asserted every check value in the handover
  (tables 4–10, the AAR path, the per-deal spot checks) before the explorer
  was built on top of it. At the report's baseline and at every setting that
  appears in a report table, the site shows exactly the report's numbers.
- **Task 02** — key results are transcribed from the group's V5 report and
  verified against the analysis output (`results_v5/results.json`); the two
  figures are the report's own.
- **Task 03** — the essay's own summary paragraph, quoted verbatim; the
  DOCX download is the author's final version. The Boardroom uses only the
  assignment's figures.

## Data-license note before publishing

The Task 01 share prices come from CRSP via WRDS, licensed to the university.
The site itself contains only values derived by the group's script (abnormal
returns, test statistics), not the raw price files — but the handover warns
that even closely derived data may fall under the license. The GitHub repo is
private; if the Netlify site is made public, keep it access-restricted or
check with the professor first. The Moodle upload remains the authoritative
copy for course members.

## Where to add the remaining material

Everything still outstanding is a clearly marked placeholder on the site.
Nothing placeholder is presented as finished work.

### 1. Portraits for Henric and Felix (pending)

- Add `public/team/henric.jpg` / `felix.jpg` (4:5 crop) and set the `photo`
  field in **`src/data/site.ts`** → `teamMembers`. The three supplied
  portraits are already wired; the two missing slots render as "PORTRAIT
  PENDING".

### 2. Task 02 PDF (optional)

- If a PDF of the compensation report is supplied, add
  `public/documents/Task-02-CEO-Compensation.pdf` and set `pdf` in
  `documents["task-2"]`. DOCX stays as the alternative.

### 3. Essay PDF (optional)

- If a PDF version of the CSR essay is supplied, add
  `public/documents/Task-03-CSR-Essay.pdf` and set `pdf` in
  `documents["task-3"]`. DOCX stays as the alternative.

### 4. If the merged Task 1 report changes a number

- Re-run the driver described above (it re-verifies every handover check
  value) and re-dump `src/data/task1.json`. The explorer reads only that
  file, so every view updates; if a window or outlier variant is added,
  extend the grid loop in the driver.

### 5. Game dialogue and branches

All narrative lives in **`src/game/story.ts`** as structured data: rounds,
choices (`setFlags` + `consequence` lines), endings (`condition` + `lines`),
perspective reactions, and the firing rules in `ruleOnFiring`. Edit the data —
not the component — to change dialogue, add choices, or retune endings.
Types are in `src/game/types.ts`.

---

## Design and implementation notes

- The rulebook targets Next.js/Tailwind; this project keeps the
  Vite + React + TypeScript stack from the original brief and implements the
  rulebook via its CSS variables and type scale directly
  (`src/styles/tokens.css`). No new runtime dependencies were added.
- All academic content comes from the professor's assignment sheet and the
  group's final essay. No figures, results, or references are invented;
  pending material is labeled as pending.
- The essay page shows only the paper's own summary paragraph (from its
  introduction) plus the download — per the team's decision the full text is
  not reproduced on the site.
- Accessibility: semantic HTML, keyboard-operable game controls, visible
  focus states, `prefers-reduced-motion` fallbacks everywhere, dialogue
  announced via `aria-live`.

## Still missing from the team (checklist)

- [ ] Portraits for Henric Areschoug and Felix Dimmerling (4:5 crop)
- [ ] Confirmation that the LinkedIn URLs are mapped to the right people
      (the list gave five URLs unlabelled; the current mapping is by
      name-slug match and needs a once-over)
- [ ] Confirmation that Felix's Task 1 report is the group's final merged
      version (the handover said the merge was not yet agreed)
- [ ] Optional: PDF exports of the Task 02 report and the CSR essay
