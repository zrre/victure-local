# Security Policy

## Supported Versions

| Version | Status |
|---------|--------|
| 0.1.x | Experimental |

## Responsible Use

Victure Local is intended for use with cameras and accounts
that you own or are authorized to administer.

## Deployment Security

- Deploy only on trusted local networks.
- Restrict access to all exposed service ports.
- Use unique and randomly generated passwords and API tokens.
- Use a VPN for remote access.
- Do not expose recovery webhooks to the public Internet.
- Keep the private directory and .env file confidential.
- Remove temporary interception certificates after credential extraction.

## Reporting Vulnerabilities

Please use GitHub private vulnerability reporting when available.

Do not disclose sensitive vulnerability details, device credentials,
authentication tokens or private media in public issues.

## Disclaimer

This is an experimental project. It has not undergone an
independent security audit and is not intended for
security-critical deployments.
