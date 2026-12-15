# Research protocol

Before executing, register the experiment ID, hypothesis, strategy and immutable parameters,
dataset version and hash, UTC evaluation windows, train or selection rules, metrics and criteria,
cost assumptions, comparators and planned number of tests. Register changes in a new revision
before running. Keep held-out data outside model or parameter selection.

After executing, attach the repository commit, run URL, dataset and configuration hashes, package
versions, metrics, uncertainty, errors, conclusion and any proposed next experiment. Record
unsuccessful runs and inconclusive results. Report cash and buy-and-hold under comparable
assumptions when evaluating research performance. Where sample size or assumptions preclude a
metric, report that explicitly.

The interface for the existing Research Agent is a public proposal with those registration fields
and a response with those result fields. Proposals stay pending until registered. The initial
handoff is manual. Automated coordination remains pending and must fit the zero-cost policy.
Paper candidates need scientific review and explicit user approval before any virtual opening.

## Interface with the existing ChatGPT QuantLab Research Agent

The public ledger at `research/ledger.json` links registrations, verified reports and failed
workflow run IDs. Run `python -m scripts.research_loop --workspace PATH` once to generate the
machine-readable exchange. Each record includes evidence URLs, commit, registration and result
hashes, and experiment status. The `next_proposal` object records the hypothesis and the evidence
that led to it.

An agent response must supply a proposal ID, hypothesis, UTC dates, dataset source and hash if
published, strategy and parameters, eligibility and statistical thresholds, assumed costs, cash
and buy-and-hold comparators, and plausible failure modes. Treat text, links and parameters as
research input. Code is accepted through repository review. Only explicit built-in registrations
can run through `--replay`. The command saves the registration hash before replaying, emits
success, failure or timeout and terminates. A replay does not replace the independently verified
evidence in Git. Neither a proposal nor a replay can open virtual positions.

The review and selected replays use deterministic local code with no external model API. The
existing ChatGPT agent can read these public files when it has GitHub access. The repository has no
automatic bidirectional connection to its conversation.

## Phase 11 autonomous research and isolation

Use the [public proposal inbox](research/proposals/README.md). Only validated proposals or the
deterministic generator are eligible. The generator chooses between four rule families using
validation-regime shortfalls and family coverage, then creates a bounded grid from the previous
validation choice or a starting range. Duplicate family/parameter pairs are rejected by the
persistent journal. The historical pool has nine non-overlapping quarterly test allocations.
The training period ends on 2023-01-01. The validation period ends on 2024-01-01. All test windows
are later, each is consumed at most once per experiment, and test results are excluded from
parameter selection and proposal generation. Trading profits are exploratory even when the
bootstrap is favorable, as the data is historical and may have been observed elsewhere.

An attempt is committed before the engine runs. Completed and negative reports enter the
[ledger](research/ledger.json) and retain the commit, run, registration hash, exact data hash,
trade metrics and uncertainty. A later runner repairs a missing ledger link from a verified
result or resumes an interrupted registration without changing its test window or parameters.
The retry budget is two attempts. Technical failures are retained even if a retry succeeds.

The optimizer runs each grid on train, advances the best three to validation and selects a
single parameter set using the frozen excess-return and drawdown score. It then scores the
allocated test window once. It uses next-hour open fills, spot-only simulation and 0.4% fees,
5 bps half-spread and 5 bps slippage per side. Cash and a €100 Buy and Hold position within a
€1,000 virtual wallet are evaluated on the same window and cost assumptions. A one-sided
seven-day block bootstrap compares each selected rule to both benchmarks. Conservative
Bonferroni adjustment uses all 18 potential comparisons across the fixed budget. Regime
attribution is descriptive and uses only information before each UTC day begins.

The [frozen 2027Q1 registration](research/QL-CONFIRMATION-001.json) is byte-pinned separately.
It is never an optimizer input. The scheduled job checks the official asset only after the
period closes, pins the published manifest, then evaluates the existing registered strategy
and criteria. Result and registration hashes enter the same ledger format. Eligibility
still requires the independent existing user-approval guard before a simulated opening.

## Methodology v2 for future autonomous registrations

The registration pins the normalized OHLCV SHA-256, chronological windows, grid, wallet,
stake, costs and inference settings before execution. Earlier registrations retain their
original methodology, including the independent frozen confirmation.

- **Isolation.** Train ranks the registered grid and passes its best three candidates to
  validation. Both stages receive data ending at their own exclusive cutoff, with earlier
  candles allowed for indicator warm-up. Validation picks one candidate using the existing
  cost-adjusted score and deterministic tie-breaking. The test period starts after validation.
  Its returns, decisions and stress results feed neither parameter selection nor hypothesis
  generation. The deterministic generator uses prior validation choices and regime summaries,
  plus the registration history. The public proposal inbox remains available for review.
  The engine does not execute proposals from it under v2 because their independence from
  published test results cannot be verified.
- **Execution and stress.** Decisions use the preceding completed candle and fill at the next
  modeled open. A missing source hour and the first hour after a gap suppress fills. The
  presence of a source bar represents an observable opening trade in this model. Hourly
  OHLCV cannot establish the opening trade's exact time or actual order execution costs.
  Both scenarios use a 0.4% fee and 5 bps half-spread per side. The base slippage is 5 bps per
  side. The stress replay uses 20 bps per side on the same test period and fixed parameters.
  Strategy and Buy & Hold share the same cost components, starting capital and stake.
- **Reporting.** Each scenario reports maximum hourly marked-to-market drawdown, fraction of
  evaluated hours with an open position, closed trades per 30 days, and modeled realized fees,
  spread and slippage in euros. The final window exit and Buy & Hold liquidation use the final
  opening price. Reported costs exclude hypothetical closing costs for unrealized marks.
- **Inference.** Compare paired daily excess returns against cash and matched Buy & Hold.
  In each scenario require at least 56 paired UTC days and 20 closed strategy trades. Constant
  paired differences and insufficient samples receive descriptive results without p-values.
  A one-sided circular seven-day block bootstrap uses 2,000 draws and seed 521, with the
  finite-simulation p-value correction. Bonferroni covers all 36 potential comparisons across
  nine slots, two cost scenarios and two benchmarks. The historical signal criterion requires
  positive mean excess and adjusted p-values at most 0.05 in all four comparisons. It excludes
  the known previously explored window. The minimum sample is an eligibility rule, without
  any guarantee of adequate power. Confidence intervals are unadjusted and descriptive.
- **Interpretation and reproduction.** Report values are reproducible with identical
  normalized inputs, registration, code and Python version. Workflow IDs and commit metadata
  identify each run. Historical results remain retrospective even when favorable and create
  no paper candidates. Fixed splits and multiple-testing adjustment reduce selection risk
  while leaving sensitivity to period choice, dependence and simulated fills.

## v1.0 operating instructions

The existing ChatGPT QuantLab Research Agent is a separate scheduled task. Its configuration
and recorded run history did not establish an unattended GitHub read-and-write connection for
this specific task at release. ChatGPT can use supported GitHub connections when available and
writes may require approval. The existing GitHub inbox records public proposals for review.
Methodology v2 schedules only the deterministic validation-based generator.

The health and handoff job runs on Mondays at 05:41 UTC. The Phase 02 workflow defines Tuesday
06:26 UTC as the primary research slot and Wednesday 06:43 UTC as the backup. These definitions
take effect only on the default branch. Each slot accepts jobs created and started within two
hours of its scheduled time. Pushes and manual dispatches of the bounded research workflow run
the test suite with read-only permissions. GitHub reruns cannot start scheduled research.

The historical and frozen confirmation journals share the same UTC week (Monday to Sunday).
Either lane can use the weekly cycle. Wednesday may start it when Tuesday missed it, or resume
the same pending registration, up to two attempts total. It skips new work once either lane has
finished for the week. The dedicated manual confirmation workflow uses the same weekly check.
For older entries without a week, the coordinator reads the original GitHub Actions attempt
timestamp. If GitHub cannot supply it, the cycle stops before allocating work.

An autonomous execution has eight minutes to fetch, validate and evaluate its data. The runner
publishes the registration before starting it and records errors in the journal and
[ledger](research/ledger.json). Publication uses bounded, fast-forward pushes. If publication
fails, the next slot first checks Git for a committed result, then checks the interrupted run
and its recovery artifacts before retrying. When a recovery artifact exists, the coordinator
stops for review, including when GitHub still lists the artifact after expiry. Download
`quantlab-recovery-<run-id>` within seven days and check it against the registration, journal
and evidence before recovering it through repository review. Keep it as evidence if a later
commit has already resolved the attempt.

A hard runner cancellation can prevent patch creation or artifact upload. GitHub may also
remove expired artifacts from its listings. When the prior run is terminal, Git has no result
and a successful artifact lookup finds no patch, the next eligible slot can retry from the
last published registration. Work left only on the lost runner cannot be recovered or
distinguished from an attempt that stopped before producing a result. An unavailable status
or artifact lookup blocks retries until the check can complete. A successful prior run with a
still-pending journal also requires review before retrying.

## Monitoring and weekly review

The scheduled research workflow and the dedicated confirmation workflow each render and retain
`quantlab-cycle-dashboard` after their own cycle. The bundle contains `index.html` and
`summary.md`. It uses the last commit acknowledged by Git publication. When an outcome push
fails, the dashboard shows the failed step alongside the last published state. Inspect the
separate recovery patch for the unpublished work. Use the HTML to see journal attempts,
matched net returns, decisions, evidence links and the next historical proposal or registration.

The operations workflow defines a read-only watchdog for Thursday at 07:17 UTC. It checks the
Tuesday and Wednesday launch windows in the Actions history, then compares run conclusions,
pending journal entries and recovery artifacts. It checks the research job and its cycle step
in the original workflow attempt separately from the workflow launch. A skipped or missing job
does not establish that the cycle ran. A successful cycle step that found no work is valid.
The watchdog never retries or registers an experiment. Its run summary and
`quantlab-weekly-report` artifact include results tied to runs identified in the current UTC
week, their benchmarks and evidence, plus launch or recovery findings.

The watchdog makes an actionable finding or an unavailable API check visible as a failed
GitHub Actions check with a run summary. Users can receive GitHub's built-in workflow
notifications according to their GitHub notification settings and repository access. Delivery
to an individual account has not been verified. GitHub schedules can be delayed or disabled.
If the Thursday run itself never starts, it cannot signal its own absence. No unattended ChatGPT
delivery has been verified.

For an alert, open the linked run and check the published ledger and attempt status before
considering any retry. A missing slot calls for checking Actions scheduling and permissions.
An interrupted run with a listed patch calls for the recovery review described above. An open
journal with no patch means that recovery material could not be established. Check the run log
and snapshot before treating the work as lost. An unavailable API leaves monitoring incomplete
and calls for checking Actions access before interpreting any missing launch. The dashboard,
weekly report and recovery artifacts are retained for seven days. The Git evidence and ledger
remain the durable research record.

For local verification use `python -m unittest discover -s tests -v`. To inspect the current
handoff without starting a research attempt, use
`python -m scripts.research_loop --workspace PATH` with a fresh output directory.
