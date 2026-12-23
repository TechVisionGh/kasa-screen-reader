# Code signing policy

Kasa Screen Reader's Windows installers are built from this public repository by GitHub Actions
(`.github/workflows/ci.yml`) on GitHub's own Windows machines. No installer is built or signed on a personal
computer.

## Status

Kasa Screen Reader is applying to the [SignPath Foundation](https://signpath.org/) open-source programme. Once
the application is approved, every release installer will carry this signature:

> Free code signing provided by [SignPath.io](https://signpath.io/), certificate by
> [SignPath Foundation](https://signpath.org/).

Until then the installers are not signed, and Windows SmartScreen may say it cannot confirm the publisher. Check
the SHA-256 checksum instead (see [INSTALL.md](INSTALL.md)).

## What is signed

- `KasaSetup-<version>-x64.exe`, the installer for 64-bit Windows 10 and 11
- `KasaSetup-<version>-x86.exe`, the installer for 32-bit Windows 10

Only files built from this repository are signed with the project's certificate. Third-party components are
never signed as Kasa's own code. The optional downloads (voices, vision pack, media tools) come from their
original publishers and are checked against fixed SHA-256 fingerprints.

## Team roles

| Role | Who |
| --- | --- |
| Committers and reviewers | Members of the [TechVisionGh](https://github.com/TechVisionGh) organisation with write access |
| Approvers | Benjamin Ofori ([@TechVisionGh](https://github.com/TechVisionGh)), Tech Vision GH Digital Solutions |

Every change reaches `main` through a pull request, and the automated tests must pass before it is merged. Each
signing request is approved by hand by an approver. All team members use multi-factor authentication on GitHub
and SignPath.

## Privacy policy

This program will not transfer any information to other networked systems unless specifically requested by the
user or the person installing or operating it, with these exceptions, all described in [PRIVACY.md](PRIVACY.md):

- **Update check (on by default, can be turned off):** Kasa downloads a small version file from GitHub to see
  whether a newer Kasa exists. Nothing about you or your computer is sent. Kasa always asks before installing.
- **Health summary (off by default):** only if you turn on "Share a health summary with the Kasa team".

Everything else (problem reports, picture descriptions, remote help, voice and pack downloads) happens only when
you ask for it.

## Reporting a problem with a signed file

If a file signed in Kasa's name behaves suspiciously, open an issue at
<https://github.com/TechVisionGh/kasa-screen-reader/issues> or write to benoforikeys@gmail.com.
