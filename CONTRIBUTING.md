# Contributing to HWEncoderX

Use [GitHub Issues](https://github.com/MacRimi/HWEncoderX/issues) for bugs and feature requests. Report suspected vulnerabilities through the [private reporting channel](SECURITY.md#reporting-a-vulnerability).

## Reproduce a problem

Include the image tag and digest or commit, the deployment method (Docker or Proxmox OCI/LXC), and the steps that reproduce the problem. Describe what you expected and what happened.

For a conversion issue, include the GPU model, driver, encoder, input codec, resolution, frame rate, dynamic range, selected tracks and conversion rule. A short synthetic sample and a redacted error message help others reproduce the issue without sharing a media library.

## Run the checks

From the repository root, use Python 3.9 or later and Node.js. The unit and interface tests run locally. See the [technical reference](TECHNICAL.md#local-development) for a local server and GPU setup.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests
node --check hwencoderx/static/app.js
node --check hwencoderx/static/i18n.js
node tests/test_gpu_ui.cjs
```

For documentation changes, install the documentation dependencies and check the site.

```sh
.venv/bin/python -m pip install -r requirements-docs.txt
.venv/bin/python -m mkdocs build --strict
```

## Open a pull request

Target `main` and keep each change focused. Explain the behavior, include a regression test when applicable and list the checks you ran. For GPU changes, identify the hardware and drivers you tested. Use disposable input and output folders for integration checks.

Update the seven translation catalogs in `hwencoderx/static/locales/` when changing the Spanish interface text. Keep the eight language guides in `docs/` in sync when a workflow changes. The [technical reference](TECHNICAL.md#interface-languages) explains how translations work and how to add a language.

Keep credentials, session cookies, `.env`, generated `/config` data, private paths and personal media out of commits, logs and screenshots.
