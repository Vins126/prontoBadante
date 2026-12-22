# Security policy

prontoBadante is designed to handle health-related data of vulnerable people. Please report
vulnerabilities **privately** through
[GitHub private vulnerability reporting](https://github.com/Vins126/prontoBadante/security/advisories/new),
not in public issues. You will get an answer within 7 days.

In scope: the API, the web app, the deployment configuration. Please never test against data
that is not synthetic, and never include real personal data in a report.

Measures in place: argon2 password hashing, TOTP 2FA for staff, signed expiring links for
families, role checks on staff routes, audit log of staff access to requests, caregiver
profiles and matches, secrets only in
environment variables, gitleaks, Semgrep, Trivy and Dependabot in CI.
