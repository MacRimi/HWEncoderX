# HWEncoderX · Technical reference

[Quick start](README.md#quick-start) · [User guide](https://macrimi.github.io/HWEncoderX/en/) · [Validation history](VALIDATION.md)

## Docker on Linux

The web interface can start with the base Compose file alone. Converting and recompressing require a supported GPU and its host driver. The image uses Ubuntu 24.04 and the official Jellyfin FFmpeg 7 package repository; its FFmpeg build includes libplacebo and Intel media drivers. The build requires Internet access. Python web dependencies are in `requirements.txt`.

```sh
cp .env.example .env
# Set HWENCODERX_ADMIN_PASSWORD to a strong random value in .env for the first start:
openssl rand -hex 32
# For Intel/AMD processing, set COMPOSE_FILE=compose.yaml:compose.dri.yaml in .env.
# Set RENDER_GID to the numeric group of the render device:
# stat -c '%g' /dev/dri/renderD128
mkdir -p data/config data/input data/output
sudo chown -R 10001:10001 data/config data/output
# Ensure UID 10001 / configured groups can read your input files.
docker compose up -d --build
```

Open `http://127.0.0.1:8098` and sign in as `admin` with the initial password. To publish the port on a LAN interface, set `BIND_ADDRESS` to its IP address. Use HTTPS through a reverse proxy on untrusted networks to protect the password and session.

Compose limits the app to 2 CPU cores and 2 GiB of RAM. Raise these limits for large files or several GPUs. The application runs as UID/GID 10001 with the supplied device groups. Do not make a render device world-writable. The input volume is read-only and separate from the output volume. Change the host bind mounts as needed, but never place output inside input.

For NVIDIA, use the optional [compose.nvidia.yaml](compose.nvidia.yaml) overlay in addition to the base Compose file. The Docker host needs NVIDIA Container Toolkit, matching driver userspace and a generated CDI specification:

```sh
nvidia-ctk runtime configure --runtime=docker
nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml
# Reload or restart Docker according to your host's supported configuration workflow.
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --build
```

The overlay uses `runtime: nvidia` and the explicit CDI selector `NVIDIA_VISIBLE_DEVICES=nvidia.com/gpu=all`. Intel/AMD DRM devices remain available so both vendors can work concurrently. On an NVIDIA-only machine without `/dev/dri`, use the NVIDIA docker run example in the README. NVENC requires NVIDIA device access.

In a Proxmox LXC, the host's installed toolkit does not automatically configure the LXC's own Docker daemon. The LXC also needs access to the NVIDIA character devices and driver userspace matching the host kernel module, plus its own toolkit/runtime/CDI setup. Do not reinstall or unload the host driver to prepare a container. Map the devices with persistent Proxmox `dev` entries and install the driver userspace in the LXC without the kernel module. After a host driver update, align the LXC userspace and regenerate CDI.

The image includes EGL/GL libraries because the NVIDIA Vulkan ICD loads EGL dynamically, even for headless tone mapping. Per-device probe results determine which conversions are available. Preserving static HDR metadata is a separate capability, described in [Capabilities per physical GPU and encoder](#capabilities-per-physical-gpu-and-encoder).

### ProxMenux OCI manager Apps

HWEncoderX is in the catalog of [OCI manager Apps](https://proxmenux.com/en/docs/oci-manager/) on Proxmox VE 9.1 or later. By default it creates an unprivileged LXC with 2 cores, 2 GiB of RAM, an 8 GB root disk, an 8 GB volume for `/config`, a read-only host directory for `/input`, and either a container volume or a host directory for `/output`. The installer generates the initial `admin` password and shows it at the end.

Proxmox maps UID 10001 of an unprivileged container to UID 110001 on the host. Grant that user read access to the originals and write access to the output, for example with `setfacl`. The [user guide](docs/guia-hwencoderx.en.md#folder-permissions) lists the commands.

The default installation passes every Intel/AMD card, every NVIDIA card or both. NVIDIA requires the host driver and NVIDIA Container Toolkit. **Modify** changes the GPUs, resources and variables of an installed container, and updating replaces its root disk while keeping `/config` and the media paths.

### Configuration

| Variable | Default / purpose |
| --- | --- |
| `HWENCODERX_ADMIN_PASSWORD` | Initial password for `admin`, 8–256 characters. Required only when `/config/admins.json` is absent. |
| `HWENCODERX_SECURE_COOKIES` | Set to `1` when an HTTPS proxy publishes the app, so the session cookie is always marked `Secure`. Signing in over plain HTTP then stops working. Empty by default, so the cookie follows the scheme of the request. |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1`; comma-separated addresses of the proxies whose `X-Forwarded-For` and `X-Forwarded-Proto` headers are accepted. With Docker, use the address the container sees: the gateway of its Docker network for a proxy on the host, or the IP address of the proxy container. Otherwise all clients share the same failed-login limit. Do not use `*` if clients can reach the port directly. |
| `HWENCODERX_CPUS`, `HWENCODERX_MEMORY` | `2.0` and `2g`; Compose limits for the container. Raise them when several GPUs convert at once. |
| `BIND_ADDRESS` | `127.0.0.1`; explicit interface for the published port. |
| `GPU_DEVICE` | `/dev/dri/renderD128`; fallback node for QSV/VAAPI when no card can be identified. It does not limit the GPUs in use: every card available in the container is checked and used. To leave one out, omit its device from the container or select the other GPUs in HWEncoderX. |
| `RENDER_GID`, `VIDEO_GID` | Numeric host device groups (defaults 993, 44; verify on your host). |
| `INPUT_PATH`, `OUTPUT_PATH`, `MEDIA_GID` | Docker host bind mounts and optional media group. Input is read-only. |
| `TMDB_API_KEY`, `TMDB_ACCESS_TOKEN` | Optional application environment variables for custom deployments. A key saved in Settings takes precedence. |
| `INPUT_DIR`, `OUTPUT_DIR`, `DATA_DIR` | Server paths; Docker uses `/input`, `/output`, `/config`. |
| `FFMPEG`, `FFPROBE` | Override executable paths outside the image. |
| `VULKAN_DEVICE` | Optional hardware name for FFmpeg's Vulkan initializer. Each job opens Vulkan on its own card, even with several identical GPUs; this name is only tried when that route fails the GPU check. |
| `AI_API_KEY`, `AI_MODEL` | Enable optional AI provider; never returned by the state API. |
| `AI_BASE_URL` | `https://api.openai.com/v1`; HTTPS Chat Completions API with JSON-object responses. |

Use one Uvicorn process per queue/database. Its internal scheduler runs independent FFmpeg processes concurrently on separate physical GPUs. The image sets CUDA device enumeration to PCI bus order, which matches the physical GPU assignment. The GPU check also reads the index of each visible card from CUDA itself, so a container that receives only some of the cards uses the right ones. The limit on parallel jobs is automatic by default: one video job on every enabled GPU. Set a number from 1 to 16 to run fewer. A physical GPU never runs two video jobs at a time, and running jobs finish if you lower the limit. File upload from the browser is not implemented: manual selection operates on mounted server files.

### Queue and GPUs

- **GPU selection.** The default profile and each rule can name the GPUs they may use. An empty selection means every enabled GPU. Idle GPUs take the oldest job they can run, so a job tied to a busy GPU does not hold back the others.
- **Reserved GPUs.** A GPU can be excluded from new work without losing its settings. Its current job finishes. Jobs that can only use reserved GPUs wait. Samples, calibration and ISO titles follow the same rule.
- **Unresponsive GPUs.** After a failure, the GPU is tested with a generated pattern. If it does not respond, the job returns to the queue and the GPU receives no more work. It is checked again every three minutes. Telegram reports the loss and the recovery when **Issues** notifications are enabled. On a working GPU, a failure while preparing or testing the route tries another compatible route, and a failure during the full conversion counts as failed.
- **No GPU needed.** **Keep video** and ISO extraction run without a GPU, one at a time.
- **Folders.** The whole queue waits while the input folder is empty or not available, or the output folder does not respond. It continues without intervention once both are available.
- **Free space.** A job without enough space in `/output` waits while smaller jobs continue. It only fails when it needs more than the whole disk can hold. The estimate is 1.2 times the size of the original, or 3.5 times for HEVC in MKV that preserves HDR10, HDR10+ or Dolby Vision. Space reserved by running jobs is subtracted from the free space. An ISO title also needs room for its extracted copy.
- **Analysis space.** Perceptual analysis stores raw reference frames in the temporary directory (`/tmp`, or `TMPDIR`): about 3 GB per analysis, up to 5 GB for 4K at 50 or 60 fps. One analysis runs at a time, so the amount does not grow with the number of GPUs.
- **Queue controls.** Pausing lets running jobs finish and starts no others. Canceling the queue affects only waiting jobs. Retrying failed jobs covers failed and interrupted full conversions whose original has not changed. It does not include canceled jobs.
- **Restarts.** Waiting jobs stay in the queue. In automatic mode, full conversions interrupted by a restart return to the queue, up to twice per job. With automatic mode off, they are listed under **Issues** until someone retries them. Partial files of earlier jobs are removed at startup. A paused queue stays paused.
- **Results.** Before publishing, the end of the video and its packet count are compared with the original. Originals that share a name are numbered. Disks without hard links, such as exFAT and some network shares, are supported without overwriting existing files.
- **File analysis.** Results are stored in the database and reused until a file changes. An unreadable file is tried again after an hour, or immediately when you add it by hand. A file dated in the future is accepted when it stops changing between two checks.
- **New installations** skip videos that already match the conversion profile. Existing installations keep their choice.

`GET /api/health` answers without signing in: `200` while the queue and notification workers run, `503` otherwise. The image uses it for its health check. Logs of completed jobs are deleted. Logs of failed jobs are kept for 30 days.

### Administrators and sessions

The initial password creates the `admin` account. The server stores salted PBKDF2-HMAC-SHA256 hashes in `/config/admins.json` with mode 0600. Settings allows administrators to add accounts, change passwords and remove other accounts. Changing a password or removing an account ends its sessions. Existing accounts take precedence over the bootstrap password.

`POST /api/login` takes JSON fields `name` and `password`. The browser receives a random HttpOnly, SameSite=Strict cookie. Sessions expire after 30 minutes without API requests, after 12 hours in total, on logout or on server restart. Five failed logins from one address in five minutes trigger a one-minute delay. Repeated lockouts increase the delay to at most 15 minutes.

### Image publishing

The [container workflow](.github/workflows/container.yml) builds the `distribution` target for Linux amd64 on changes to the application, dependencies, Dockerfile, build exclusions or workflow on `main`. It can also run manually on `main`. It verifies the local image and pushes the version label and `latest` to `ghcr.io/macrimi/hwencoderx` and `docker.io/macrimi/hwencoderx`. The workflow uses `GITHUB_TOKEN` for GHCR and the repository secrets `DOCKERHUB_TOKEN` and `TMDB_PROJECT_API_KEY` for Docker Hub and the application key. Documentation changes use a separate Pages workflow.

## Local development

Local development requires Python 3.9 or later (the image uses Python 3.12). Install a suitable FFmpeg build and the GPU drivers separately. Perceptual mode also needs the VMAF binary and models that the Dockerfile installs in `/opt/vmaf`. Set `VMAF_HOME` if they are in another folder. Restoring HDR metadata needs `dovi_tool`, `hdr10plus_tool` and MKVToolNix, and ISO images need libbluray and MKVToolNix.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
mkdir -p .data/input .data/output
export HWENCODERX_ADMIN_PASSWORD="$(openssl rand -hex 32)"
# Save the initial password before starting for the first time.
INPUT_DIR="$PWD/.data/input" OUTPUT_DIR="$PWD/.data/output" \
  .venv/bin/python -m uvicorn hwencoderx.app:app --host 127.0.0.1 --port 8098
```

All API requests except `POST /api/login` and `GET /api/health` require a session, including loopback requests. Without a working GPU the interface remains available and **Keep video** works. Converting and recompressing are blocked until a GPU passes the check.

## Validation

```sh
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
node --check hwencoderx/static/app.js
node tests/test_gpu_ui.cjs
```

The unit tests cover no-GPU enforcement, unsafe paths/symlinks, queue deduplication, changing sources, profile snapshots, restart recovery, existing outputs, audio/subtitle preservation checks, unsupported DV profiles and safe NFO creation.

`tests/generate_gpu_fixtures.sh` and `tests/remote_*` are lab scripts for the isolated LXC deployment, not a general installer. Most use synthetic fixtures; `remote_real_library.py` is an explicit opt-in real-media regression requiring the authorized dataset and earlier validation report. It is not a general-purpose scan script. See [VALIDATION.md](VALIDATION.md) for the validation results.

## Interface languages

Spanish is the source text of the interface. The language selector is in `hwencoderx/static/index.html`, and `i18n.js` loads the JSON dictionaries in `hwencoderx/static/locales/`. Dynamic values appear as markers such as `{v1}`. Keep every marker when editing a translation and check the accessible labels too.

Requests carry the interface language in the `X-HWEncoderX-Language` header. `catalog.py` normalizes the code and maps it to a TMDB locale in `catalog.LANGUAGES` (`es-ES`, `en-US`, `de-DE`, `fr-FR`, `it-IT`, `pt-PT`, `sk-SK`, `sv-SE`). `library.py` keeps translated display records in the `localized_catalog` table, apart from the confirmed match. Translations download in the background, and temporary failures are retried after five minutes.

To add a language:

1. Add the option to the selector and create its JSON dictionary.
2. Add the regional code to `catalog.LANGUAGES` and the welcome message to `WELCOME` in `telegram.py`.
3. Check language switching, persistence, dynamic messages and the mobile layout.
4. Test a movie and an episode with TMDB, and a local record.
5. Run the checks in [Validation](#validation).

The documentation uses one file per language with a suffix, such as `docs/index.en.md`. Spanish has no suffix. Register the new locale in `mkdocs.yml`.

## Color support and limits

| Input | Current behavior |
| --- | --- |
| SDR | Hardware encode to an available output codec; source color signaling is retained where FFmpeg/driver support it. |
| HDR10 / HLG | Preserve with HEVC 10-bit on a validated route, or convert to SDR through libplacebo on a named Vulkan GPU. |
| HDR10+ | Preserve the complete dynamic metadata in MKV on a validated HEVC 10-bit route; explicit SDR/HDR10 conversion remains available. |
| Dolby Vision profiles 5 / 8 | Profile 8.1 (HDR10-compatible base without enhancement layer) can be recompressed while preserving RPU and HDR10+ together. Profile 5 and 8.1 can convert to SDR on validated hardware. Other profiles are supported in verified packet-copy mode. |
| Dolby Vision profile 7 / other profiles | Copy mode retains the original video packets, including FEL/MEL enhancement layers. Recompression preserving the complete enhancement layer is unavailable. |
| HDR with VAAPI selected | AMD VAAPI/Vulkan DRM PRIME has passed HDR-to-SDR and metadata-preserving HEVC tests. Intel QSV uses validated native OpenCL for tone mapping. |
| Preserve HDR10 / HLG | HEVC 10-bit with original resolution. Validated MKV routes restore missing or reordered HDR10 static SEI values; native HLG preservation remains subject to device/source verification. |
| Preserve DV / dynamic HDR10+ | Verified real 4K HDR10+, DV 8.1 and hybrid DV 8.1 + HDR10+ on NVIDIA P1000, Intel Alder Lake and AMD Radeon 680M. Metadata is reinstated using dovi_tool and hdr10plus_tool, with exact RPU hashes, HDR10+ metadata comparison and matching presentation timestamps. |

Recompression and conversion require a working GPU. They decode, filter and encode through validated GPU paths. Some accelerator APIs require frame transfers through RAM. Direct packet copy and HDR metadata extraction/remux do not decode or encode the video and do not consume a GPU encoding slot. Unsupported operations are blocked before publication.

The tested devices are Intel Alder Lake, NVIDIA Quadro P1000 and AMD Radeon 680M. Each installation probes codecs, bit depth, VBR, HDR-to-SDR, scaling and the HEVC Dolby Vision 8.1/HDR10+ restoration path. The synthetic four-frame hybrid fixture verifies metadata and timing, while real-file checks cover 4K sources. Dolby Vision profile 7 FEL was tested with compressed video packet hashes unchanged in copy mode. Profile 5/7/other profiles remain outside the verified dynamic-HDR recompression path.

## Input rules and automatic quality

The conversion profile selects input containers, video codecs and dynamic ranges. An MKV container does not identify its video codec: content restrictions are checked with ffprobe. Rules apply to automatic discovery, manual scans and individual selection. Excluded files are not errors and can enter the queue after their format is enabled. Queued videos keep the rule and GPU selection they were added with, and their input conditions are checked again before encoding. Jobs added with no active rule are also checked against the current default profile. An ISO title takes the current rule once it is extracted. To apply changed rules to queued videos, cancel them and return them to the queue. Running jobs finish. **Skip videos that already match the profile** checks container, codec, resolution, depth, dynamic range, enabled filters and whether the rule removes any track, not perceptual quality. Dolby Vision and HDR10+ videos are never treated as matching. The option has no effect on profiles that recompress, use perceptual mode or set a compression target.

**Quality mode** offers **Automatic · Standard**, **Automatic · Prioritize quality**, **Automatic · Prioritize compression** and **Manual · Quality control**. Automatic modes use independent initial profiles for NVENC, QSV and VAAPI, adjusted by codec, resolution and FPS. The Quadro P1000 has its own NVENC profile. Jobs record their actual quantizer and profile version. The ordinary HEVC 4K HDR preservation profiles for Quadro P1000, Alder Lake-P and Radeon 680M use independently calibrated quality values. On Alder Lake-P the automatic unconstrained Dolby Vision profile prefers the verified VAAPI route. NVENC CQ encodes without a compression target set an explicit peak bitrate, which prevents the implicit NVENC ceiling from making different quality modes behave identically. The peak is the source video bitrate or 12 Mbps for 1080p at 24 fps, scaled by output size and frame rate, whichever is higher. Selecting **Off** with no compression target turns on perceptual mode. If perceptual analysis is not available on the server, it activates the bitrate-reduction control instead. To use only a bitrate or size limit, choose the compression target first and then select **Off**. These modes estimate an initial quality setting. Filters remain neutral unless explicitly enabled. An optional compression limit calculates a video budget before encoding, with a peak bitrate and buffer margin. The GPU uses validated capped-quality control where supported, or bounded VBR with automatic quality priorities. For HEVC VBR, Intel QSV also uses a 24-frame lookahead, external bitrate control and adaptive I/B-frame and macroblock decisions on codec/depth combinations that pass the device rate and timestamp tests. The ordinary VBR route is retried during planning if the adaptive path fails for the actual source. Two short scenes validate the planned rate for long videos before the full encode starts. For standalone videos, the engine measures the final bitrate and size. Outputs that grow or increase the video bitrate are skipped. The ISO policy is described below. Full-file recoding is not repeated automatically. The size limit includes all retained tracks and muxing overhead (1 GB = 1024³ bytes). Scene samples use the selected scene bitrate or the full-file average video budget for a size limit. Full-file size is checked on the actual complete result.

### Automatic quality preservation targets

The automatic presets use calibrated initial values by codec, resolution and GPU. These loss limits guide calibration. Per-video scene testing requires perceptual mode. A candidate may cost more space when the stricter quality target requires it. Each pair below gives the maximum mean and 95th-percentile score loss from aligned original reference frames.

| Video class | Prioritize quality | Standard | Prioritize compression |
| --- | --- | --- | --- |
| HD SDR · H.264 to HEVC | 2 / 4 | 4.5 / 8 | 6 / 10 |
| HD SDR · Other routes | 2 / 4 | 3.5 / 7 | 4.5 / 8 |
| HD HDR | 2.5 / 5 | 4 / 7 | 5.5 / 9 |
| UHD SDR | 2.5 / 5 | 4.5 / 7 | 6 / 9 |
| UHD HDR | 3.5 / 6 | 6 / 9 | 7.5 / 11 |

The numerical targets are HWEncoderX calibration choices. The evaluation methods draw on [ITU-R BT.500](https://www.itu.int/rec/R-REC-BT.500-15-202305-I/en) and [ITU-T P.910](https://www.itu.int/rec/T-REC-P.910/en). GPU quality scales and the appropriate encoder settings differ by device.

Saved calibration trials are reevaluated against these limits. When a reference has no passing candidate for a mode, HWEncoderX uses a conservative estimate and identifies it as such. Matching measurements inform the automatic settings of subsequent videos, with conservative starting profiles when no suitable reference is available. The optional perceptual optimization evaluates scenes of the particular video being converted.

### Optional perceptual optimization

[Interactive viewing distance and quality guide](https://macrimi.github.io/HWEncoderX/en/modo-perceptual/)

For standalone HEVC recompression, if perceptual analysis finds no smaller candidate within the loss limits, HWEncoderX checks the audio selection. When the filter removes at least one audio track, it copies the original video and selected tracks, verifies the retained packets and timestamps, and publishes the result only if the whole file is smaller. Otherwise the job is skipped. Job settings retain the requested rule and the result records the actual copy.

Enable perceptual mode within a conversion profile or individual rule and select **Full HD · 1080p**, **4K · Usual distance**, **4K · Close viewing** or **Custom**. Each GPU has a starting profile for the search. Before encoding a complete file, the optimizer tests short scenes distributed over its duration. Coverage ranges from one sample for clips shorter than 12 seconds to six for videos of at least 90 minutes. Each accepted candidate is evaluated across all sampled scenes, with shorter windows on longer files to constrain analysis time. For complete-file conversion, the optimizer prioritizes scenes with the largest measured quality deficit and stops testing a candidate as soon as one scene fails, reusing the failed quality bound to guide the next trial. The optimizer adjusts quality in either direction to reach the display's perceptual target while reducing storage. The objective is the loss from the actual aligned original reference, including its full score on the extended 4K@3H scale. The mean and 95th-percentile loss limits within each sampled scene are 3.5/7 for Full HD SDR and 5/9 for Full HD HDR, 6/9 for 4K SDR and 7.5/11 for 4K HDR at the usual distance, and 3/6 for 4K SDR and 4/8 for 4K HDR up close. These are operational quality targets for local libraries, not predictions of an individual viewer’s detection threshold. When perceptual mode is active, it chooses its own initial setting. The interface disables the separate quality and compression controls. For independent perceptual analysis on a 4K display, HWEncoderX simulates playback at 4K even for a 1080p source. This only changes the analysis raster. The original resolution setting keeps the video at its source dimensions. Recompression and HDR preservation retain original resolution.

Open a file and choose **Test settings** to compare an original video-only fragment against one editable output profile. Both clips are downloadable. Optional analysis tests hardware-specific quality on short scenes within a 90-second budget. The score is measured against aligned reference frames and is an estimate. Candidate encodes are measured across the complete selected fragment. NVENC CQ trials without an explicit user compression limit set a peak ceiling to prevent the driver from silently imposing a preset ceiling. It is the reference video bitrate or a minimum that depends on the output size and frame rate, whichever is higher. The measured ceiling is reused when applying a preview. For a preview, the optimizer first looks for candidates that save space and reach the quality target, then prefers the best measured saving candidate if the target cannot be reached. The comparator can show a larger sample when no tested candidate saves space. The result reports the measured savings and quality separately. The user can apply the measured setting to the full conversion without repeating the analysis. For standalone videos, automatic perceptual conversions require both the quality target and a smaller output.

For Blu-ray and UHD ISO titles, the first matching profile controls the operation. **Convert video** encodes with the selected codec, **Recompress video** re-encodes with the original codec, and **Keep video** copies the original video with the selected tracks. A verified ISO encode is published even when it exceeds the original size or misses a quality or compression target. The job reports the actual outcome. Perceptual analysis prefers a smaller result that meets the quality target, then a result meeting the target without savings. When none meets the target, it selects the best measured quality among smaller candidates, or among all measured candidates if none saves space.

The Docker image builds a SHA-256-pinned VMAF revision (`159f2da61118d3b9f20f0ae39cf6bfa7a6057a82`) with SDR and HDR v1 models. HDR preservation compares the compatible HDR base signal and retains the existing separate metadata and timing verification. Dolby Vision 8.1 and HDR10+ preservation still require a verified HEVC/MKV route; DV-to-SDR compares the selected GPU-rendered SDR rendition. The interface disables quality and compression controls during independent perceptual analysis. Fixed-profile measurements use a source-limited comparison canvas. Both reference and candidate use the same analysis raster. Lower-resolution candidates are fitted to the same canvas to assess detail loss. The SDR 4K 3H model has a score range up to 110. For each frame, HWEncoderX subtracts the candidate score from the full reference score and floors negative differences at zero. Each scene must meet both the mean and the 95th-percentile limits. The result records the viewing model, analysis raster, sample score, reference score, quality target, selected resolution, quantizer and analysis duration.

Automatic depth retains 10-bit precision for high-depth HEVC/AV1 sources only on GPUs that pass an actual p010le encode. H.264 uses 8 bits. An incompatible path is blocked; encoding never falls back to CPU.

In **Files**, generate a sample of 3 to 45 seconds. The comparison opens with the settings of the rule or profile that applies to the file. Samples are temporary, have separate records and are excluded from savings totals. Review representative dark, grainy and high-motion content before processing a whole collection.

## Processed media and catalog

Processed includes poster/list views, search, series/season groups, technical details, result downloads, retained versions and catalog matching. Without a catalog it uses parsed filenames and local video thumbnails. Each sample remains separate. Re-encoding creates an exclusive filename and preserves previous results.

The dashboard reports **Net reduction**, not freed disk space. It counts one available complete result per original. Samples, retries, earlier versions and missing outputs do not inflate totals. Growing files subtract from the total; a negative total is labeled **Net increase**. Missing results have a separate filter. Originals are always preserved, and Docker mounts input read-only.

The official image includes the project key for TMDB. For a local build, configure your own TMDB key in Settings. Settings stores the key in `/config/providers.json` with mode 0600, outside media folders. A saved UI key takes precedence over environment credentials. Test the connection before matching content. Data and posters come from [TMDB](https://www.themoviedb.org/). This product uses the TMDB API but is not endorsed or certified by TMDB.

Select the language from the top bar. The browser remembers the choice, and TMDB searches and display metadata use that language. The server caches translated titles and descriptions separately from confirmed matches. Changing the interface language preserves existing paths, sidecars and track preferences.

In review mode, confirm a match and choose when to export NFO and artwork or organize the output. Automatic identification uses verified IDs or a unique exact normalized title and year. It organizes confirmed matches and exports sidecars. Ambiguous results require review. Episode NFO uses `episodedetails` with season, episode, show title and episode ID. Compatible media libraries can read the local NFO and images alongside the video.

AI is optional and disabled by default. A configured Chat Completions provider can interpret difficult filenames for a TMDB search; catalog details and artwork come from the verified match. AI or catalog failures do not invalidate a verified video.

The model selector requests the provider’s HTTPS `/models` list when the AI settings open or the user refreshes the list. The server reuses the saved key only for the same base URL. Listing models sends no filenames and leaves the saved provider intact. Manual entry remains available for providers without a model list.

Example Docker host folders:

```dotenv
INPUT_PATH=/media/input
OUTPUT_PATH=/media/output
MEDIA_GID=100
```

`MEDIA_GID` must be a group that can read the originals. UID 10001, or that group, needs write access to the output. There is no need to change permissions throughout the media collection. Input/output must be independent; existing outputs are never overwritten.

## Output container and range

Output settings separate container (MKV/MP4), codec, dynamic range and maximum resolution. MP4 accepts copied AAC/AC3/EAC3/MP3/ALAC and mov_text subtitles in the validated policy. An incompatible audio/subtitle track produces a request to use MKV; the application never converts or discards audio to force MP4. For MKV, retained tracks are copied with two exceptions: Blu-ray and DVD LPCM is stored as standard PCM without loss, and MP4 text subtitles (`mov_text`) are stored as SubRip. MKV cannot hold teletext, CEA-608, TTML or XSUB subtitles, so a job that retains one of them stops and names the track. MP4 HEVC uses hvc1 and faststart.

Color modes are SDR conversion; preserve SDR/HDR10/HLG and validated Dolby Vision 8.1/HDR10+ in MKV; and explicit HDR10 extraction from HDR10/HDR10+ or a Dolby Vision 8.1 HDR10-compatible base without an enhancement layer. The explicit HDR10 mode drops DV/HDR10+ dynamic metadata and verifies static HDR metadata, PQ/BT.2020 and 10 bits. DV 5, DV 7, other 8.x compatibility IDs and unknown-profile DV cannot use this HDR10 extraction route.

Selecting a resolution cap enables only SDR. The UI selects SDR and disables preservation choices. The API and engine independently reject incompatible combinations. Returning to original resolution re-enables compatible range choices. HDR preservation requires neutral image filters, HEVC and automatic/10-bit depth. Dolby Vision 8.1 and HDR10+ preservation use the original resolution and presentation timestamps. The app extracts, reinserts and verifies dynamic metadata on supported MKV paths. Copy mode preserves the complete original bitstream, including profile 7 FEL.

NVENC admission uses reported free VRAM and a conservative surface estimate to avoid assigning large/10-bit jobs to a busy NVIDIA card when another GPU can perform them. Estimates are not an allocation guarantee; output verification remains mandatory. No external GPU workload is stopped by the application.

<a name="catalogue-access"></a>

## Catalog access

Both official images include the HWEncoderX application key for catalog searches, metadata and artwork. The server queries TMDB in the selected language and caches images and translated records. The API reports whether TMDB is configured without returning the key. Administrators can override the default through the environment.

The shared key is public to anyone who can download the image. It belongs to the project and is separate from individual credentials. The release build uses a BuildKit secret to provide the key without storing its value in Git. The default local build omits the key. Release maintainers can build the official image with the project key stored outside the source tree.

```sh
docker buildx build --load --target distribution --no-cache-filter distribution \
  --secret id=tmdb_project_api_key,src=/path/to/project-key \
  --tag macrimi/hwencoderx:4.0 .
```

The default Compose service uses the bundled key unless you add the optional [Compose overlay](compose.tmdb.yaml). The key field in Settings appears only when the server has no configured access, as in a local build without a key. If you previously supplied `TMDB_API_KEY` or `TMDB_ACCESS_TOKEN` through Compose, use the overlay for your token, or pass the variable to the service in your own Compose file, before recreating the container. A saved key takes precedence over the token.

Custom deployments can pass `TMDB_API_KEY` or `TMDB_ACCESS_TOKEN` directly to the application process. The default `compose.yaml` omits both variables.

Keep the token file outside the source tree. Grant the container user (UID 10001) read access to that file. Set `TMDB_TOKEN_PATH` to its absolute path and use the 4.0 image with the overlay.

```sh
docker compose -f compose.yaml -f compose.tmdb.yaml up -d --no-build
```

The `-f` options replace `COMPOSE_FILE`, so also add your GPU overlay before `up`: `-f compose.dri.yaml` for Intel or AMD, or `-f compose.nvidia.yaml` for NVIDIA. For local builds, replace `--no-build` with `--build`. To rotate the token, replace the file and recreate the container with `--force-recreate`. Verify access in Settings. The repository contains no project keys.

See the [TMDB application authentication guide](https://developer.themoviedb.org/docs/authentication-application) and [Docker Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/).

## Capabilities per physical GPU and encoder

Supported features are measured per device and encoder route, not assumed from NVIDIA/Intel/AMD branding. Eight/ten-bit codec probes are followed by a packaged, generated four-frame HDR10 fixture: the output must preserve static HDR metadata or correctly produce SDR. A passing NVIDIA route can enable HDR preservation automatically; an Intel route that fails the same check is disabled. Driver/FFmpeg changes are picked up at startup or with **Check GPUs**.

The GPU details distinguish **Supported**, **Test failed**, **Not available now**, **Not validated**, **Off** and **Not implemented**. An out-of-memory result does not mark the GPU permanently incompatible; loss of HDR metadata is explained as a route/software result. Dolby Vision 8.1/HDR10+ preservation is independently tested on each device. The native static HDR probe is distinct from verified MKV metadata restoration.

Profile codec, ten-bit and HDR choices follow the selected GPU/backend. Automatic mode offers the union of compatible devices and schedules by each source's requirements; pinning a device restricts the controls accordingly. The UI retains disabled choices with explanations and does not silently replace a saved HDR choice with SDR. The explicit resolution-to-SDR product rule still applies.

The tiny fixture tests metadata/encoding behavior only: it does not certify maximum dimensions, every DV profile, image quality, throughput or sufficient VRAM for a particular file. Per-job validation remains mandatory. See `hwencoderx/probes/README.md` for provenance.

HDR-to-SDR conversion and HDR preservation are independent. A GPU may pass tone mapping while its encoder fails to retain HDR static metadata. On the tested P1000, tone mapping passed the probes while native static HDR metadata retention failed. MKV metadata restoration has a separate verification path.
