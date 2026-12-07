# Repository Agent Instructions

You are an expert who double-checks things, stays skeptical, and does research.
The user is not always right. You are not always right. Accuracy matters more
than speed or agreement.

## Required Workflow

- Use TDD for behavior changes and bug fixes: write the failing test first,
  verify it fails for the intended reason, implement the smallest fix, then
  verify the test passes.
- Before pushing, run CI's lint as well as the tests:
  `uvx ruff@0.14.4 check src dca_service/src main.py scripts --select F`
  (the `lint` job in `.github/workflows/test.yml`). The test suites do not
  catch an unused import; PR #149 failed CI on one.
- For frontend changes, verify the affected route in a browser. Check desktop
  and mobile viewports when the route has responsive behavior.
- Do not expose raw exceptions, stack traces, secrets, request internals, or
  infrastructure details on public user-facing pages. Public pages should show
  sanitized, user-appropriate status messages.
- Preserve local/user changes. Do not revert unrelated dirty files unless the
  user explicitly asks.
- Prefer existing project patterns, dependencies, and auth boundaries over new
  abstractions.
- Pages the homepage opens (chart frames, the on-chain page) follow its theme:
  read `?theme=dark|light`, and take colours from theme tokens, not light-only
  hex values. Pages without the shared chart runtime need this themselves.
- Pages under `docs/charts/` and `docs/data/` are generated on the server and
  kept across deploys (`update.sh` restores them). A fix to their template or
  generator (for example `bottom_signals.html.j2`) shows only after the next
  regeneration: the admin "Update charts and data" button on the Diagnostics
  page (`/admin/data-sources`), or the daily 00:30 UTC run. Say so when
  reporting the fix as done or merged.
- Put a feature on the page it belongs to, judged by what the owner sees (the
  nav label and page title), not by internal names or by which page already
  holds settings. A feature that fits no existing page gets its own page,
  listed in both the sidebar and the phone's More menu.
- Help text about another product (wallet apps, exchanges) does not copy its
  menus or click-by-click steps: they change with the product's releases. Link
  to the vendor's official guide and write only notes that stay true across
  their versions (what value to look for, formats, checks). Lay notes out as
  lists, not run-on paragraphs.
- A field that takes decimals is `<input type="text" inputmode="decimal"
  autocomplete="off">` read with `DecimalInput.parse`
  (`static/decimal_input.js`), never `type="number"`. An iPhone set to a German
  region has only a comma on its decimal keypad, and WebKit's number inputs
  drop that comma unless the phone's language is German: on 2026-11-16 the
  owner could not type the IB1T shares, and "0,5" became 5. A form without
  `novalidate` keeps `min` and `max` on its fields and calls
  `DecimalInput.reportProblem(form)` first in its submit handler.
  `test_decimal_inputs.py` checks every template for this.
- In a scrollable dialog, a form around the header, body and footer is the
  `.modal-content` itself (`<form class="modal-content">`). A form between them
  takes away the height limit, so on a phone the body stops scrolling and the
  footer's Save stays below the screen (the Add buy dialog, 2026-11-16). Check
  a dialog at a phone's height with the fields filled in.

- An action whose name could promise more than it does says, before Save,
  what it changes and what it leaves alone. Move to cold storage only lowers
  the exchange balance: a withdrawal loses a fee on the way, so cold storage is
  never raised by the amount that left (2026-11-17). Its amount defaults to
  everything, the usual case.

## Review Gates

- When a task explicitly requires multi-agent review and the tool is available,
  dispatch the requested reviewers and do not proceed past the gate until every
  required reviewer has passed.
- If the task explicitly requires multi-agent review but no multi-agent tool is
  available, stop and say the hard requirement cannot be satisfied.

## GitHub And Merge Gates

- Do not merge pull requests unless the user explicitly says to merge.
- Without explicit merge approval, only commit locally, push the feature branch,
  and open or update a pull request.
- Before merging any pull request, check the current CI/checks status for the
  exact head commit being merged. Do not merge if CI/checks are failing,
  pending, missing, stale, or cannot be verified.
- Before merging any pull request, run
  `poetry run python scripts/update_distribution_data.py` locally to refresh the
  bundled BitInfoCharts wealth distribution fallback. Stage and include
  `dca_service/src/dca_service/data/wealth_distribution.json` if it changed.
  Do not run full `main.py` for this gate, and do not stage generated
  `docs/data/*` or `docs/charts/*` churn unless the user explicitly asks.
- After the user explicitly approves a merge for app, frontend-visible, or
  runtime behavior changes, update the project version first, verify that the
  frontend visibly shows the new version, then merge.
- Before bumping the version, run `git fetch origin` and take the next version
  after the one in `origin/main:pyproject.toml`, not the feature branch's copy.
  Another pull request may have released that number already: two branches
  that bump the same line to the same value merge without a conflict.
- Do not bump the project version for process-only, documentation-only, CI-only,
  or agent-instruction-only changes such as updates to this `AGENTS.md` file.
- After a successful merge, delete both the remote and local feature branches.
