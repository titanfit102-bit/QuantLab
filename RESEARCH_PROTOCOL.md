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
