<p align="center">
  <img src="images/logo-v4.svg" alt="" width="84">
</p>
<h1 align="center">HWEncoderX 4.0</h1>
<p align="center">
  GPU-accelerated video conversion for your own media library
</p>
<p align="center">
  <a href="https://macrimi.github.io/HWEncoderX/">Documentación en español</a> ·
  <a href="https://macrimi.github.io/HWEncoderX/en/">English guide</a> ·
  <a href="https://hub.docker.com/r/macrimi/hwencoderx">Docker Hub</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="TECHNICAL.md">Technical reference</a> ·
  <a href="docs/validacion-perfiles-gpu.md">GPU benchmarks</a>
</p>

HWEncoderX runs on a Linux server with Docker Compose. Pick a video or an unencrypted Blu-ray or UHD ISO from a mounted input folder, compare a sample and start a job from your browser. The server verifies each result and writes it to a separate output folder. Your originals stay in place.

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

Use a Linux host with Docker Compose, a supported GPU and its driver. HWEncoderX tests Intel Quick Sync, NVIDIA NVENC and VAAPI routes on the installed hardware. Available codecs and HDR options depend on the probe results. Each physical GPU can run one video job at a time.

```sh
git clone https://github.com/MacRimi/HWEncoderX.git
cd HWEncoderX
cp .env.example .env
openssl rand -hex 32
stat -c '%g' /dev/dri/renderD128
mkdir -p data/input data/output data/config
sudo chown 10001:10001 data/output data/config
```

Set `HWENCODERX_TOKEN` in `.env` to the generated value. Set `RENDER_GID` to the device group and verify `VIDEO_GID`. The default folders are `data/input` and `data/output`. To use a NAS, set `INPUT_PATH` and `OUTPUT_PATH` to separate mounted directories and check that the mount is ready before starting Docker. UID 10001 needs read access to input and write access to output and configuration.

**Docker Hub · Linux amd64**

Set `HWENCODERX_IMAGE=macrimi/hwencoderx:4.0` in `.env`. Keep the version explicit when migrating from 3.0. Use the same Compose files for Intel, AMD and NVIDIA.

```sh
docker compose pull
docker compose up -d --no-build
```

For NVIDIA, add `-f compose.yaml -f compose.nvidia.yaml` after `docker compose` in both commands. The [Dockerfile](Dockerfile) also supports local builds.

**Build locally for Intel or AMD**

```sh
docker compose up -d --build
```

**Build locally for NVIDIA** with NVIDIA Container Toolkit, the NVIDIA runtime and a CDI specification on the Docker host. See the [NVIDIA setup notes](TECHNICAL.md#docker-on-linux) for mixed GPU systems and Proxmox LXC.

```sh
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --build
```

Open [http://127.0.0.1:8098](http://127.0.0.1:8098) on the host and enter the token. Set `BIND_ADDRESS` to a LAN interface for access from another machine. Use an HTTPS reverse proxy for access over untrusted networks.

## TMDB access

The official Docker Hub image `macrimi/hwencoderx:4.0` includes the shared HWEncoderX application key for TMDB. Everyone can look up films and episodes and download artwork without a personal TMDB account or API key. In **Settings → Catalogue and metadata**, use **Check connection** to verify access. The key field appears only when the server has no configured access.

If you pulled the original 4.0 image, set `HWENCODERX_IMAGE=macrimi/hwencoderx:4.0` and run the two [Docker Hub commands](#quick-start) again to get the updated image. A local build from source requires an administrator to configure access. Use a TMDB application key in **Settings** or set `TMDB_API_KEY` in `.env`. For a read access token, keep it in a file outside the repository, readable by UID 10001, and set `TMDB_TOKEN_PATH` to that file in `.env`. Add [compose.tmdb.yaml](compose.tmdb.yaml) to the Compose command.

```sh
docker compose -f compose.yaml -f compose.tmdb.yaml up -d --no-build
```

The [technical reference](TECHNICAL.md#catalogue-access) explains overrides and rotation.

## Your first conversion

1. Open **GPU acceleration** and check that your GPU supports HEVC.
2. In **Conversion profile**, add a rule for MKV files with H.264 video. Select **Convert video**, HEVC, MKV and original resolution. Choose your audio and subtitle languages.
3. In **Files**, refresh the folder and choose a video. Compare a scene with **Test settings** or start the job with **Process**.
4. Follow progress in **Activity**. Open the completed row to inspect the output, including the actual savings and retained tracks.

Rules run from top to bottom. The first matching rule wins. Automatic mode checks for new files every 30 seconds. Turning it off stops discovery while queued jobs continue.

## Quality, size and HDR

The three automatic presets use device-specific settings. For a particular video, **Perceptual mode** tests scenes against the selected display using VMAF. A 1080p video can be evaluated for a 4K TV while keeping the output at 1080p. A sample measures one scene, so actual savings vary across a full movie.

For standalone video conversions, HWEncoderX skips a result that grows or raises the video bitrate. ISO encoding follows the selected operation and reports missed size or quality targets alongside the verified result. **Keep video** is the explicit choice for copying the original bitstream.

HDR preservation requires a compatible, verified path. Dolby Vision 8.1 and HDR10+ preservation use 10-bit HEVC in MKV. See the [technical reference](TECHNICAL.md#color-support-and-limits) and the [full-length results](docs/validacion-perfiles-gpu.md) for the tested hardware and limitations.

## Documentation and development

- [Español](https://macrimi.github.io/HWEncoderX/) · [English](https://macrimi.github.io/HWEncoderX/en/) · [Deutsch](https://macrimi.github.io/HWEncoderX/de/) · [Français](https://macrimi.github.io/HWEncoderX/fr/) · [Italiano](https://macrimi.github.io/HWEncoderX/it/) · [Português](https://macrimi.github.io/HWEncoderX/pt/) · [Slovenčina](https://macrimi.github.io/HWEncoderX/sk/) · [Svenska](https://macrimi.github.io/HWEncoderX/sv/)
- [Technical reference](TECHNICAL.md) · [Validation history](VALIDATION.md)
- [Legacy v3 instructions](docs-legacy-v3.md) · [Earlier Docker builds](dockerfiles/)

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests
node tests/test_gpu_ui.cjs
```

To preview the website, install `requirements-docs.txt` and run `python -m mkdocs serve`. The [Pages workflow](.github/workflows/pages.yml) builds and deploys documentation updates on `main`.

## License and credits

[MIT](LICENSE) · Original project by MacRimi. [Jellyfin FFmpeg](https://github.com/jellyfin/jellyfin-ffmpeg), VMAF and the other bundled tools retain their own licenses.

HWEncoderX uses the [TMDB](https://www.themoviedb.org/) API for catalogue data and artwork. TMDB does not endorse or certify this project. Catalogue access is optional.
