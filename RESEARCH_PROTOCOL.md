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

## v1.0 operating instructions

The existing ChatGPT QuantLab Research Agent is a separate scheduled task. Its configuration
and recorded run history did not establish an unattended GitHub read-and-write connection for
this specific task at release. ChatGPT can use supported GitHub connections when available and
writes may require approval. Use the existing GitHub inbox to transfer a public proposal after
authorized review. Without a valid proposal in the inbox, the deterministic generator continues
on schedule. This release adds no paid integration or new automation.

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

For local verification use `python -m unittest discover -s tests -v`. To inspect the current
handoff without starting a research attempt, use
`python -m scripts.research_loop --workspace PATH` with a fresh output directory.
