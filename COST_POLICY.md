# Cost policy

Additional budget and real trading capital are both €0. No paid API, runner, server, or exchange
access. Public GitHub-hosted standard runners are eligible for free usage under
[GitHub billing documentation](https://docs.github.com/en/actions/concepts/billing-and-usage).
QuantLab uses Actions for bounded, repository-specific testing under
[GitHub's Actions terms](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features).
The baseline job uses a 15-minute timeout, one concurrency group and a seven-day result retention
window. It skips repositories marked private. Check account storage limits before increasing
artifact retention or volume. Stop on billing or access failures.

The baseline runs on relevant pushes and by manual dispatch. Periodic jobs are pending.
A fixed OHLC smoke test loses coverage as Kraken's rolling window advances and should not run
indefinitely on a timer.
