# HWEncoderX · User and administrator guide

HWEncoderX processes videos and Blu-ray or UHD ISO images in the input folder. It keeps the original, verifies the result and stores it in the output folder. Use the browser to manage the queue and review processed videos.

[Set up the server](#set-up-the-server) · [Update HWEncoderX](#update-hwencoderx) · [Languages](#languages) · [Conversion rules](#conversion-rules) · [Quality and size](#quality-and-size) · [ISO images](#iso-images) · [Catalogue and metadata](#catalogue-and-metadata) · [Troubleshooting](#troubleshooting)

## Set up the server

HWEncoderX is available for Linux amd64 on [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) and [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx). Use Docker Compose or install a native LXC with **ProxMenux OCI manager Apps** on Proxmox VE 9.1 or later.

Both registries publish the same image. The examples use `macrimi/hwencoderx:latest`. To use GitHub, substitute `ghcr.io/macrimi/hwencoderx:latest`. The web interface starts without a GPU. You can browse files and change settings. Processing videos requires a compatible GPU. If you use a NAS, check the mount before starting.

On first startup, HWEncoderX creates the `admin` account with the password you set in `HWENCODERX_ADMIN_PASSWORD`. Use 8–256 characters. You can generate a password with `openssl rand -hex 32`.

| Function | Path inside the container | Host example |
| --- | --- | --- |
| Originals | `/input`, read-only | `./data/input` |
| Results | `/output`, read and write | `./data/output` |
| Configuration, queue and cache | `/config`, read and write | `./data/config` |

The application user (UID 10001) needs GPU access and the permissions listed above. Keep `/config` when upgrading. It contains the queue in `/config/queue.sqlite3`, credentials in `/config/providers.json` and artwork in `/config/artwork`.

### Docker Compose

In the project directory, copy [.env.example](https://github.com/MacRimi/HWEncoderX/blob/main/.env.example) to `.env`. Set `HWENCODERX_ADMIN_PASSWORD`, `INPUT_PATH`, `OUTPUT_PATH` and `HWENCODERX_IMAGE=macrimi/hwencoderx:latest`. For access from another machine, set `BIND_ADDRESS` to the server’s LAN address.

For Intel or AMD, add `COMPOSE_FILE=compose.yaml:compose.dri.yaml` to `.env` and set the video and render groups. To start just the web interface, use the base configuration.

```bash
docker compose pull
docker compose up -d --no-build
```

For NVIDIA, set up NVIDIA Container Toolkit, the NVIDIA runtime and a CDI specification on the host. Include [compose.nvidia.yaml](https://github.com/MacRimi/HWEncoderX/blob/main/compose.nvidia.yaml).

```bash
docker compose -f compose.yaml -f compose.nvidia.yaml pull
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --no-build
```

### ProxMenux · OCI manager Apps

On the Proxmox node, open [OCI manager Apps](https://proxmenux.com/en/docs/oci-manager/) and choose **Install an image outside the catalogue**. Select the option to paste a Compose file into the terminal, paste this block and press Ctrl+D.

```yaml
services:
  hwencoderx:
    image: macrimi/hwencoderx:latest
    user: "10001:10001"
    ports:
      - "8098:8098"
    environment:
      HWENCODERX_ADMIN_PASSWORD: ${HWENCODERX_ADMIN_PASSWORD}
```

1. Leave the `.env` path blank and enter the initial password when prompted for `HWENCODERX_ADMIN_PASSWORD`. Choose **advanced installation**.
2. Under **additional paths**, mount the node’s directories at `/input` and `/output`. Mark `/input` as read-only. Create a persistent volume for `/config`.
3. To start just the web interface, skip device assignment. Under [devices](https://proxmenux.com/en/docs/oci-manager/hardware/), add the Intel or AMD render node (for example, `/dev/dri/renderD128`) or select the NVIDIA runtime with the host driver libraries. Check permissions before creating the LXC.

Open port `8098` in your browser using `BIND_ADDRESS` for Docker or the LXC’s IP address for ProxMenux. Sign in and run **GPU acceleration → Check GPU**. For access outside the LAN, use HTTPS through a reverse proxy.

### Administrators

Sign in as `admin` using the initial password. In **Settings → Administrators**, select **Change password** next to your username, enter the new password twice and save. This signs out every session for that account. Sign in again with the new password.

You can add administrators and remove other accounts. Use **Sign out** in the sidebar. Password hashes are stored in `/config/admins.json`. Once the file exists, you can remove the initial password from `.env`.

## Update HWEncoderX

<span id="upgrade-to-hwencoderx-40"></span>

To stay on version 3, pin `macrimi/hwencoderx:3.0` in your old configuration.

### From version 3

1. If you use `latest`, pause automatic updates. Save your old Compose file or launch command and record the paths for `/input` and `/output`. Let the active job finish and stop v3 with `docker compose stop` in the old project or `docker stop hwencoderx` if you used that name.
2. Install 4.0 in a new directory using [Set up the server](#set-up-the-server). Mount the originals read-only at `/input`. Choose a separate output folder outside the input tree. If both paths used to be the same, keep existing `_HEVC` copies outside the input folder to avoid processing them again.
3. Create a persistent `/config` volume and set the initial password in `HWENCODERX_ADMIN_PASSWORD`. For Compose, use the 4.0 files and set `HWENCODERX_IMAGE=macrimi/hwencoderx:latest` in `.env`. For [`docker run`](https://github.com/MacRimi/HWEncoderX#docker-run), choose a new name such as `hwencoderx-v4` so you can keep the old container.
4. Sign in on port `8098` and check the GPU. Recreate your rules in **Conversion profile** and configure Telegram in **Settings**. Test a video before enabling automatic mode.

To roll back, stop 4.0 and restart the old container with `docker compose start` in the original project or `docker start hwencoderx` if you used that name.

### From an earlier 4.0 image

Let jobs finish, stop the service and back up `/config`. Keep the mounts and GPU settings. If `/config/admins.json` already exists, keep your accounts. If you used the shared key, replace `HWENCODERX_TOKEN` with `HWENCODERX_ADMIN_PASSWORD` and set a new password before starting.

Use the updated Compose files and repeat the pull and start commands in [Set up the server](#set-up-the-server). With `docker run`, recreate the container using the same mounts. In ProxMenux, edit the LXC environment before updating the image.

## Languages

Use the selector in the upper right to change the interface language without reloading. The menu highlights the active language. Use the arrow keys to navigate, Enter to confirm and Escape to close. Dates, decimal separators, country names and language names also adapt. The browser remembers the choice. On your first visit, HWEncoderX uses the first supported browser language and falls back to Spanish.

| Language | Interface code | TMDB locale |
| --- | --- | --- |
| Español | es | es-ES |
| English | en | en-US |
| Deutsch | de | de-DE |
| Français | fr | fr-FR |
| Italiano | it | it-IT |
| Português | pt | pt-PT |
| Slovenčina | sk | sk-SK |
| Svenska | sv | sv-SE |

### What changes when you select a language

- **Interface.** Menus, controls and messages change when translations are available. File, rule and device names are data. External tools may return technical messages in their original language.
- **Processed.** TMDB searches and metadata use the browser language. The library retrieves confirmed matches by TMDB ID. You may see the saved record while the translation loads. The cache prevents repeated queries on refresh.
- **New jobs.** Manual selections and browser scans use the language selected when you add the job. Automatic scans use the language active when you enable automatic mode. New confirmed records use the language of the query.
- **Existing files.** Changing the interface preserves paths, confirmed matches, NFO files and artwork. Two browsers can display different titles for the same movie. Personal metadata and local NFO files keep their original text.
- **Audio and subtitles.** Each rule selects these tracks separately. You can use the interface in English and keep only Spanish audio.

If TMDB lacks a translation, the record may show the original title, an empty description or existing data. Availability varies by movie and episode.

## First job

1. Open GPU acceleration and check that the card is ready. Use Check GPU to repeat the tests after updating the driver or image.
2. In Conversion profile, create a rule and select the input formats and codecs. Set the operation, quality and tracks.
3. Go to Files and select Refresh. Open a video to review its details. Use Test settings to compare a clip or Process to queue the file.
4. Follow the job in Activity. When it finishes, open the row under Completed to see the record and processing details.
5. In Processed, review the result, savings and identification status. Download the file or start a new version.

Scan folder in Activity queues eligible files. Refresh in Files updates the inventory. Automatic mode checks for new files every 30 seconds. Turning it off stops new scans and allows queued jobs to finish.

The queue groups jobs into Active, Completed, Issues and Skipped. Issues shows errors and cancellations. Skipped includes files excluded by rules or savings criteria.

## Conversion rules

Active rules run from top to bottom. The first rule matching the input format, codec, dynamic range, size and bitrate limits applies. If none matches, HWEncoderX uses the default profile or skips the file according to your preference.

| Operation | Result | Example |
| --- | --- | --- |
| Convert video | Encode with the selected codec and configure filters, resolution and color | H.264 to H.265 |
| Recompress video | Re-encode with the original codec and video properties | HEVC 4K a HEVC 4K |
| Keep video | Copy the video with the selected tracks and container | Remove unwanted audio tracks from an MKV file |

### Example rules

| Rule | Input | Operation |
| --- | --- | --- |
| H.264 a H.265 | MKV with H.264 | Convert to HEVC in MKV at the original resolution |
| Blu-ray AVC | ISO with H.264 | Convert to HEVC in MKV with selected audio and subtitles |
| UHD | ISO or MKV with HEVC | Recompress and preserve dynamic range |
| Choose languages | MKV with the codec you want to keep | Keep video and filter tracks |

Set the output resolution under Convert video. Keep original preserves the video dimensions. Resolution limits respect the aspect ratio. For interlaced material, check deinterlacing and test a clip before processing the series.

### Tracks and containers

MKV supports more types of audio and subtitles. An incompatible MP4 track may require MKV. HWEncoderX copies selected tracks in their original codecs. If a filter removes every valid audio track, the app asks you to review the selection.

Each track is filtered by its declared language. Tracks with an unknown language are retained. You can add language codes in the profile. If the default audio is excluded, the first retained audio with a known language may become the default.

## Quality and size

**Automatic · Standard uses the starting values for the encoder and video type**. Prioritize quality favors detail. Prioritize compression seeks greater savings. Manual lets you choose the encoder value. The same number has different meanings in Intel QSV, NVIDIA NVENC and AMD VAAPI.

Savings depend on the material, previous compression, GPU and retained tracks. To compare results, use a representative scene from the same source.

### Perceptual mode

HWEncoderX uses VMAF in perceptual mode to tune video conversion or recompression for your screen and viewing distance. The GPU encodes scenes from the original at several settings. The encoding engine compares the samples to find the setting that saves the most space within the quality limits.

**[Calculate viewing distance and check the quality limits](modo-perceptual.md)**

If no H.265 setting reduces video size within the quality limits, HWEncoderX checks the audio filter. If the filter removes tracks, it copies the original video and saves the selected tracks only when the final file is smaller. If all audio tracks are retained, it skips the job.

### Compression targets

- **Original bitrate reduction.** A 25% reduction on a 20 Mbps video sets a 15 Mbps video target.
- **Maximum average bitrate.** Set a video target in Mbps.
- **Maximum total size.** Includes video, retained tracks and the container.

The engine measures the output and records whether the target was met. For standalone videos it skips the output if the file size or video bitrate increases. Perceptual mode also requires a smaller file and the target quality in the samples. ISO titles follow the policy in the next section.

### Comparison tool

Open a video in Files and select Test settings. Choose the scene, duration and operation. Both versions use the same video-only clip. The cut may align with keyframes. Compare frames, play the clips or download them. Savings for a sample can differ from the full movie.

## ISO images

1. Place the Blu-ray or UHD ISO in the input folder and enable ISO in the applicable rule.

    !!! note "Note"
        **HWEncoderX** only supports unencrypted ISO images. It does not decrypt discs or remove copy protection.

2. Select the input codecs to accept. An HEVC ISO requires a rule accepting HEVC.
3. Open the unencrypted ISO in Files. Review the suggested titles, audio and subtitles. You can also show all titles and choose which ones to process.
4. Select Process using profile. Automatic scanning selects suggested titles that match the enabled codecs.

The engine extracts each title to a temporary file and applies the first matching rule. Keep video copies the original stream. Convert and Recompress produce a verified encode even if the output grows or misses the perceptual target. The job reports the warning.

Perceptual analysis prefers the smallest option meeting the target and saving space. If only larger results meet the target, it picks the smallest of them. If none meets the target, it favors the highest measured quality among smaller outputs. If all grow, it picks the highest measured quality. When analysis runs out of time, the job reports that it used Prioritize quality.

### Episode identification

The system interprets the disc name, queries TMDB, reads on-screen titles and can use an edition-specific index. The index matches playlist, size and duration to a season and episode. Disc order can differ from broadcast order.

An identified series is organized by show and season. For example

```text
Series/Serie 01/
  Season 01/
    Serie 01 S01E06.mkv
```

When a match is uncertain, the title awaits identification in Processed. Open the record and confirm the episode. Edition indexes are stored in `/config/disc-index/`.

## Catalogue and metadata

The official images in both registries include the HWEncoderX application key for TMDB. You can search for movies and episodes and download metadata and artwork without a TMDB account or personal key. The project key is public and can be extracted from the image. The server queries TMDB in the selected language and reuses cached images. In **Settings → Catalogue and metadata**, you will see the TMDB status and **Check connection**. The key field appears only when the server lacks access.

- **Automatic · Exact title and year.** Verified matches allow output organization and metadata export. Ambiguous results require review.
- **Review in Processed.** Open the record, search for the title, check the year and specify the season and episode for a series. Confirm the match and choose when to export or organize.

Export metadata creates NFO files and images alongside the video. Organize output groups the result by content and exports the record. Compatible libraries can read these separate files.

The app preserves existing NFO files and images. It caches and reuses posters and episode stills. Refresh metadata searches for pending matches and updates records that need a new catalogue review.

Data and artwork come from TMDB. HWEncoderX uses the TMDB API and is not endorsed or certified by TMDB.

### AI assistance

AI is optional. In Settings, configure an HTTPS Chat Completions provider, its model and API key. Save the settings, check the connection and enable AI assistance. Under **Model**, choose from the provider’s models. If the list is unavailable, enter the name manually.

AI suggests a title and year from the filename. It assists manual searches and ISO identification when the regular search fails. TMDB supplies the confirmed record. On-screen text recognition runs locally. The AI request sends the filename.

### Telegram

In Settings → Telegram notifications, enter the bot token and the chat or channel ID. Select events, enable notifications and save. When you first enable notifications, the bot sends a welcome message with the HWEncoderX logo. Save it if you want to use it as the bot’s profile photo in @BotFather. Select **Send test** to receive it again.

A completion message can include artwork, formats, GPU, input and output sizes and the size change. A batch of ISO titles produces one summary when it finishes. Notifications use the server records and Telegram messages are in Spanish.

## GPU acceleration and HDR

HWEncoderX tests each GPU with the installed driver and encoder. Available options depend on the device and file. In Settings, choose a GPU or use automatic assignment. Each physical GPU can process one video job at a time. Intel QSV and VAAPI can share the same card.

Conversion requires compatible decoding, filtering and encoding. Copy mode retains the video without re-encoding. GPU acceleration shows activity, resources and compatibility details. Optional calibration uses clips from the library.

For HDR10, HDR10+ and Dolby Vision, check the available preservation path. Dolby Vision 8.1 and HDR10+ require verified 10-bit HEVC in MKV. Profiles with enhancement layers may require Keep video. For SDR conversion, choose a tone mapping method. Check the output range in the result details.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| The folder appears empty | Check the NAS mount, input path and permissions. Select Refresh. |
| A video does not enter the queue | Review the first matching rule, codecs, formats, range and thresholds. |
| An ISO is not processed | Check that ISO and the codec for each title are enabled. Review the suggested titles. |
| The record appears in another language | Wait for the translation to load. Check TMDB and data availability for that language. |
| A movie still needs identification | Confirm the title and year in Processed. For a series, also check the season and episode. |
| A job fails when preserving HDR | Check the available path and error details under Issues. |
| Savings appear without additional free space | The reduction compares output sizes with the retained originals. |
| The charts show zero | Check for active jobs. Transcoding metrics reflect current activity. |

## Maintaining languages

The selector is in `hwencoderx/static/index.html`. The script `i18n.js` loads JSON dictionaries from `static/locales/` and uses Spanish as the source language. Keep placeholders such as `{v1}` and check accessibility labels.

The API receives `X-HWEncoderX-Language`. The module `catalog.py` maps the language code to a TMDB locale. The module `library.py` caches translations in `localized_catalog`, separately from confirmed matches. Downloads run in the background. Temporary failures are retried after five minutes.

To add an interface language, add an option, its JSON dictionary and a locale in `catalog.LANGUAGES`. Verify switching, persistence, dynamic messages and mobile layouts. Test a movie and an episode with TMDB and local metadata.

```bash
python -m unittest discover -s tests
node tests/test_gpu_ui.cjs
```

The [GPU profile validation](validacion-perfiles-gpu.md) covers tests and quality measurements. The [technical reference](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) explains deployment, dependencies and configuration variables.
