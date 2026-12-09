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
