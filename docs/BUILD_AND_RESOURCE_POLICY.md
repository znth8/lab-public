# Build and Resource Policy

The public edition is designed to be usable without paid services or third-party Python packages.

## Default limits

- Standard-library Python only for the included research engine.
- No paid API, paid fallback, billing activation, subscription, or hosted GPU requirement.
- Research network use requires explicit flags and public/synthetic query data.
- Provider requests are sequential, rate-limited, and bounded.
- Local output is gitignored and is not committed automatically.

## Development sequence

1. Audit and reuse the existing implementation.
2. Complete code, documentation, and templates.
3. Run offline validation and unit tests.
4. Review the full change set and dependencies.
5. Run one consolidated CI validation for the completed change.

## Status discipline

Use DONE, PARTIAL, BLOCKED, and NOT TESTED accurately. Record exact commit, toolchain, commands, results, and limitations. A passing unit-test suite does not establish scientific correctness or production readiness.

## Safety

Do not add credentials, unreviewed network access, automatic retries, paid providers, background crawling, or publication automation without a separate review and explicit approval.
