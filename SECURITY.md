# Security Policy

## Supported Versions

Only the latest version on the `main` branch receives security fixes.

| Branch | Status |
|--------|--------|
| `main` | ✅ Supported |

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

If you find a vulnerability, report it privately by:

1. **Email** — open a GitHub Security Advisory (preferred):
   - Go to the **Security** tab of this repo
   - Click **"Report a vulnerability"**
   - Describe the issue, steps to reproduce, and potential impact

2. Alternatively, email the maintainer directly (see profile).

### What to include

- Description of the vulnerability
- Steps to reproduce it
- Potential impact (data exposure, denial of service, etc.)
- Affected component (`api.py`, a source adapter, the dashboard, etc.)

### What to expect

- Acknowledgment within **48 hours**
- A fix or mitigation plan within **7 days** for critical issues
- Credit in the release notes if you'd like

## Scope

This project is a **monitoring and educational platform** that:
- Reads from public, open APIs (no user credentials stored)
- Uses a Telegram bot token and, optionally, a separate webhook secret (kept in `.env`, never committed)
- Exposes a FastAPI backend (rate-limited, no authenticated endpoints beyond webhook validation)

### In scope

- API endpoint vulnerabilities (injection, auth bypass, rate-limit bypass)
- Telegram webhook secret validation weaknesses
- Dependencies with known CVEs

### Out of scope

- Issues in upstream APIs (Open-Meteo, NASA FIRMS, XM, Telegram)
- Denial of service against the free-tier Render deployment
- Social engineering

## Security best practices for contributors

- Never commit `.env` or any file containing real API keys
- Keep `requirements.txt` up to date (`pip list --outdated`)
- The `FIRMS_MAP_KEY` and `TELEGRAM_BOT_TOKEN` are the only secrets in this project — handle them accordingly
