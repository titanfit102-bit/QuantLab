# Cost policy

Additional budget and real trading capital are both €0. No paid API, runner, server, or exchange
access. Public GitHub-hosted standard runners are eligible for free usage under
[GitHub billing documentation](https://docs.github.com/en/actions/concepts/billing-and-usage).
QuantLab uses Actions for bounded, repository-specific testing under
[GitHub's Actions terms](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features).
The baseline job uses a 15-minute timeout, one concurrency group and a seven-day result retention
window. It skips repositories marked private. Check account storage limits before increasing
artifact retention or volume. Stop on billing or access failures.

The baseline runs on relevant pushes and by manual dispatch. Its fixed window ages out of
Kraken's OHLC API. The weekly health workflow runs Mondays at 05:41 UTC and has a seven-minute
limit and one concurrency group. It tests the repository, builds small public artifacts and
checks the public quote endpoint. It never schedules a Docker research replay. The remaining
workflows run on relevant pushes and manual dispatch, with 5–18 minute job limits.
All retained artifacts expire after seven days. Scheduled runs may be delayed or disabled by
GitHub after inactivity. This repository provides no continuous availability guarantee.

Phase 11 schedules at most one research or confirmation attempt per week, Tuesdays at 06:26 UTC.
The first verification push can run three cycles once to demonstrate the engine. A four-minute
read-only check precedes the 12-minute bounded publication job. Completed historical experiments
are capped at the nine allocated test windows and interrupted or failed attempts can be retried
at most once. Built datasets stay in runner scratch, transferred via bounded range requests.
Reports persist in Git rather than a paid database. Discovery checks the frozen quarter only
after its period ends. A single shared concurrency group protects research and confirmation
from overlapping writes. Git pushes use fast-forward publication and fail on conflicts.

The Phase 02 workflow adds a Wednesday backup slot for the Tuesday autonomous schedule.
It limits new autonomous registrations to one per UTC week and preserves the two-attempt
budget. It uses the same standard public runner and 12-minute job limit. Only a failed job
with a recovery patch can retain that patch for up to seven days.

Phase 04 uses the same standard public runners and the existing GitHub Actions artifact and
notification facilities. It adds a read-only Thursday watchdog with a five-minute limit.
Small dashboard and weekly report bundles expire after seven days. No paid notification
integration is configured.
