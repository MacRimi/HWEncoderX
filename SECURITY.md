# Security policy

## Supported versions

Security fixes target the current HWEncoderX release on `main`, published as `latest` on Docker Hub and GitHub Container Registry. For upgrades from version 3, follow the [migration guide](README.md#update-hwencoderx).

## Reporting a vulnerability

Use [Report a vulnerability](https://github.com/MacRimi/HWEncoderX/security/advisories/new) to contact the maintainers privately. Keep suspected vulnerabilities out of public issues and pull requests.

Include the affected version or image digest, deployment method, required access, reproduction steps and impact. Describe any workaround you found. Test only on systems and files you have permission to use. Redact passwords, tokens, cookies and personal media from the report.

## Deployment

- The panel uses HTTP on port 8098. The sample Compose file binds to loopback by default. Restrict access to trusted clients and use an HTTPS reverse proxy for access over untrusted networks.
- Administrators sign in with a username and password. The session cookie uses `HttpOnly` and `SameSite=Strict`. The app adds `Secure` when the request uses HTTPS, or in every case with `HWENCODERX_SECURE_COOKIES=1`. See [administrator and session settings](TECHNICAL.md#administrators-and-sessions).
- Restrict access to `/config` and its backups. The directory contains password hashes, provider credentials and the job history. Keep input read-only and use separate writable output and configuration directories.
- Review the external services you enable. Catalog searches send title information to TMDB. Optional AI assistance sends filenames to the configured provider. Telegram notifications can include titles and artwork.
