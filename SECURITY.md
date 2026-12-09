# Security

Run research in spot simulation only. Do not configure exchange keys, authenticated broker
sessions, leverage, real orders, or live execution. Never invoke Freqtrade's default container
command. Every routine container invocation specifies a non-trading subcommand.

Do not commit credentials, private strategies, personal information or private results. Automated
public exports must originate from registered public strategies and the credential-free public config.
Workflow tokens are read-only with credential persistence disabled. Use digest-pinned images and
SHA-pinned actions. Keep untrusted pull request code outside the baseline workflow's triggers.

Use GitHub's private vulnerability reporting if enabled. Keep sensitive details out of public issues.

Paper ledger operations are local only. Public ticker reads are separate from recording simulated
positions. The opening path requires a pinned confirmatory report with an explicitly qualified
strategy and a separate, unexpired user approval for that specific opening. The checked-in approvals
map starts empty. Keep the SQLite ledger local and private. Workflow jobs test guards and arithmetic
in temporary fixtures rather than execute paper opens or closes.
