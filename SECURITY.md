# Security Policy

## Supported versions

Blood is pre-alpha and `blood-pptx` versions track the Blood toolchain pin in
`workspace.blood`. Only the latest `0.2.x` release line receives security
fixes; older lines are unsupported.

| Version | Supported |
|---|---|
| 0.2.x | Yes |
| < 0.2.0 | No |

## Reporting a vulnerability

Please report vulnerabilities privately via GitHub's
[private vulnerability reporting](https://github.com/madebyaris/blood-pptx/security/advisories/new)
("Report a vulnerability" on the Security tab). Do not open a public issue
for security problems.

Include: the Blood version (`blood --version`), the exact `bppt` command or
API call, and a minimal `.pptx` file that triggers the issue. Malformed-input
crashes (traps, stack overflows, unbounded memory use) are in scope.

## Input limits

This library parses untrusted `.pptx` files. Current built-in limits:

- ZIP: central-directory fields are bounds- and overflow-checked; entry
  names that are absolute, contain `..` segments, or are duplicated are
  rejected; compression methods other than Stored/Deflate are rejected.
- XML parts: at most 64 MiB inflated per part, at most 256 nesting levels.
  External entities are never resolved.
- Preview rendering: at most 16384 px per side and 64 megapixels total.

## Status

Blood and this library are pre-alpha and unaudited. Do not use them in
production systems or with untrusted input in security-critical contexts
until a future stable release says otherwise.
