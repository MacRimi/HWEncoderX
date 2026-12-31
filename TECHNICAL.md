# HWEncoderX · Technical reference

[Quick start](README.md#quick-start) · [User guide](https://macrimi.github.io/HWEncoderX/en/) · [Validation history](VALIDATION.md)

## Docker on Linux

The web interface can start with Docker Compose alone. Video processing requires a supported GPU and its host driver. The image uses Ubuntu 24.04 and the official Jellyfin FFmpeg 7 package repository; its FFmpeg build includes libplacebo and Intel media drivers. Internet access is required during build. Python web dependencies are in `requirements.txt`.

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

Open `http://127.0.0.1:8098` and sign in as `admin` with the initial password. To use a LAN interface, set `BIND_ADDRESS` to that interface's IP. Use HTTPS through a reverse proxy on untrusted networks to protect the password and session.

Compose limits this app to 2 CPU cores and 2 GiB RAM. Tune these for large files. The application runs as UID/GID 10001 with the supplied device groups. Do not make a render device world-writable. The input volume is read-only and independent from the output volume. Configure different host bind mounts as needed; never point output into input.

For NVIDIA, use the optional [compose.nvidia.yaml](compose.nvidia.yaml) overlay in addition to the base Compose file. The Docker host needs NVIDIA Container Toolkit, matching driver userspace and a generated CDI specification:

```sh
nvidia-ctk runtime configure --runtime=docker
nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml
# Reload or restart Docker according to your host's supported configuration workflow.
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --build
```

The overlay uses `runtime: nvidia` and the explicit CDI selector `NVIDIA_VISIBLE_DEVICES=nvidia.com/gpu=all`. Intel/AMD DRM devices remain available so both vendors can work concurrently. On an NVIDIA-only machine without `/dev/dri`, use the NVIDIA docker run example in the README. NVENC requires NVIDIA device access.

In a Proxmox LXC, the host's installed toolkit does not automatically configure the LXC's own Docker daemon. The LXC also needs access to the NVIDIA character devices and driver userspace matching the host kernel module, plus its own toolkit/runtime/CDI setup. Do not reinstall or unload the host driver to prepare a container. The tested LXC received persistent Proxmox `dev0`–`dev4` mappings and userspace-only driver 580.173.02; no host driver or existing GPU service was changed. After a host driver update, align the LXC userspace and regenerate CDI.

The image includes EGL/GL libraries because the NVIDIA Vulkan ICD loads EGL dynamically, even for headless tone mapping. NVIDIA SDR encoding is verified. The P1000's combined Vulkan/NVENC route passed real DV8.1 4K → SDR 1080p/4K and DV5 1080p → SDR tests with VRAM free. The former `NVENC_HDR_EXPERIMENTAL` opt-in is no longer required; per-device probe results determine availability. Preserving static HDR metadata remains a separate capability and still fails in this P1000/FFmpeg route.

### Configuration

| Variable | Default / purpose |
| --- | --- |
| `HWENCODERX_ADMIN_PASSWORD` | Initial password for `admin`, 8–256 characters. Required only when `/config/admins.json` is absent. |
| `BIND_ADDRESS` | `127.0.0.1`; explicit interface for the published port. |
| `GPU_DEVICE` | `/dev/dri/renderD128` for QSV/VAAPI. |
| `RENDER_GID`, `VIDEO_GID` | Numeric host device groups (defaults 993, 44; verify on your host). |
| `INPUT_PATH`, `OUTPUT_PATH`, `MEDIA_GID` | Docker host bind mounts and optional media group. Input is read-only. |
| `TMDB_API_KEY`, `TMDB_ACCESS_TOKEN` | Optional application environment variables for custom deployments. A key saved in Settings takes precedence. |
| `INPUT_DIR`, `OUTPUT_DIR`, `DATA_DIR` | Server paths; Docker uses `/input`, `/output`, `/config`. |
| `FFMPEG`, `FFPROBE` | Override executable paths outside the image. |
| `VULKAN_DEVICE` | Optional hardware name passed to FFmpeg's Vulkan initializer; defaults depend on selected encoder. Add it to Compose environment if needed. |
| `AI_API_KEY`, `AI_MODEL` | Enable optional AI provider; never returned by the state API. |
| `AI_BASE_URL` | `https://api.openai.com/v1`; HTTPS Chat Completions API with JSON-object responses. |

Use one Uvicorn process per queue/database. Its internal scheduler runs independent FFmpeg processes concurrently on separate physical GPUs. The image fixes CUDA device enumeration to PCI bus order, matching physical GPU assignment; custom `CUDA_VISIBLE_DEVICES` reordering is not supported (select the card in HWEncoderX or its CDI visibility). The default total limit is two; a single compatible GPU still runs only one job at a time. Existing running jobs finish if you lower the limit. File upload from the browser is not implemented: manual selection operates on mounted server files.

### Administrators and sessions

The initial password creates the `admin` account. The server stores salted PBKDF2-HMAC-SHA256 hashes in `/config/admins.json` with mode 0600. Settings allows administrators to add accounts, change passwords and remove other accounts. Changing a password or removing an account ends its sessions. Existing accounts take precedence over the bootstrap password.

`POST /api/login` takes JSON fields `name` and `password`. The browser receives a random HttpOnly, SameSite=Strict cookie. Sessions expire after 30 minutes without API requests, after 12 hours in total, on logout or on server restart. Five failed logins from one address in five minutes trigger a one-minute delay. Repeated lockouts increase the delay to at most 15 minutes.

### Image publishing

The [container workflow](.github/workflows/container.yml) builds the `distribution` target for Linux amd64 on changes to the application, dependencies, Dockerfile, build exclusions or workflow on `main`. It can also run manually on `main`. It verifies the local image and pushes the version label and `latest` to `ghcr.io/macrimi/hwencoderx` and `docker.io/macrimi/hwencoderx`. The workflow uses `GITHUB_TOKEN` for GHCR and the repository secrets `DOCKERHUB_TOKEN` and `TMDB_PROJECT_API_KEY` for Docker Hub and the application key. Documentation changes use a separate Pages workflow.

## Local development

Python 3.9+ for local development (the image uses Python 3.12). Install an appropriate FFmpeg build and GPU drivers separately.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
mkdir -p .data/input .data/output
export HWENCODERX_ADMIN_PASSWORD="$(openssl rand -hex 32)"
# Save the initial password before starting for the first time.
INPUT_DIR="$PWD/.data/input" OUTPUT_DIR="$PWD/.data/output" \
  .venv/bin/python -m uvicorn hwencoderx.app:app --host 127.0.0.1 --port 8098
```

All API requests except `POST /api/login` require a session, including loopback requests. Without a working GPU the diagnostic UI remains available, but scan/encoding are blocked. This allows hardware problems to be fixed from the interface.

## Validation

```sh
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
node --check hwencoderx/static/app.js
node tests/test_gpu_ui.cjs
```

The unit tests cover no-GPU enforcement, unsafe paths/symlinks, queue deduplication, changing sources, profile snapshots, restart recovery, existing outputs, audio/subtitle preservation checks, unsupported DV profiles and safe NFO creation.

`tests/generate_gpu_fixtures.sh` and `tests/remote_*` are lab scripts for the isolated LXC deployment, not a general installer. Most use synthetic fixtures; `remote_real_library.py` is an explicit opt-in real-media regression requiring the authorized dataset and earlier validation report. It is not a general-purpose scan script. See [VALIDATION.md](VALIDATION.md) for the validation results.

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

An operative GPU is required for the application. Video recompression and conversion decode, filter and encode through validated GPU paths. Some accelerator APIs require frame transfers through RAM. Direct packet copy and HDR metadata extraction/remux do not decode or encode the video and do not consume a GPU encoding slot. Unsupported operations are blocked before publication.

The tested devices are Intel Alder Lake, NVIDIA Quadro P1000 and AMD Radeon 680M. Each installation probes codecs, bit depth, VBR, HDR-to-SDR, scaling and the HEVC Dolby Vision 8.1/HDR10+ restoration path. The synthetic four-frame hybrid fixture verifies metadata and timing, while real-file checks cover 4K sources. Dolby Vision profile 7 FEL was tested with compressed video packet hashes unchanged in copy mode. Profile 5/7/other profiles remain outside the verified dynamic-HDR recompression path.

## Input rules and automatic quality

The conversion profile selects input containers, video codecs and dynamic ranges. An MKV container does not identify its video codec: content restrictions are checked with ffprobe. Rules apply to automatic discovery, manual scans and individual selection. Excluded files are not errors and can enter the queue after their format is enabled. Queued jobs recheck current input rules before encoding; running jobs finish. “Skip compliant videos” checks codec, resolution, depth, SDR and enabled filters, not perceptual quality.

Quality offers Automatic standard, Quality priority, Compression priority and Manual. Automatic modes use independent initial profiles for NVENC, QSV and VAAPI, adjusted by codec, resolution and FPS. Real samples required a separate Quadro P1000 profile because the initial generic profile grew both tested files. Jobs record their actual quantizer and profile version. The ordinary HEVC 4K HDR preservation profiles for Quadro P1000, Alder Lake-P and Radeon 680M use independently calibrated quality values. On Alder Lake-P the automatic unconstrained Dolby Vision profile prefers the verified VAAPI route. Automatic P1000 HDR CQ uses the source video rate as a peak budget to prevent the implicit NVENC bitrate ceiling from making different quality modes behave identically. Selecting Disabled with perceptual mode off activates the bitrate-reduction control, which can be replaced by an explicit bitrate or size limit. These modes estimate an initial quality setting. Filters remain neutral unless explicitly enabled. An optional compression limit calculates a video budget before encoding, with a peak bitrate and buffer margin. The GPU uses validated capped-quality control where supported, or bounded VBR with automatic quality priorities. For HEVC VBR, Intel QSV also uses a 24-frame lookahead, external bitrate control and adaptive I/B-frame and macroblock decisions on codec/depth combinations that pass the device rate and timestamp tests. The ordinary VBR route is retried during planning if the adaptive path fails for the actual source. Two short scenes validate the planned rate for long videos before the full encode starts. For standalone videos, the engine measures the final bitrate and size. Outputs that grow or increase the video bitrate are skipped. The ISO policy is described below. Full-file recoding is not repeated automatically. The size limit includes all retained tracks and muxing overhead (1 GB = 1024³ bytes). Scene samples use the selected scene bitrate or the full-file average video budget for a size limit. Full-file size is checked on the actual complete result.

### Automatic quality preservation targets

The automatic presets use calibrated initial values by codec, resolution and GPU. These loss limits guide calibration. Per-video scene testing requires perceptual mode. A candidate may cost more space when the stricter quality target requires it. Each pair below gives the maximum mean and 95th-percentile score loss from aligned original reference frames.

| Video class | Quality priority | Standard | Compression priority |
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

Enable perceptual mode within a conversion profile or individual rule and select Full HD, living-room 4K, close-viewed 4K, or a custom display. Each GPU has a starting profile for the search. Before encoding a complete file, the optimizer tests short scenes distributed over its duration. Coverage ranges from one sample for clips shorter than 12 seconds to six for videos of at least 90 minutes. Each accepted candidate is evaluated across all sampled scenes, with shorter windows on longer files to constrain analysis time. For complete-file conversion, the optimizer prioritizes scenes with the largest measured quality deficit and stops testing a candidate as soon as one scene fails, reusing the failed quality bound to guide the next trial. The optimizer adjusts quality in either direction to reach the display's perceptual target while reducing storage. The objective is the loss from the actual aligned original reference, including its full score on the extended 4K@3H scale. The mean and 95th-percentile loss limits within each sampled scene are 3.5/7 for Full HD SDR and 5/9 for Full HD HDR, 6/9 for living-room 4K SDR and 7.5/11 for living-room 4K HDR, and 3/6 for close-viewed 4K SDR and 4/8 for close-viewed 4K HDR. These are operational quality targets for local libraries, not predictions of an individual viewer’s detection threshold. When perceptual mode is active, it chooses its own initial setting. The interface disables the separate quality and compression controls. For independent perceptual analysis on a 4K display, HWEncoderX simulates playback at 4K even for a 1080p source. This only changes the analysis raster. The original resolution setting keeps the video at its source dimensions. Recompression and HDR preservation retain original resolution.

Open a file and choose **Probar ajustes** to compare an original video-only fragment against one editable output profile. Both clips are downloadable. Optional analysis tests hardware-specific quality on short scenes within a 90-second budget. The score is measured against aligned reference frames and is an estimate. Candidate encodes are measured across the complete selected fragment. NVENC CQ trials without an explicit user compression limit use the reference video bitrate as a peak ceiling to prevent the driver from silently imposing a preset ceiling. The measured ceiling is reused when applying a preview. For a preview, the optimizer first looks for candidates that save space and reach the quality target, then prefers the best measured saving candidate if the target cannot be reached. The comparator can show a larger sample when no tested candidate saves space. The result reports the measured savings and quality separately. The user can apply the measured setting to the full conversion without repeating the analysis. For standalone videos, automatic perceptual conversions require both the quality target and a smaller output.

For Blu-ray and UHD ISO titles, the first matching profile controls the operation. Convert encodes the selected codec, Recompress re-encodes with the original codec, and Keep video copies the original video with the selected tracks. A verified ISO encode is published even when it exceeds the original size or misses a quality or compression target. The job reports the actual outcome. Perceptual analysis prefers a smaller result that meets the quality target, then a result meeting the target without savings. When none meets the target, it selects the best measured quality among smaller candidates, or among all measured candidates if none saves space.

The Docker image builds a SHA-256-pinned VMAF revision (`159f2da61118d3b9f20f0ae39cf6bfa7a6057a82`) with SDR and HDR v1 models. HDR preservation compares the compatible HDR base signal and retains the existing separate metadata and timing verification. Dolby Vision 8.1 and HDR10+ preservation still require a verified HEVC/MKV route; DV-to-SDR compares the selected GPU-rendered SDR rendition. The interface disables quality and compression controls during independent perceptual analysis. Fixed-profile measurements use a source-limited comparison canvas. Both reference and candidate use the same analysis raster. Lower-resolution candidates are fitted to the same canvas to assess detail loss. The SDR 4K 3H model has a score range up to 110. For each frame, HWEncoderX subtracts the candidate score from the full reference score and floors negative differences at zero. Each scene must meet both the mean and the 95th-percentile limits. The result records the viewing model, analysis raster, sample score, reference score, quality target, selected resolution, quantizer and analysis duration.

Automatic depth retains 10-bit precision for high-depth HEVC/AV1 sources only on GPUs that pass an actual p010le encode. H.264 uses 8 bits. An incompatible path is blocked; encoding never falls back to CPU.

In Files, generate a sample of up to 45 seconds in the output folder. Samples have separate records and are excluded from savings totals. Review representative dark, grainy and high-motion content before processing a whole collection.

## Processed media and catalogue

Processed includes poster/list views, search, series/season groups, technical details, result downloads, retained versions and catalogue matching. Without a catalogue it uses parsed filenames and local video thumbnails. Each sample remains separate. Re-encoding creates an exclusive filename and preserves previous results.

The dashboard reports **net size reduction**, not freed disk space. It counts one available complete result per original. Samples, retries, earlier versions and missing outputs do not inflate totals. Growing files subtract from the total; a negative total is labeled **Net increase**. Missing results have a separate filter. Originals are always preserved, and Docker mounts input read-only.

The official image includes the project key for TMDB. For a local build, configure your own TMDB key in Settings. Settings stores the key in `/config/providers.json` with mode 0600, outside media folders. A saved UI key takes precedence over environment credentials. Test the connection before matching content. Data and posters come from [TMDB](https://www.themoviedb.org/). This product uses the TMDB API but is not endorsed or certified by TMDB.

Select the language from the top bar. The browser remembers the choice, and TMDB searches and display metadata use that language. The server caches translated titles and descriptions separately from confirmed matches. Changing the interface language preserves existing paths, sidecars and track preferences.

In review mode, confirm a match and choose when to export NFO and artwork or organize the output. Automatic identification uses verified IDs or a unique exact normalized title and year. It organizes confirmed matches and exports sidecars. Ambiguous results require review. Episode NFO uses `episodedetails` with season, episode, show title and episode ID. Compatible media libraries can read the local NFO and images alongside the video.

AI is optional and disabled by default. A configured Chat Completions provider can interpret difficult filenames for a TMDB search; catalogue details and artwork come from the verified match. AI/catalogue failures do not invalidate a verified video.

The model selector requests the provider’s HTTPS `/models` catalogue when the AI settings open or the user refreshes the list. The server reuses the saved key only for the same base URL. Listing models sends no filenames and leaves the saved provider intact. Manual entry remains available for providers without a catalogue.

Example Docker host folders:

```dotenv
INPUT_PATH=/media/input
OUTPUT_PATH=/media/output
MEDIA_GID=100
```

The configured group needs write access to output. There is no need to change permissions throughout the media collection. Input/output must be independent; existing outputs are never overwritten.

## Output container and range

Output video now separates container (MKV/MP4), codec, dynamic range and maximum resolution. MP4 accepts copied AAC/AC3/EAC3/MP3/ALAC and mov_text subtitles in the validated policy. An incompatible audio/subtitle track produces a request to use MKV; the application never converts or discards audio to force MP4. MP4 HEVC uses hvc1 and faststart.

Color modes are SDR conversion; preserve SDR/HDR10/HLG and validated Dolby Vision 8.1/HDR10+ in MKV; and explicit HDR10 extraction from HDR10/HDR10+ or a Dolby Vision 8.1 HDR10-compatible base without an enhancement layer. The explicit HDR10 mode drops DV/HDR10+ dynamic metadata and verifies static HDR metadata, PQ/BT.2020 and 10 bits. DV 5, DV 7, other 8.x compatibility IDs and unknown-profile DV cannot use this HDR10 extraction route.

Selecting a resolution cap enables only SDR. The UI selects SDR and disables preservation choices. The API and engine independently reject incompatible combinations. Returning to original resolution re-enables compatible range choices. HDR preservation requires neutral image filters, HEVC and automatic/10-bit depth. Dolby Vision 8.1 and HDR10+ preservation use the original resolution and presentation timestamps. The app extracts, reinserts and verifies dynamic metadata on supported MKV paths. Copy mode preserves the complete original bitstream, including profile 7 FEL.

NVENC admission uses reported free VRAM and a conservative surface estimate to avoid assigning large/10-bit jobs to a busy NVIDIA card when another GPU can perform them. Estimates are not an allocation guarantee; output verification remains mandatory. No external GPU workload is stopped by the application.

## Catalogue access

Both official images include the HWEncoderX application key for catalogue searches, metadata and artwork lookup. The server queries TMDB in the selected language and caches images and translated records. The API reports whether TMDB is configured without returning the key. Administrators can override the default through the environment.

The shared key is public to anyone who can download the image. It belongs to the project and is separate from individual credentials. The release build uses a BuildKit secret to provide the key without storing its value in Git. The default local build omits the key. Release maintainers can build the official image with the project key stored outside the source tree.

```sh
docker buildx build --load --target distribution --no-cache-filter distribution \
  --secret id=tmdb_project_api_key,src=/path/to/project-key \
  --tag macrimi/hwencoderx:4.0 .
```

The default Compose service uses the bundled key unless you save a key in Settings or add the optional [Compose overlay](compose.tmdb.yaml). If you previously supplied `TMDB_API_KEY` or `TMDB_ACCESS_TOKEN` through Compose, move your key to Settings or use the overlay for your token before recreating the container. A saved key takes precedence over the token.

Custom deployments can pass `TMDB_API_KEY` or `TMDB_ACCESS_TOKEN` directly to the application process. The default `compose.yaml` omits both variables.

Keep the token file outside the source tree. Grant the container user (UID 10001) read access to that file. Set `TMDB_TOKEN_PATH` to its absolute path and use the 4.0 image with the overlay.

```sh
docker compose -f compose.yaml -f compose.tmdb.yaml up -d --no-build
```

For NVIDIA, add `-f compose.nvidia.yaml` before `up`. For local builds, replace `--no-build` with `--build`. To rotate the token, replace the file and recreate the container with `--force-recreate`. Verify access in Settings. The repository contains no project keys.

See the [TMDB application authentication guide](https://developer.themoviedb.org/docs/authentication-application) and [Docker Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/).

## Capabilities per physical GPU and encoder

Supported features are measured per device and encoder route, not assumed from NVIDIA/Intel/AMD branding. Eight/ten-bit codec probes are followed by a packaged, generated four-frame HDR10 fixture: the output must preserve static HDR metadata or correctly produce SDR. A passing NVIDIA route can enable HDR preservation automatically; an Intel route that fails the same check is disabled. Driver/FFmpeg changes are picked up on startup or “Comprobar GPU”.

The GPU disclosure distinguishes Compatible, Route failed, Temporarily unavailable, Not validated, Disabled by policy and Not implemented. An out-of-memory result does not mark the GPU permanently incompatible; loss of HDR metadata is explained as a route/software result. Dolby Vision 8.1/HDR10+ preservation is independently tested on each device. The native static HDR probe is distinct from verified MKV metadata restoration.

Profile codec, ten-bit and HDR choices follow the selected GPU/backend. Automatic mode offers the union of compatible devices and schedules by each source's requirements; pinning a device restricts the controls accordingly. The UI retains disabled choices with explanations and does not silently replace a saved HDR choice with SDR. The explicit resolution-to-SDR product rule still applies.

The tiny fixture tests metadata/encoding behavior only: it does not certify maximum dimensions, every DV profile, image quality, throughput or sufficient VRAM for a particular file. Per-job validation remains mandatory. See `hwencoderx/probes/README.md` for provenance.

HDR-to-SDR conversion and HDR preservation are independent. A GPU may pass tone mapping while its encoder fails to retain HDR static metadata. On the tested P1000, tone mapping passed the probes while native static HDR metadata retention failed. MKV metadata restoration has a separate verification path.
