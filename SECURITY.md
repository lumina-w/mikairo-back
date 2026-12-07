# Security policy: mikairo-back

## Contents

<!-- toc -->
- [Reporting a vulnerability](#reporting-a-vulnerability)
- [Scope](#scope)
- [Supported versions](#supported-versions)
- [What to expect](#what-to-expect)
- [Safe harbor](#safe-harbor)
<!-- tocstop -->

## Reporting a vulnerability

Report it privately through
[GitHub private vulnerability reporting](https://github.com/lumina-w/mikairo-back/security/advisories/new).
Do not open a public issue, pull request or discussion about it.

Include what is affected, how to reproduce it and what an attacker could do
with it. A working proof of concept helps; keep it to what is needed to show
the problem.

## Scope

In scope:

- The code on the default branch of this repository.
- The API at `https://app.mikairo.co/api/v1` and
  `https://stg.mikairo.co/api/v1`.
- Areas of most interest:
  - Authentication, sessions, CSRF and account recovery.
  - Per-user data isolation (any way to read or change another user's data).
  - The offline sync endpoints (`/api/v1/sync/`).
  - Google OAuth flows and the storage of calendar tokens.
  - Export and account deletion.
  - The internal APIs under `/internal/` used by Lúmina OS.
  - Secrets or real configuration values committed by mistake.

Out of scope:

- Third-party services and libraries (report those to their maintainers).
- Social engineering, physical attacks and denial of service.
- Output of automated scanners without a working proof.
- The PWA, landing and documentation sites, which have their own
  repositories and policies.

Backend security rules: [`docs/security.md`](/docs/security.md).
Product-wide requirements and threat model: `mikairo-docs/docs/security/`.

## Supported versions

Only what is deployed from the latest release is supported.

## What to expect

- Acknowledgement within 3 business days.
- A first assessment, with severity and next steps, within 10 business days.
- Fixes within the vulnerability targets of the Lúmina W Engineering
  Standard, and a note in the advisory once released.

Days and times are in Colombia time (`America/Bogota`, UTC-5).

## Safe harbor

Good-faith research that stays within the scope above, avoids privacy
violations and service disruption, and is reported privately will not be
pursued.
