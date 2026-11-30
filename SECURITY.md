# Security

## Intended deployment

AI Software Engineer is currently a **single-user, local development tool**. It has **no authentication or authorization**, and it will clone any public `http(s)` git URL it is given. Do not expose the backend (port 8000) to an untrusted network or the public internet.

Known, intentional gaps:

- No user accounts, and no isolation between repositories or users.
- `source_url` accepts any http(s) host with no allowlist, which is an SSRF-shaped gap if the service were network-exposed.
- Rate limiting is in-memory and per process.

What is defended today: path traversal on file reads, URL scheme validation (`file://`, `ftp://`, and similar are rejected), clone size limits, oversized/binary file handling, and audit logging of destructive or data-access actions. See `tests/test_security.py`.

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's private vulnerability reporting instead (the repository's **Security** tab, then **Report a vulnerability**). Include steps to reproduce and the impact you observed.
