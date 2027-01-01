<p align="center">
  <img src="https://raw.githubusercontent.com/MacRimi/HWEncoderX/main/images/HWEncoderX-main.png" alt="HWEncoderX — GPU-accelerated video transcoding">
</p>
<h1 align="center">HWEncoderX</h1>
<p align="center">
  GPU video conversion and recompression with VMAF-based perceptual quality control
</p>
<p align="center">
  <a href="https://hub.docker.com/r/macrimi/hwencoderx"><img src="https://img.shields.io/docker/pulls/macrimi/hwencoderx.svg?color=94398d&amp;labelColor=555555&amp;logoColor=ffffff&amp;style=for-the-badge&amp;label=pulls&amp;logo=docker" alt="Docker Pulls"></a>
  <a href="https://github.com/MacRimi/HWEncoderX"><img src="https://img.shields.io/github/stars/MacRimi/HWEncoderX?color=94398d&amp;labelColor=555555&amp;logoColor=ffffff&amp;style=for-the-badge&amp;label=GitHub%20stars&amp;logo=github" alt="GitHub Stars"></a>
  <a href="https://hub.docker.com/r/macrimi/hwencoderx"><img src="https://img.shields.io/docker/image-size/macrimi/hwencoderx/latest?style=for-the-badge&amp;color=94398d&amp;labelColor=555555&amp;logoColor=ffffff&amp;logo=docker" alt="Docker Image Size"></a>
  <a href="https://github.com/macrimi/hwencoderx/blob/main/LICENSE"><img src="https://img.shields.io/github/license/macrimi/hwencoderx?style=for-the-badge&amp;color=94398d" alt="GitHub License"></a>
</p>
<p align="center">
  <a href="https://macrimi.github.io/HWEncoderX/">Documentation</a> ·
  <a href="https://hub.docker.com/r/macrimi/hwencoderx">Docker Hub</a> ·
  <a href="https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx">GHCR</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#update-hwencoderx">Update HWEncoderX</a> ·
  <a href="https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md">Technical reference</a> ·
  <a href="https://github.com/MacRimi/HWEncoderX/blob/main/docs/validacion-perfiles-gpu.en.md">GPU benchmarks</a>
</p>

**[Perceptual mode](https://macrimi.github.io/HWEncoderX/en/modo-perceptual/)** uses VMAF to tune conversion and recompression for your screen and viewing distance. The GPU encodes scenes from your video at several settings. HWEncoderX compares each sample with the original and looks for the setting that saves the most space while meeting both quality limits.

Run HWEncoderX on Docker or as a native LXC with ProxMenux OCI manager Apps. Choose a video or an unencrypted Blu-ray or UHD ISO, compare a sample and start a job from your browser. The server verifies each result and writes it to a separate output folder. Your originals stay in place.

![HWEncoderX Activity view with two GPUs processing video and one job waiting](https://raw.githubusercontent.com/MacRimi/HWEncoderX/main/images/workspace-v4.png)

*Activity with example jobs. The size reduction is the difference between originals and outputs. The originals still take up disk space.*

## What you can do

| Task | How it works |
| --- | --- |
| Convert H.264 to H.265 | Select HEVC, retain the original resolution and choose which audio and subtitle tracks to keep. |
| Convert to AV1 | Select AV1 for higher compression. It needs a GPU that can encode AV1: Intel Arc or Core Ultra, NVIDIA RTX 40 or later, or AMD Radeon RX 7000 or later. |
| Recompress a large 4K file | Keep the source codec and select a quality preset, a bitrate or size target, or perceptual analysis. |
| Keep the video stream | Copy the encoded video and filter tracks without re-encoding. |
| Process a disc image | Select titles from an unencrypted ISO. HWEncoderX can identify episodes and group them by series and season. |
| Compare before encoding | Play the same scene in both versions and check bitrate, size and image detail. |
| Organize the library | Match titles with TMDB, cache artwork and export NFO files. Review ambiguous matches in **Processed**. |
| Follow jobs remotely | Enable Telegram notifications with artwork and savings. A batch of ISO titles produces one summary. |

The interface supports English, Spanish, German, French, Italian, Portuguese, Slovak and Swedish. The browser remembers the selected language and uses it for TMDB searches and display metadata.

## Quick start

Choose [Docker Compose](#docker-compose), [docker run](#docker-run) or [ProxMenux OCI manager Apps](#proxmenux-oci-manager-apps). Both registries publish the same Linux amd64 image under the `latest` tag. HWEncoderX tests Intel Quick Sync, NVIDIA NVENC and VAAPI on the available hardware. Each physical GPU runs one video job at a time, and by default all GPUs work in parallel. You can limit the number of simultaneous jobs, choose which GPUs each rule uses or reserve a GPU for something else.

| Registry | Image |
| --- | --- |
| Docker Hub | `macrimi/hwencoderx:latest` |
| GitHub Container Registry | `ghcr.io/macrimi/hwencoderx:latest` |

The commands below use Docker Hub. To use GHCR, substitute its image reference on the `image:` line or in the `docker run` command. The ProxMenux catalog selects the image for you.

On both Docker and ProxMenux, the web interface starts without a GPU. You can sign in, browse files, configure the app and use **Keep video**. Converting and recompressing require a compatible GPU. For either Docker method, create a directory on your Linux server and prepare the folders and initial administrator password there.

```sh
mkdir -p ~/hwencoderx
cd ~/hwencoderx
mkdir -p data/input data/output data/config
sudo chown 10001:10001 data/output data/config
(umask 077; set -C; printf 'HWENCODERX_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
```

Sign in as `admin` with the password in `.env`. If the file already exists, add `HWENCODERX_ADMIN_PASSWORD` manually for the first start. Use 8–256 characters. The examples publish port 8098 on localhost. To connect from another computer, use the server’s LAN address in place of `127.0.0.1`. For access from outside the LAN, use HTTPS through a reverse proxy and set `HWENCODERX_SECURE_COOKIES=1`. From then on, you can only sign in over HTTPS.

Mount your originals read-only at `/input`, keep `/output` separate and preserve `/config` across upgrades. UID 10001 needs write access to the last two directories. For NAS storage, check the mount before starting and use the actual paths in `INPUT_PATH` and `OUTPUT_PATH` for Compose or in the `--volume` arguments for `docker run`.

### Docker Compose

Save **one** of the examples below as `compose.yaml` next to `.env`. The defaults use `./data/input` for originals and `./data/output` for results. Set `MEDIA_GID` to the group that can read the originals. Set `BIND_ADDRESS` to your server’s LAN IP if you want to open the panel from another computer.

For example, to use existing media folders, add these lines to `.env` and replace the paths with yours.

```dotenv
INPUT_PATH=/srv/media/originals
OUTPUT_PATH=/srv/media/converted
```

**Intel Quick Sync or AMD VAAPI** — Set `RENDER_GID` and `VIDEO_GID` in `.env` to the group IDs of your render and card devices. Run `stat -c '%n %g' /dev/dri/*` on the host to find them.

```yaml
services:
  hwencoderx:
    image: macrimi/hwencoderx:latest
    restart: unless-stopped
    stop_grace_period: 40s
    init: true
    cpus: ${HWENCODERX_CPUS:-2.0}
    mem_limit: ${HWENCODERX_MEMORY:-2g}
    pids_limit: 512
    ports:
      - "${BIND_ADDRESS:-127.0.0.1}:8098:8098"
    environment:
      HWENCODERX_ADMIN_PASSWORD: ${HWENCODERX_ADMIN_PASSWORD:-}
      HWENCODERX_SECURE_COOKIES: ${HWENCODERX_SECURE_COOKIES:-}
      FORWARDED_ALLOW_IPS: ${FORWARDED_ALLOW_IPS:-127.0.0.1}
      INPUT_LABEL: ${INPUT_PATH:-/input}
      OUTPUT_LABEL: ${OUTPUT_PATH:-/output}
    devices:
      - /dev/dri:/dev/dri
    group_add:
      - "${RENDER_GID:-993}"
      - "${VIDEO_GID:-44}"
      - "${MEDIA_GID:-100}"
    volumes:
      - ./data/config:/config
      - ${INPUT_PATH:-./data/input}:/input:ro
      - ${OUTPUT_PATH:-./data/output}:/output
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"
```

**NVIDIA NVENC** — Install and configure NVIDIA Container Toolkit with the NVIDIA runtime and a generated CDI specification on the host.

```yaml
services:
  hwencoderx:
    image: macrimi/hwencoderx:latest
    restart: unless-stopped
    stop_grace_period: 40s
    init: true
    cpus: ${HWENCODERX_CPUS:-2.0}
    mem_limit: ${HWENCODERX_MEMORY:-2g}
    pids_limit: 512
    ports:
      - "${BIND_ADDRESS:-127.0.0.1}:8098:8098"
    runtime: nvidia
    environment:
      NVIDIA_VISIBLE_DEVICES: nvidia.com/gpu=all
      NVIDIA_DRIVER_CAPABILITIES: compute,video,utility,graphics
      HWENCODERX_ADMIN_PASSWORD: ${HWENCODERX_ADMIN_PASSWORD:-}
      HWENCODERX_SECURE_COOKIES: ${HWENCODERX_SECURE_COOKIES:-}
      FORWARDED_ALLOW_IPS: ${FORWARDED_ALLOW_IPS:-127.0.0.1}
      INPUT_LABEL: ${INPUT_PATH:-/input}
      OUTPUT_LABEL: ${OUTPUT_PATH:-/output}
    group_add:
      - "${MEDIA_GID:-100}"
    volumes:
      - ./data/config:/config
      - ${INPUT_PATH:-./data/input}:/input:ro
      - ${OUTPUT_PATH:-./data/output}:/output
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"
```

For a **mixed Intel/AMD and NVIDIA** host, save the [combined Compose example](https://raw.githubusercontent.com/MacRimi/HWEncoderX/main/docs/assets/compose/mixed.yaml) as `compose.yaml` and apply both GPU setup steps above. To start the **web interface without a GPU**, use the [web-only Compose example](https://raw.githubusercontent.com/MacRimi/HWEncoderX/main/docs/assets/compose/web.yaml).

Start the service from the directory containing your file.

```sh
docker compose pull
docker compose up -d
```

Open `http://127.0.0.1:8098` or the LAN address you configured. The examples allocate 2 CPU cores and 2 GB of memory. For several GPUs, you can increase `HWENCODERX_CPUS` and `HWENCODERX_MEMORY` in `.env`.

### docker run

Run one of these commands from the directory containing `.env` and `data/`. The Intel and AMD example uses `/dev/dri/renderD128`. Adjust the device and group IDs for your host.

**Intel or AMD**

To start without a GPU, omit the `--device` line and the two `--group-add` lines that reference `/dev/dri`. Keep the group for the input directory.

```sh
docker run -d --pull always --name hwencoderx --restart unless-stopped --init \
  --env-file .env -p 127.0.0.1:8098:8098 \
  --device /dev/dri:/dev/dri \
  --group-add "$(stat -c '%g' /dev/dri/renderD128)" \
  --group-add "$(stat -c '%g' /dev/dri/card0)" \
  --group-add "$(stat -c '%g' ./data/input)" \
  --volume "$PWD/data/input:/input:ro" \
  --volume "$PWD/data/output:/output" \
  --volume "$PWD/data/config:/config" \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --cpus 2 --memory 2g --pids-limit 512 \
  macrimi/hwencoderx:latest
```

**NVIDIA**

Use the NVIDIA runtime and CDI setup described above. For a mixed GPU system, add the Intel or AMD device and render group arguments from the first command.

```sh
docker run -d --pull always --name hwencoderx --restart unless-stopped --init \
  --env-file .env -p 127.0.0.1:8098:8098 \
  --runtime nvidia \
  --env NVIDIA_VISIBLE_DEVICES=nvidia.com/gpu=all \
  --env NVIDIA_DRIVER_CAPABILITIES=compute,video,utility,graphics \
  --group-add "$(stat -c '%g' ./data/input)" \
  --volume "$PWD/data/input:/input:ro" \
  --volume "$PWD/data/output:/output" \
  --volume "$PWD/data/config:/config" \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --cpus 2 --memory 2g --pids-limit 512 \
  macrimi/hwencoderx:latest
```

### ProxMenux OCI manager Apps

On Proxmox VE 9.1 or later, HWEncoderX is in the catalog of [OCI manager Apps](https://proxmenux.com/en/docs/oci-manager/), which installs it as a native LXC.

1. In the ProxMenux menu, open **OCI manager Apps (Technology Preview)**, choose **Search applications** and select HWEncoderX.
2. Choose **Install with default settings**. The installer asks for the folder with your originals, mounted read-only, and where to store the output.
3. Under **GPU for video processing**, choose Intel/AMD, NVIDIA or both. The NVIDIA option passes every NVIDIA card in the host to the container and needs the host driver and NVIDIA Container Toolkit. You can also start with **Web interface only (no GPU)**.
4. Note the address and the generated password for `admin` shown at the end.

In an unprivileged container, the application’s UID 10001 is UID 110001 on the Proxmox host. That user needs read access to the originals and write access to the output. The [user guide](https://github.com/MacRimi/HWEncoderX/blob/main/docs/guia-hwencoderx.en.md#proxmenux-oci-manager-apps) covers every step and the permissions.

To change the GPUs, memory or variables later, open **Manage installed OCI applications**, select HWEncoderX and choose **Modify: edit resources, network, paths and GPU**.

Open [http://127.0.0.1:8098](http://127.0.0.1:8098) for local Docker access or use the LXC’s IP address on port 8098 for ProxMenux. Sign in as `admin` and select **GPU acceleration → Check GPUs**.

### Administrator accounts

In **Settings → Administrators**, select **Change password** next to your username. Enter the new password twice and save. This signs out every session for that account. You can also add other administrators and remove their accounts. Use **Sign out** in the sidebar to end your own session.

The first start creates `/config/admins.json` with password hashes. Keep this file when upgrading. Once it exists, the application ignores the initial password in `.env`. You can remove that entry from the file after setup.

### Build from source

From a source checkout, use the repository’s Compose files to build locally from the [Dockerfile](https://github.com/MacRimi/HWEncoderX/blob/main/Dockerfile). Follow the [Linux build instructions](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md#docker-on-linux). For an Intel or AMD GPU, add `COMPOSE_FILE=compose.yaml:compose.dri.yaml` to `.env`.

```sh
docker compose up -d --build
```

For NVIDIA, include the overlay.

```sh
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --build
```

## Update HWEncoderX

Pause the queue and let the videos in progress finish. Updating keeps the settings, queue, accounts and videos. To return to an earlier image, restore the backup of `/config` made before the update.

- **ProxMenux.** Open **Manage installed OCI applications**, select HWEncoderX and choose **Update the image with the saved configuration**. ProxMenux makes a backup first and restores it if the new version does not start.
- **Docker Compose.** Back up `data/config`. From the directory containing your `compose.yaml`, run `docker compose pull` and `docker compose up -d`. If your existing installation uses additional Compose files, keep using the same files when updating.
- **docker run.** Back up `data/config`, remove the container and run the same command again.

<a name="upgrade-to-hwencoderx-40"></a>

**From 3.0 to 4.0** — If your old installation uses `:latest`, pause automatic updates until you have prepared the new configuration. To stay on v3, select `macrimi/hwencoderx:3.0` in the old deployment.

1. Save your old Compose file or launch command and record the paths mounted at `/input` and `/output`. Let the current job finish, then stop v3 with `docker compose stop` in its project directory or `docker stop hwencoderx` for the original `docker run` example.
2. Install HWEncoderX in a new directory using [Quick start](#quick-start). Reuse the originals as read-only input. Choose a separate output folder outside the input tree. If v3 used a single folder for both, select a new output folder and exclude existing `_HEVC` copies from input. Create a persistent `/config` mount and set `HWENCODERX_ADMIN_PASSWORD` for the first start.
3. Save the [Compose example for your hardware](#docker-compose) in the new directory. For [docker run](#docker-run), choose a different name such as `hwencoderx-v4` if you keep the old container.
4. Open port 8098, sign in and check the GPU. Recreate your conversion rules in **Conversion profile** and configure Telegram in **Settings**. Test a file before enabling automatic mode.

To roll back, stop the new container and restart the original container with `docker compose start` in the old project or `docker start hwencoderx`. Keep the old image and settings until you have verified the new installation.

**From an earlier 4.0 image** — Finish active jobs, stop the service and back up the entire `/config` volume. Keep your paths and GPU settings. If you previously signed in with a shared key, replace `HWENCODERX_TOKEN` with `HWENCODERX_ADMIN_PASSWORD` in your deployment and set a new password before starting the new image. Use the updated [Compose files](#docker-compose), recreate the [docker run](#docker-run) container with the same mounts or edit **Variables** under **Modify** in OCI manager Apps before updating. Sign in as `admin`. If `/config/admins.json` already exists, keep your current accounts.

## TMDB access

Both official images include the shared HWEncoderX application key for TMDB. You can look up movies and episodes and download artwork without a personal TMDB account or API key. In **Settings → Catalog and metadata**, use **Test connection** to verify access. The key field appears only when the server has no configured access.

For a local build from source, enter a TMDB application key in **Settings**. The [technical reference](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md#catalog-access) explains how to use a custom credential.

## Your first conversion

1. Open **GPU acceleration** and check that your GPU supports HEVC.
2. In **Conversion profile**, add a rule for MKV files with H.264 video. Select **Convert video**, HEVC, MKV and original resolution. Choose your audio and subtitle languages.
3. In **Files**, refresh the folder and choose a video. Compare a scene with **Test settings** or start the job with **Process**.
4. Follow progress in **Activity**. Open the completed row to inspect the output, including the actual savings and retained tracks.

Rules run from top to bottom. The first matching rule applies. Automatic mode checks for new files every 30 seconds. Turning it off stops discovery while queued jobs continue. **Scan folder** shows how many files will be examined and which profiles apply before adding anything.

## Queue and several GPUs

- **One video per GPU.** All enabled GPUs work at once. In **GPU acceleration** you can limit the number of simultaneous videos or reserve a card for another application. Each rule can use any GPU or only the ones you select.
- **Unresponsive GPUs.** If a card stops responding, its job returns to the queue and continues on another compatible GPU. The card is checked every few minutes and receives jobs again as soon as it responds.
- **Queue controls.** Pause and resume the queue, cancel everything that is waiting, or retry all failed jobs in one step. None of this interrupts the videos in progress.
- **Waiting jobs.** Jobs wait for free space or for a suitable GPU without holding back the others, and **Activity** shows the reason. The whole queue waits while the input folder is empty or not available, or the output folder does not respond. A typical conversion needs 1.2 times the size of the original in the output folder. HEVC in MKV that preserves HDR needs 3.5 times. Perceptual analysis also uses up to 5 GB in the container’s `/tmp`.
- **Restarts and power cuts.** Waiting jobs stay in the queue. Interrupted conversions start again in automatic mode. Otherwise they appear in **Issues**, ready to be retried.
- **Safe results.** A file appears in the output folder only after its duration, frames, tracks and HDR metadata have been checked. Existing files are never overwritten.

## Quality, size and HDR

[VMAF (Video Multi-Method Assessment Fusion)](https://github.com/Netflix/vmaf) is an open-source visual quality metric developed by Netflix with university researchers. Its models use viewer ratings to estimate how visible a change will be. HWEncoderX sets two limits for each sampled scene. The mean score loss tracks overall quality, while the 95th percentile helps catch losses in individual frames that the average can hide.

For a 1080p movie on a 4K TV, choose your viewing distance and keep the original resolution. HWEncoderX simulates 4K playback for the comparison and keeps the file at 1080p. The [interactive viewing guide](https://macrimi.github.io/HWEncoderX/en/modo-perceptual/) shows how the display changes the model and the quality limits.

Output can be H.264, HEVC or AV1. HWEncoderX tests each codec on your GPU and disables the ones it cannot encode; it never falls back to the CPU. Many GPUs play AV1 but cannot encode it. AV1 output does not preserve HDR. See [output codecs](https://macrimi.github.io/HWEncoderX/en/guia-hwencoderx/#output-codecs) for the GPUs each format needs.

The three automatic presets use device-specific settings. A sample measures one scene, so actual savings vary across a full movie.

For standalone videos, HWEncoderX skips a conversion that increases the file size or the video bitrate. If perceptual recompression finds no smaller H.265 encode within the quality limits, HWEncoderX can still copy the original video and remove excluded audio tracks. It saves that output only if the file is smaller. If all audio tracks are kept, it skips the file.

For ISO titles, HWEncoderX completes the selected encoding operation and reports missed size or quality targets alongside the verified result. Choose **Keep video** to copy the original video stream and filter the tracks.

Selected tracks are copied without re-encoding. In MKV, LPCM audio from Blu-ray and DVD is stored losslessly as standard PCM, and MP4 text subtitles become SRT. If a track does not fit the container, the job reports which one.

HDR preservation requires a compatible, verified path. Dolby Vision 8.1 and HDR10+ preservation use 10-bit HEVC in MKV. See the [technical reference](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md#color-support-and-limits) for supported formats.

The [test bench](https://github.com/MacRimi/HWEncoderX/blob/main/docs/validacion-perfiles-gpu.en.md) covered three GPUs in two systems. The main system used an NVIDIA Quadro P1000 and an Intel Alder Lake-P GT1 (UHD Graphics). The second system used an AMD Rembrandt Radeon 680M.

## Development

- [Contributing](https://github.com/MacRimi/HWEncoderX/blob/main/CONTRIBUTING.md) · [Security policy](https://github.com/MacRimi/HWEncoderX/blob/main/SECURITY.md)
- [Technical reference](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) · [Validation history](https://github.com/MacRimi/HWEncoderX/blob/main/VALIDATION.md)
- [Legacy v3 instructions](https://github.com/MacRimi/HWEncoderX/blob/main/docs-legacy-v3.md) · [Docker builds by version](https://github.com/MacRimi/HWEncoderX/tree/main/dockerfiles/)

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests
node tests/test_gpu_ui.cjs
```

Edits to this README on `main` are [published automatically to Docker Hub](https://github.com/MacRimi/HWEncoderX/actions/workflows/dockerhub-readme.yml).

To preview the website, install `requirements-docs.txt` and run `python -m mkdocs serve`. The [Pages workflow](https://github.com/MacRimi/HWEncoderX/blob/main/.github/workflows/pages.yml) publishes the documentation. The [container workflow](https://github.com/MacRimi/HWEncoderX/blob/main/.github/workflows/container.yml) builds once and pushes the same image to GHCR and Docker Hub on changes to the runtime on `main`.

## License and credits

[MIT](https://github.com/MacRimi/HWEncoderX/blob/main/LICENSE) · Original project by MacRimi. [Jellyfin FFmpeg](https://github.com/jellyfin/jellyfin-ffmpeg), VMAF and the other bundled tools retain their own licenses.

HWEncoderX uses the [TMDB](https://www.themoviedb.org/) API for catalog data and artwork. TMDB does not endorse or certify this project. Catalog access is optional.

## ⭐ Support the Project

If **HWEncoderX** is useful to you, the simplest way to support it is a ⭐ on [GitHub](https://github.com/MacRimi/HWEncoderX). It really helps others discover the project.

If you want to go a step further, a coffee on Ko-fi keeps development going.

<p>
  <a href="https://ko-fi.com/G2G313ECAN">
    <img src="https://img.shields.io/badge/Support%20on-Ko--fi-FF5E5B?style=for-the-badge&amp;logo=ko-fi&amp;logoColor=white" alt="Support on Ko-fi" />
  </a>
</p>
