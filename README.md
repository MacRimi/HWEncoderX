<p align="center">
  <img src="images/HWEncoderX-main.png" alt="HWEncoderX — GPU-accelerated video transcoding">
</p>
<h1 align="center">HWEncoderX</h1>
<p align="center">
  GPU-accelerated video conversion for your own media library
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
  <a href="#upgrade-to-hwencoderx-40">Upgrade from v3</a> ·
  <a href="TECHNICAL.md">Technical reference</a> ·
  <a href="docs/validacion-perfiles-gpu.en.md">GPU benchmarks</a>
</p>

**[Perceptual mode](https://macrimi.github.io/HWEncoderX/en/modo-perceptual/)** uses your screen size and viewing distance to guide compression. HWEncoderX tests several GPU settings on scenes from your video and uses VMAF to compare each result with the original. It looks for the smallest file that meets both quality limits.

Run HWEncoderX on Docker or as a native LXC with ProxMenux OCI manager Apps. Choose a video or an unencrypted Blu-ray or UHD ISO, compare a sample and start a job from your browser. The server verifies each result and writes it to a separate output folder. Your originals stay in place.

![HWEncoderX Activity view with two GPUs processing video and one job waiting](images/workspace-v4.png)

*Activity with example jobs. The size reduction shows the difference between originals and outputs. The originals still occupy disk space.*

## What you can do

| Task | How it works |
| --- | --- |
| Convert H.264 to H.265 | Select HEVC, retain the original resolution and choose which audio and subtitle tracks to keep. |
| Recompress a large 4K file | Keep the source codec and select a quality preset, a bitrate or size target, or perceptual analysis. |
| Keep the video stream | Copy the encoded video and filter tracks without re-encoding. |
| Process a disc image | Select titles from an unencrypted ISO. HWEncoderX can identify episodes and group them by series and season. |
| Compare before encoding | Play the same scene in both versions and check bitrate, size and image detail. |
| Organize the library | Match titles with TMDB, cache artwork and export NFO files. Review ambiguous matches in **Processed**. |
| Follow jobs remotely | Enable Telegram notifications with artwork and savings. A batch of ISO titles produces one summary. |

The interface supports English, Spanish, German, French, Italian, Portuguese, Slovak and Swedish. The browser remembers the selected language and uses it for TMDB searches and display metadata.

## Quick start

Choose [Docker Compose](#docker-compose), [docker run](#docker-run) or [ProxMenux OCI manager Apps](#proxmenux-oci-manager-apps). Both registries publish the same Linux amd64 image under the `latest` tag. HWEncoderX tests Intel Quick Sync, NVIDIA NVENC and VAAPI on the available hardware. Each physical GPU can run one video job at a time.

| Registry | Image |
| --- | --- |
| Docker Hub | `macrimi/hwencoderx:latest` |
| GitHub Container Registry | `ghcr.io/macrimi/hwencoderx:latest` |

The commands below use Docker Hub. To use GHCR, substitute its image reference in `HWENCODERX_IMAGE`, the `docker run` command or the ProxMenux Compose definition.

For Docker, use a Linux host with a supported GPU and its driver. For `docker run`, start in a new directory. For Compose, first clone the project to get [compose.yaml](compose.yaml) and [compose.nvidia.yaml](compose.nvidia.yaml).

```sh
git clone https://github.com/MacRimi/HWEncoderX.git
cd HWEncoderX
```

For either Docker method, prepare the folders and set the initial administrator password once.

```sh
mkdir -p data/input data/output data/config
sudo chown 10001:10001 data/output data/config
(umask 077; set -C; printf 'HWENCODERX_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
```

Sign in as `admin` with the password in `.env`. If the file already exists, add `HWENCODERX_ADMIN_PASSWORD` manually for the first start. Use 8–256 characters. The examples publish port 8098 on localhost. To connect from another computer, use the server’s LAN address in place of `127.0.0.1`. For access outside the LAN, use HTTPS through a reverse proxy.

Mount your originals read-only at `/input`, keep `/output` separate and preserve `/config` across upgrades. UID 10001 needs write access to the last two directories. For NAS storage, check the mount before starting and use the actual paths in `INPUT_PATH` and `OUTPUT_PATH` for Compose or in the `--volume` arguments for `docker run`.

### Docker Compose

Add `HWENCODERX_IMAGE=macrimi/hwencoderx:latest` to `.env`. See [.env.example](.env.example) for `BIND_ADDRESS` and the other settings. Set `RENDER_GID` and `VIDEO_GID` to the numeric device groups on your host and `MEDIA_GID` to the group that can read the original files.

**Intel or AMD**

```sh
docker compose pull
docker compose up -d --no-build
```

**NVIDIA with Intel or AMD**

Install NVIDIA Container Toolkit, configure the NVIDIA runtime and generate a CDI specification on the Docker host. This overlay also exposes `/dev/dri`. For a host without `/dev/dri`, use the NVIDIA `docker run` command below. See the [NVIDIA setup notes](TECHNICAL.md#docker-on-linux) for Proxmox LXC.

```sh
docker compose -f compose.yaml -f compose.nvidia.yaml pull
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --no-build
```

### docker run

Run one of these commands from the directory containing `.env` and `data/`. The Intel and AMD example uses `/dev/dri/renderD128`. Adjust the device and group IDs for your host.

**Intel or AMD**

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
  --cpus 2 --memory 2g --pids-limit 256 \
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
  --cpus 2 --memory 2g --pids-limit 256 \
  macrimi/hwencoderx:latest
```

### ProxMenux OCI manager Apps

On Proxmox VE 9.1 or later, [OCI manager Apps](https://proxmenux.com/en/docs/oci-manager/) can install the image as a native LXC. Follow the [ProxMenux installation steps](docs/guia-hwencoderx.en.md#proxmenux-oci-manager-apps) to import the custom Compose definition, set the initial password, mount the folders and assign the GPU.

Open [http://127.0.0.1:8098](http://127.0.0.1:8098) for local Docker access or use the LXC’s IP address on port 8098 for ProxMenux. Sign in as `admin` and select **GPU acceleration → Check GPU**.

### Administrator accounts

In **Settings → Administrators**, select **Change password** next to your username. Enter the new password twice and save. This signs out every session for that account. You can also add other administrators and remove their accounts. Use **Sign out** in the sidebar to end your own session.

The first start creates `/config/admins.json` with password hashes. Keep this file when upgrading. Once it exists, the application ignores the initial password in `.env`. You can remove that entry from the file after setup.

### Build from source

To build locally from the [Dockerfile](Dockerfile), use the [Linux build instructions](TECHNICAL.md#docker-on-linux). For Intel or AMD, use the base configuration.

```sh
docker compose up -d --build
```

For NVIDIA, include the overlay.

```sh
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --build
```

## Upgrade to HWEncoderX 4.0

**From 3.0** — If your old installation uses `:latest`, pause automatic updates until you have prepared the new configuration. To stay on v3, select `macrimi/hwencoderx:3.0` in the old deployment.

1. Save your old Compose file or launch command and record the paths mounted at `/input` and `/output`. Let the current job finish, then stop v3 with `docker compose stop` in its project directory or `docker stop hwencoderx` for the original `docker run` example.
2. Set up 4.0 in a new directory using [Quick start](#quick-start). Reuse the originals as read-only input. Choose a separate output folder outside the input tree. If v3 used a single folder for both, select a new output folder and exclude existing `_HEVC` copies from input. Create a persistent `/config` mount and set `HWENCODERX_ADMIN_PASSWORD` for the first start.
3. Use the new Compose files with `HWENCODERX_IMAGE=macrimi/hwencoderx:latest` and the correct GPU settings. For [docker run](#docker-run), choose a different name such as `hwencoderx-v4` if you keep the old container.
4. Open port 8098, sign in and check the GPU. Recreate your conversion rules in **Conversion profile** and configure Telegram in **Settings**. Test a file before enabling automatic mode.

To roll back, stop 4.0 and restart the original container with `docker compose start` in the old project or `docker start hwencoderx`. Keep the old image and settings until you have verified the new installation.

**From an earlier 4.0 image** — Finish active jobs, stop the service and back up the entire `/config` volume. Keep your paths and GPU settings. If you previously signed in with a shared key, replace `HWENCODERX_TOKEN` with `HWENCODERX_ADMIN_PASSWORD` in your deployment and set a new password before starting the new image. Use the updated [Compose files](#docker-compose), recreate the [docker run](#docker-run) container with the same mounts or edit the environment in OCI manager Apps before updating. Sign in as `admin`. If `/config/admins.json` already exists, keep your current accounts.

## TMDB access

Both official images include the shared HWEncoderX application key for TMDB. Everyone can look up films and episodes and download artwork without a personal TMDB account or API key. In **Settings → Catalogue and metadata**, use **Check connection** to verify access. The key field appears only when the server has no configured access.

For a local build from source, enter a TMDB application key in **Settings**. The [technical reference](TECHNICAL.md#catalogue-access) explains how to use a custom credential.

## Your first conversion

1. Open **GPU acceleration** and check that your GPU supports HEVC.
2. In **Conversion profile**, add a rule for MKV files with H.264 video. Select **Convert video**, HEVC, MKV and original resolution. Choose your audio and subtitle languages.
3. In **Files**, refresh the folder and choose a video. Compare a scene with **Test settings** or start the job with **Process**.
4. Follow progress in **Activity**. Open the completed row to inspect the output, including the actual savings and retained tracks.

Rules run from top to bottom. The first matching rule wins. Automatic mode checks for new files every 30 seconds. Turning it off stops discovery while queued jobs continue.

## Quality, size and HDR

For a 1080p movie on a 4K TV, choose your viewing distance and keep the original resolution. HWEncoderX simulates 4K playback for the comparison and keeps the file at 1080p. The [interactive viewing guide](https://macrimi.github.io/HWEncoderX/en/modo-perceptual/) shows how the display changes the model and the quality limits.

The three automatic presets use device-specific settings. A sample measures one scene, so actual savings vary across a full movie.

For standalone video conversions, HWEncoderX skips a result that grows or raises the video bitrate. ISO encoding follows the selected operation and reports missed size or quality targets alongside the verified result. **Keep video** is the explicit choice for copying the original bitstream.

HDR preservation requires a compatible, verified path. Dolby Vision 8.1 and HDR10+ preservation use 10-bit HEVC in MKV. See the [technical reference](TECHNICAL.md#color-support-and-limits) for supported formats.

The [test bench](docs/validacion-perfiles-gpu.en.md) covered three GPUs across two systems. The main system used an NVIDIA Quadro P1000 and Intel Alder Lake-P GT1 (UHD Graphics). The second system used an AMD Rembrandt Radeon 680M.

## Development

- [Contributing](CONTRIBUTING.md) · [Security policy](SECURITY.md)
- [Technical reference](TECHNICAL.md) · [Validation history](VALIDATION.md)
- [Legacy v3 instructions](docs-legacy-v3.md) · [Docker builds by version](dockerfiles/)

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests
node tests/test_gpu_ui.cjs
```

To preview the website, install `requirements-docs.txt` and run `python -m mkdocs serve`. The [Pages workflow](.github/workflows/pages.yml) publishes the documentation. The [container workflow](.github/workflows/container.yml) builds once and pushes the same image to GHCR and Docker Hub on changes to the runtime on `main`.

## License and credits

[MIT](LICENSE) · Original project by MacRimi. [Jellyfin FFmpeg](https://github.com/jellyfin/jellyfin-ffmpeg), VMAF and the other bundled tools retain their own licenses.

HWEncoderX uses the [TMDB](https://www.themoviedb.org/) API for catalogue data and artwork. TMDB does not endorse or certify this project. Catalogue access is optional.

## ⭐ Support the Project

If **HWEncoderX** is useful to you, the simplest way to support it is a ⭐ on [GitHub](https://github.com/MacRimi/HWEncoderX). It really helps others discover the project.

If you want to go a step further, a coffee on Ko-fi keeps development going.

<p>
  <a href="https://ko-fi.com/G2G313ECAN">
    <img src="https://img.shields.io/badge/Support%20on-Ko--fi-FF5E5B?style=for-the-badge&amp;logo=ko-fi&amp;logoColor=white" alt="Support on Ko-fi" />
  </a>
</p>
