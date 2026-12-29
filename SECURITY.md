# Security Policy

## Scope

This public edition contains a bounded public-source research tool and project/experiment templates. It is not a hosted service and does not accept credentials or private repository access.

## Reporting a vulnerability

Do not publish credentials, exploit details, personal information, or sensitive proof-of-concept material in a public issue.

Use GitHub's private vulnerability reporting feature for this repository if it is enabled. If it is not available, open a minimal issue asking the maintainer for a private reporting channel, without including exploit details.

## Data and network boundaries

- Network use is opt-in through explicit command-line flags.
- Queries must contain public or synthetic information only.
- Requests are restricted to the built-in public research providers.
- The tool does not require API keys or other credentials.
- Research run output is local and gitignored by default.
