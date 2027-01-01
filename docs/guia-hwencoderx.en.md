# HWEncoderX · User and administrator guide

HWEncoderX converts videos and Blu-ray or UHD ISO images on the server’s GPU. It reads the originals from one folder, checks each result and saves it in another. The originals are never modified or deleted.

The guide follows the order of use: install the application, convert a first video, create rules and leave the queue running on one or more GPUs. To resolve a specific message, see [Troubleshooting](#troubleshooting).

## Set up the server

By the end of this section, the application responds on port 8098, reads the originals and can save the results. There are two ways to install it:

- **On Proxmox VE 9.1 or later**, from the [ProxMenux OCI manager Apps](#proxmenux-oci-manager-apps) catalog. It creates an LXC container, with no need for Docker.
- **On a Linux amd64 server with Docker**, using [Docker Compose](#docker-compose).

Both use three folders:

| Contents | Path in the container | Access |
| --- | --- | --- |
| Originals | `/input` | Read-only |
| Results | `/output` | Read and write |
| Settings, queue, accounts and artwork | `/config` | Read and write |

Input and output must be separate folders, and neither can be inside the other. The `/config` folder is kept when you update and should be part of your backups.

The interface works without a GPU. You can browse files, change settings and use the **Keep video** operation. Converting and recompressing require a GPU that supports Intel Quick Sync, NVIDIA NVENC or VAAPI.

### ProxMenux OCI manager Apps

HWEncoderX is an application in the catalog. The installer suggests every value and only asks for the folders, the network and the GPU.

**Before you start**

- The video folder must be accessible on the Proxmox node. If it is on a NAS, mount the share on the node first.
- To use NVIDIA cards, install the driver and NVIDIA Container Toolkit on the node. The [ProxMenux NVIDIA installer](https://proxmenux.com/en/docs/oci-manager/hardware/) sets up both.

**Installation**

1. In the ProxMenux menu, open **OCI manager Apps (Technology Preview)** and choose **Search applications**. Type `HWEncoderX` and select the application. It is also listed under **All applications**, in the **Media & Streaming** category. If it does not appear, use **Refresh catalog**.
2. Choose **Install with default settings**.
3. Answer the installer’s questions:

    | Question | What to enter |
    | --- | --- |
    | **Storage for the container and its data** | The Proxmox storage where the container is created. Only asked if there is more than one. |
    | **Host path for /input** | The folder on the node that holds the originals. The suggested path is `/mnt/oci-shared/hwencoderx/input`. It is mounted read-only. |
    | **Where to store /output** | **Container volume (included in backups)** creates a 128 GB disk, and you can change the size. **Host directory (not included in Proxmox backups)** saves the results in a folder on the node, such as the one on your NAS. |
    | IPv4 address | DHCP or a static address. |
    | **GPU for video processing** | The cards passed to the container, as listed in the next table. |
    | **Start with Proxmox** and **Start when finished** | Whether the container starts with the node and as soon as the installation ends. |
    | Watchdog | Whether ProxMenux restarts the application when it crashes. |

4. If the installer offers to grant access to the output folder, accept. If it warns that HWEncoderX cannot read the originals, note the path and set the [folder permissions](#folder-permissions).
5. Check the **Installation summary** and confirm.

When the installation ends, the installer shows the address of the application, the `admin` user and its randomly generated **Password**. Save it for the [first sign-in](#administrators).

**Which GPU to choose**

The installer only offers the options available on the node and suggests the most complete one.

| Option | Cards passed to the container |
| --- | --- |
| **Intel Quick Sync / AMD VA-API** | All Intel and AMD cards |
| **NVIDIA NVENC** | All NVIDIA cards in the node |
| **Intel / AMD + NVIDIA** | All of the above |
| **Web interface only (no GPU)** | None. You can add them later. |

If an NVIDIA card must stay free for another application, [reserve it in HWEncoderX](#reserve-a-gpu).

**Install with advanced settings** also lets you choose the initial password, CPU cores, memory, disk sizes, network and which Intel or AMD cards to assign. The defaults are an unprivileged container with 2 cores, 2 GB of memory, an 8 GB system disk and an 8 GB volume for `/config`.

You can also install the application from the **Menux** tab in ProxMenux Monitor.

### Docker Compose

The image is published on [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) as `macrimi/hwencoderx:latest` and on [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx) as `ghcr.io/macrimi/hwencoderx:latest`. Both registries carry the same image.

**Prepare an installation directory**

```bash
mkdir -p ~/hwencoderx
cd ~/hwencoderx
mkdir -p data/input data/output data/config
sudo chown 10001:10001 data/output data/config
(umask 077; set -C; printf 'HWENCODERX_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
```

The command saves the initial `admin` password in `.env`. Use the same file to set paths and group IDs for your server. If you change the output folder, give user 10001 write access to it.

| Variable | Value |
| --- | --- |
| `HWENCODERX_ADMIN_PASSWORD` | Initial password for `admin`, 8 to 256 characters |
| `BIND_ADDRESS` | The server’s IP address on the local network. With `127.0.0.1`, only the server itself can connect. |
| `INPUT_PATH`, `OUTPUT_PATH` | Folders for the originals and the results |
| `MEDIA_GID` | Numeric group that can read the originals |
| `RENDER_GID`, `VIDEO_GID` | Numeric groups of the Intel and AMD devices, shown by `stat -c '%n %g' /dev/dri/*` |

For example, to use existing media folders, add these lines to `.env` and replace the paths with yours.

```dotenv
INPUT_PATH=/srv/media/originals
OUTPUT_PATH=/srv/media/converted
```

Choose the tab for your hardware and copy the complete example into a file named `compose.yaml` next to `.env`.

=== "Intel / AMD"

    ```yaml
    --8<-- "intel-amd.yaml"
    ```

=== "NVIDIA"

    ```yaml
    --8<-- "nvidia.yaml"
    ```

=== "Intel / AMD + NVIDIA"

    ```yaml
    --8<-- "mixed.yaml"
    ```

=== "Web only (no GPU)"

    ```yaml
    --8<-- "web.yaml"
    ```

NVIDIA requires the driver, NVIDIA Container Toolkit and its CDI specification on the server. Compose limits the application to 2 cores and 2 GB of memory. With several GPUs, raise `HWENCODERX_CPUS` and `HWENCODERX_MEMORY`.

**Download the image and start the application**

```bash
docker compose pull
docker compose up -d
```

### Folder permissions

HWEncoderX runs as an unprivileged user that must be able to read the originals and write to the output. Its number depends on the installation:

| Installation | User as seen from the server |
| --- | --- |
| Docker | `10001` |
| ProxMenux, unprivileged container | `110001` |

In an unprivileged container, Proxmox adds 100000 to every user number. That is why user 10001 in the application is user 110001 on the node.

ACL rules give that user access without changing the owner or anyone else’s permissions. On the Proxmox node, replace the paths and run these commands. If `setfacl` is missing, install the `acl` package.

```bash
# Read access to the originals
setfacl -R -m u:110001:rX /mnt/videos
setfacl -R -d -m u:110001:rX /mnt/videos

# Read and write access to the output
setfacl -R -m u:110001:rwX /mnt/converted
setfacl -R -d -m u:110001:rwX /mnt/converted
```

The second line of each pair applies the same permission to files added later. With Docker, use `10001` instead of `110001`.

Some setups need extra care:

- **Parent folders.** The user must be able to pass through every folder in the path. If one of them is closed, run `setfacl -m u:110001:x` on that folder.
- **CIFS/SMB shares.** Permissions are set when the share is mounted, with the options `uid=110001,gid=110001` or with `file_mode` and `dir_mode`.
- **NFS shares.** Permissions are assigned on the NAS.
- **ZFS.** The dataset needs `acltype=posixacl`.

Folders created by ProxMenux during installation already have the correct owner.

### Administrators

Open `http://` followed by the server address and port `8098`. Sign in as `admin` with the initial password.

In **Settings → Administrators**:

- Next to your account, select **Change password**. Enter the new password (8–256 characters), enter it again to confirm, and select **Save**. All sessions for that account end. Sign in again with the same username and the new password.
- **Add administrator** creates another account with the same permissions.
- **Delete** removes an account and ends its sessions. It is not shown for the account you signed in with.

The initial password is only used while `/config/admins.json` does not exist. Sessions end 30 minutes after you close or hide the page and last 12 hours at most.

### HTTPS access

To sign in from outside the local network, publish the application through a reverse proxy with HTTPS and set `HWENCODERX_SECURE_COOKIES=1`. With this variable, the browser only sends the session over encrypted connections. Signing in directly over `http://` no longer works.

- **ProxMenux.** Open **Manage installed OCI applications**, select HWEncoderX, then **Modify: edit resources, network, paths and GPU** and **Variables**.
- **Docker Compose.** Add the variable to `.env` and run `docker compose up -d` again.

`FORWARDED_ALLOW_IPS` holds the address of the proxy. With Docker, use the address the container sees: the gateway of its Docker network if the proxy runs on the server, or the IP address of the proxy container. It lets the application see each visitor’s real address when it limits sign-in attempts.

<span id="first-job"></span>

## Process your first video

These steps convert a single file, so you can judge the result before processing the whole library.

1. In **GPU acceleration**, check that the card is shown as **Idle**. **Check GPUs** repeats the tests, for example after a driver change.
2. In **Conversion profile**, review the default profile: output codec, quality and tracks. Select **Save profile** if you change anything.
3. In **Files**, select **Refresh** and open a video.
4. Select **Test settings** to [compare a scene](#comparison-tool), or **Process** to convert the whole video.
5. Follow the progress in **Activity**. When the job ends, the video moves to **Completed**.
6. In **Processed**, open the result to see the savings, tracks and title details. From there you can download it or select **Process again**.

The name of the output file includes the format, for example `Movie_HEVC_SDR.mkv`. If two originals share a name, such as `Movie.avi` and `Movie.mkv`, the second result is numbered. A new version does not replace the previous one either.

If the title and year match TMDB exactly, the result is saved in the folder of its movie or series under the name from the [catalog](#catalog-and-metadata).

**Net reduction** compares the size of the results with that of their originals. No disk space is freed while you keep both.

## Conversion rules

Rules let you treat each type of video differently, for example converting H.264 and leaving HEVC video untouched. Create them in **Conversion profile** with **+ New rule**.

Each file goes through the active rules from top to bottom and uses the first one that matches. **If no rule matches** decides what happens to the rest: **Use the default profile** or **Skip the file**.

A rule has two parts:

1. **Files to process.** Input containers and codecs, dynamic range, size and bitrate. **Skip videos that already match the profile** avoids re-encoding files that already have the chosen format. It has no effect with perceptual mode or a compression target: in those cases, clear the codecs you do not want to process under **Input video codecs**.
2. **What to do with them.** The operation, output format, quality, tracks and [GPUs](#several-gpus-at-once).

| Operation | Result | Example |
| --- | --- | --- |
| **Convert video** | Encodes with the chosen codec and can change resolution, color and filters | H.264 to H.265 |
| **Recompress video** | Re-encodes with the codec and properties of the original | 4K HEVC to 4K HEVC |
| **Keep video** | Copies the video without re-encoding and applies the track and container selection | Remove audio tracks from an MKV |

Changes apply to future jobs and retries. A video that is already in the queue keeps the rule and the GPUs it had when it was added. For the titles of an ISO, the rule and the GPUs are chosen when they are extracted. To apply the new ones, use **Cancel queued jobs** and then **Return to the queue** in **Issues**.

### Example rules

| Rule | Input | Operation and output |
| --- | --- | --- |
| H.264 to H.265 | MKV with H.264 | **Convert video**, HEVC, MKV, original resolution |
| Blu-ray | ISO with H.264 | **Convert video**, HEVC, MKV, chosen languages |
| UHD | ISO or MKV with HEVC | **Recompress video**, which preserves the dynamic range |
| Choose languages | MKV with any codec | **Keep video** and filter tracks |

**From rule to first test: an H.265 MKV with your preferred audio**

1. In **Conversion profile** → **+ New rule**, give the rule a recognizable name. Select only MKV and H.265 / HEVC as inputs. Put this rule above any broader rule that also matches those files.
2. Choose **Recompress video**, enable **Perceptual mode**, and set your display and viewing distance. Under Audio, select **Filter by language** and your language. Set subtitles separately. Select **Save rule**.
3. In **Files**, refresh the list, open a matching MKV, and check the rule name. Select **Test settings**, pick a scene with motion, and generate the comparison. Check detail and size. Process that one file and check the audio tracks in the output before enabling automatic mode.

For a full HEVC MKV, if no perceptual setting meets both the quality and savings criteria but the filter removes an audio track, HWEncoderX copies the original video with the selected tracks. It saves the output only if smaller. If there is no audio to remove, it skips the file. ISO titles follow the policy in the disc images section.

| Goal | Operation | Quality and size |
| --- | --- | --- |
| Choose for the viewing screen | **Convert video** / **Recompress video** | **Perceptual mode** selects quality and disables the quality setting and compression limit. |
| Choose the quality | **Convert video** / **Recompress video** | Automatic preset or manual quality, with an optional compatible compression target. |
| Reduce video bitrate by 25% | **Convert video** / **Recompress video** | Turn off perceptual mode, select bitrate reduction, enter 25 and disable quality mode to use that target alone. |
| Remove tracks without re-encoding | **Keep video** | Choose the container and languages. Quality and bitrate settings do not apply. |

Available options depend on the GPU, codec and bit depth. You can combine manual quality with a target only if the GPU supports that combination.

**Output resolution** is available with **Convert video**. **Original** keeps the dimensions, and limits such as 1080p respect the aspect ratio. Lowering the resolution of an HDR video converts it to SDR. For TV or DVD recordings that show horizontal lines during motion, turn on **Deinterlace** and test a clip.

### Tracks and containers

Under **Audio and subtitles**, choose between keeping every track and **Filter by language**. The filter uses the language declared in the file and always keeps tracks with no known language. If the default audio track is excluded, the first remaining audio track with an identified language takes its place.

Retained tracks are copied without re-encoding. The container determines which ones fit:

| Container | Audio | Subtitles |
| --- | --- | --- |
| **MKV** | Almost every format. LPCM audio from Blu-ray and DVD is stored as standard PCM, without loss. | Text subtitles and the graphic subtitles of Blu-ray and DVD. MP4 text subtitles are stored as SRT. |
| **MP4** | AAC, AC-3, E-AC-3, MP3 and ALAC | MP4 text |

MKV does not support teletext, CEA-608, TTML or XSUB. If a selected track does not fit in the container, the job stops and the message names the track. Choose MKV or exclude its language.

### Skipped videos

A skipped video is not an error: the application has checked it and found that it should not be processed or is not worth processing. In **Files**, the **Skipped** filter shows the reason for each one. **Activity → Skipped** only lists those discarded after entering the queue, for example because the output is larger than the original.

| Reason | What to review |
| --- | --- |
| Container, input codec or dynamic range turned off | **Files to process**, in the rule or the profile |
| Input size or bitrate outside the condition | The limits under **Input size and bitrate** |
| **Recompress video** is not available for the codec | Use **Convert video** for that codec. It is dimmed under **Input video codecs**. |
| No rule matches the file | **If no rule matches** |
| Already matches the output profile | **Skip videos that already match the profile** |
| The file already contains only the chosen tracks | There are no tracks to remove |
| The output is larger, or exceeds the original’s video bitrate | The chosen quality is high for that file. Try **Prioritize compression** or perceptual mode. |
| No setting meets the quality target and reduces the size | The original is already heavily compressed for that screen and distance |

To process a file excluded by the rules, change the rule or the profile, select **Refresh** in **Files** and then **Process**. If the video was skipped after entering the queue, the button is **Try again**.

## Several GPUs at once

<span id="gpu-acceleration-and-hdr"></span>

With several cards, HWEncoderX converts one video on each. There is nothing to configure: **GPU acceleration** detects and tests every card passed to the container, even from different manufacturers.

**Videos at once** appears when there is more than one card. **Automatic · One per GPU** uses all the enabled ones. A lower number limits the load on the server. Each GPU converts a single video, so a number higher than the number of cards does not add jobs.

| Status | Meaning |
| --- | --- |
| **Idle** | Waiting for a compatible job. |
| **Converting** | Processing a video. |
| **Reserved** | Receives no new jobs. |
| **Unavailable** | Does not respond or does not pass the encoding test. |
| **Checking…** | Its features are being tested, or a calibration is in progress. |

A GPU that becomes idle takes the oldest job it can run. A video that needs a busy card does not hold back the others. **Keep video** and the extraction of ISO titles do not use a GPU and run one at a time.

### Reserve a GPU

Reserving a card leaves it free for another application, such as a media server. In **GPU acceleration**, turn off its switch. If the card is converting, it finishes the current video and takes no more.

The card stays reserved until you turn the switch back on. With every card reserved, the queue waits.

### Choose the GPUs of a profile

By default, each video uses the first idle, compatible GPU. To send a type of video to specific cards, open the rule or the default profile and set **Processing GPUs** to **Choose GPUs**. Select one or more.

For example, you can send HDR videos to the most powerful card and leave the rest on **Automatic · Any enabled GPU**. The videos of a rule only use the selected GPUs. If those are reserved or not responding, the videos wait.

The option appears with two or more cards and is not shown for **Keep video**.

### If a GPU stops responding

When a conversion fails, the application tests the card with a generated video:

- **The card does not respond.** The job returns to the queue and continues on another compatible GPU. The card becomes **Unavailable**, is checked every few minutes and receives jobs again as soon as it responds. Telegram reports both changes if **Issues** is selected.
- **The card works.** The problem is in the file or the settings. If the failure occurs while the conversion is being prepared, another compatible path is tried and, if none works, the video moves to **Issues**. If it occurs during the conversion, the video moves straight to **Issues**.

The same job returns to the queue for this reason twice at most.

### Add or remove cards

When you change the cards in the server, assign them to the container as well:

- **ProxMenux.** Open **Manage installed OCI applications**, select HWEncoderX and **Modify: edit resources, network, paths and GPU**. Under **Acceleration**, select the option that applies. Then use **Review and apply** and confirm. On the same screen, **CPU cores** and **RAM in MiB** let you give more resources to a container with several GPUs.
- **Docker Compose.** To change GPUs, update `compose.yaml` and run `docker compose up -d`.

## Job queue

The queue holds the pending videos and shares them out among the GPUs. You control it from **Activity**, which separates jobs into **Active**, **Completed**, **Issues** and **Skipped**.

### Add videos

| Method | When to use it |
| --- | --- |
| **Files → Process** | For one specific video |
| **Scan folder** | To add everything that matches the rules in one go |
| **Automatic mode** | To process new videos unattended. It checks every 30 seconds. |

**Scan folder** opens a confirmation window with the folder, the number of files and the profiles that will apply. **Add to queue** starts the scan. Videos already in the history are not repeated.

A file that is still being copied is added once 30 seconds pass without changes. Turning off automatic mode stops the search, and jobs already in the queue continue.

### Pause, cancel and retry

- **Pause queue.** Videos in progress finish and no others start. The queue stays paused after a restart. **Resume queue** continues. Comparisons from **Test settings** are generated even while the queue is paused.
- **Cancel queued jobs.** Removes every waiting job, after confirmation. Jobs in progress continue. To stop one of them, use **Cancel** in its row.
- **Retry failed jobs.** In **Issues**, adds back the failed or interrupted jobs whose original has not changed.
- **Return to the queue.** In **Issues**, brings back the canceled jobs whose original has not changed.

### Waiting jobs

When a job cannot start, **Activity** shows the notice **The queue is waiting.** or, if other videos are being converted, **Some videos are waiting.** Below it is the reason for the first job that cannot start: not enough space, GPUs that are reserved or not responding, or no free memory on the card. The others continue.

If the input folder is empty or not available, or the output folder does not respond, the whole queue waits. In every case, jobs start on their own once the reason is gone.

### Free space

Before starting, each job checks the space in the output folder:

| Job | Approximate free space |
| --- | --- |
| Typical conversion | 1.2 times the size of the original |
| HEVC in MKV that preserves HDR10, HDR10+ or Dolby Vision | 3.5 times the size of the original |
| ISO title | The size of the title, in addition to the above |

Perceptual mode also needs temporary space in `/tmp`, on the container’s disk: about 3 GB per analysis and up to 5 GB for 4K videos at 50 or 60 frames per second. Analyses run one at a time, so this amount does not grow with the number of GPUs. The 8 GB disk suggested by ProxMenux allows for this use.

If there is not enough space, the job waits. It only fails when it needs more than the whole output disk can hold.

### Restarts and power cuts

Waiting jobs remain in the queue after a container restart or a power cut. What happens to the ones in progress depends on the mode:

| Automatic mode | Interrupted conversion |
| --- | --- |
| On | Returns to the queue and starts from the beginning, twice at most |
| Off | Moves to **Issues**, where you can use **Retry failed jobs** |

Partial files are removed at startup. A result saved before the power cut counts as completed. Samples from **Test settings** are not resumed.

### Checks before saving

A result only appears in the output folder once it is complete. Before that, the application checks that:

- the duration, the end of the video and the number of frames match the original;
- all the selected tracks are present;
- the HDR metadata is preserved, if the profile requires it;
- the original has not changed during the conversion.

Existing files are never overwritten, not even on exFAT disks or network shares without hard links.

## Quality and size

The goal is to reduce the size without a visible loss. There are three ways to choose the quality, from least to most control:

| Method | What it does |
| --- | --- |
| **Perceptual mode** | Measures scenes from each video and finds the setting for the chosen screen |
| **Automatic** | Applies a starting setting based on the GPU, codec and resolution. **Standard** balances quality and size, **Prioritize quality** keeps more detail and **Prioritize compression** reduces more. |
| **Manual · Quality control** | Lets you choose the encoder value. The same number has different effects on Intel, NVIDIA and AMD. |

Savings depend on the original, its previous compression, the GPU and the retained tracks. A standalone video is skipped if its result is larger than the original or increases the video bitrate.

### Output codecs

**Output codec** offers three formats when converting a video:

| Codec | When to choose it | Required GPU |
| --- | --- | --- |
| H.264 | For older players and TVs | Intel, AMD or NVIDIA with an H.264 encoder |
| HEVC (H.265) | Balances size and compatibility. It is the only one that preserves HDR. | Intel, AMD or NVIDIA with an HEVC encoder |
| AV1 | Higher compression, with a recent GPU and player. It does not preserve HDR: an HDR original has to be converted to SDR. | Intel Arc or Core Ultra · NVIDIA RTX 40 or later · AMD Radeon RX 7000 or later, and integrated graphics such as the Radeon 780M |

HWEncoderX checks each codec with a real test and never falls back to the CPU. If the GPU cannot create a format, the option is disabled. Many GPUs play AV1 but cannot create it. **Recompress video** keeps the codec of the original and is available for H.264, HEVC and AV1, if the GPU can create them. With any other codec, the rule does not apply to that video and the next one is used. If none accepts it, it is skipped. To process it, use **Convert video**. **GPU acceleration** shows **Tested** or **Unavailable** for each codec.

The GPUs on the test bench cannot create AV1. Before converting a collection to this format, check the size and image of a scene with **Test settings**.

### Comparison tool

**Test settings** shows the effect of a profile on one scene before you process the video. The video must last at least 3 seconds, and you need a GPU that is not reserved.

1. In **Files**, open a video and select **Test settings**. The window opens with the settings of the rule that applies to the file, or those of the default profile. **Start from scratch** clears them and **Return to the saved settings** brings them back. With a **Keep video** rule, you need to choose the operation.
2. Choose the **Scene** and a duration of 3 to 45 seconds. Dark, grainy or fast-moving scenes are the most demanding.
3. Select **Generate comparison**. The original and the result show the same clip, without audio.
4. If you are happy with the result, **Process** converts the whole video with those settings. To try others, open **Set up the output profile** and generate another comparison. If the sample is larger or misses the quality target, **Change settings** opens that same section.

The savings shown are for that scene and can differ for the whole video. Samples are temporary and do not count toward the total savings.

### Perceptual mode

Perceptual mode answers one question: how far can this video be compressed before you notice it on a particular screen at a particular distance? It uses VMAF to compare scenes from the original with several compressed versions and picks the smallest one within the quality limits.

Turn it on in the rule and set the **Target display**. While it is on, it chooses the quality itself and replaces the compression targets.

The [Perceptual mode](modo-perceptual.md) page lets you calculate the distance, shows the limits and explains what happens when no setting meets them.

### Compression targets

**Compression target (optional)** sets a limit when size matters more than quality:

- **Video bitrate reduction (%).** For a 20 Mbps video, 25% sets a target of 15 Mbps.
- **Target average bitrate (Mbps).** Sets the bitrate of the video.
- **Target total size (GB).** Includes the video, the retained tracks and the container.

The result shows whether the target was reached.

### HDR and Dolby Vision

**Color and dynamic range** decides whether the original’s HDR is preserved or converted to SDR for screens that do not support it.

| Original | Preserve when converting or recompressing | Other options |
| --- | --- | --- |
| HDR10 and HLG | With 10-bit HEVC and the original resolution | Convert to SDR |
| HDR10+ and Dolby Vision 8.1 | With 10-bit HEVC, MKV and the original resolution | Convert to SDR or keep only HDR10 |
| Dolby Vision 5 and profiles 8 other than 8.1, such as 8.4 | Not available | Convert to SDR or **Keep video** |
| Dolby Vision 7 and other profiles | Not available | **Keep video** |

Each GPU is tested separately, and the options depend on the tests it passes. **GPU acceleration → Compatibility and diagnostics** shows the details.

## ISO images

A Blu-ray or UHD ISO image contains several titles: the movie, the episodes of a series or the extras. HWEncoderX extracts the ones you choose and processes them as separate videos.

!!! note "Note"
    **HWEncoderX** only supports unencrypted ISO images. It does not decrypt discs or remove copy protection.

1. In the rule or the profile, turn on **ISO** under the input containers and select the codec of the titles. A UHD disc usually uses HEVC, and a Blu-ray H.264.
2. Copy the ISO to the input folder. In **Files**, select its name to open the **Analyze ISO** window. The **Process** button in the list adds the suggested titles directly.
3. Review the suggested titles, with their duration, audio and subtitles. **Show all … titles** displays the rest as well.
4. Select **Process with the profile**.

Scanning and automatic mode add the suggested titles whose codec is turned on.

The result of an ISO is saved whenever it passes the checks, even if it is larger than the original or misses the quality target. The job shows the corresponding warning. To copy the video without re-encoding, use **Keep video**.

### Episode identification

On a series disc, the order of the titles can differ from the broadcast order. To match them, the application uses the disc name, TMDB, the on-screen titles in the video itself and, if there is one, an index of the edition stored in `/config/disc-index/`.

Identified episodes are organized by series and season. The season folder keeps its Spanish name, `Temporada`:

```text
Series/Serie 01/
  Temporada 01/
    Serie 01 S01E06.mkv
```

Without a reliable match, the title stays pending in **Processed**. Open its details and confirm the episode.

## Catalog and metadata

<span id="catalogue-and-metadata"></span>

The catalog adds a title, description and artwork to each result, and can arrange the output folder for a media server. The data comes from TMDB. The official images include access, so you do not need an account or a key of your own. **Test connection**, in **Settings → Catalog and metadata**, confirms that it works.

**Video identification after conversion** offers two options. After choosing one, select **Save settings**:

- **Automatic · Exact title and year.** This is the default option. If the match is reliable, it organizes the result and saves its details. Uncertain cases wait for review.
- **Review in Processed.** You confirm each identification yourself, except for ISO titles recognized with certainty and videos that already have an NFO file.

To identify a video, open it in **Processed**, search for the title and check the year. For a series, also enter the season and episode. Once the title details are confirmed:

- **Export metadata** creates the NFO file and the images alongside the video.
- **Organize output** also moves it to the folder of its movie or series.

Existing NFO files and images are kept. **Update metadata** repeats the search for pending videos.

HWEncoderX uses the TMDB API but is not endorsed or certified by TMDB.

### AI assistance

AI is optional and helps with difficult file names. It suggests a title and year to search for in TMDB, which provides the title details. It is used to identify an ISO when the normal search fails, and in manual searches: in **Processed**, open the video, expand **Identify or change details** and select **AI assistance**. The automatic identification of other videos does not use it.

1. In **Settings** → **Catalog and metadata**, open **Set up the AI provider**. For Gemini, create a key in [Google AI Studio](https://aistudio.google.com/apikey), paste it into **API key**, and use `https://generativelanguage.googleapis.com/v1beta/openai` as the URL. HWEncoderX appends the model and Chat Completions paths.
2. Select **Refresh models** and choose a text model your key can access. If the provider does not return a list, select **Enter a model manually** and enter the exact model ID published by the provider.
3. Select **Save provider**, then **Test AI**. If the test fails, check the base URL, key and model access. Once it succeeds, enable **AI assistance** and select **Save settings**.
4. In **Processed**, open a video with a difficult filename, expand **Identify or change details**, and select **AI assistance**. The search shows the suggested title and any matches returned by TMDB. Check the year before choosing a match.

You can also use another HTTPS provider compatible with Chat Completions. If the AI button is missing in Processed, check that TMDB is configured and that you saved the setting enabling AI assistance.

Each request sends the file name to the provider. The video never leaves the server.

### Telegram

Notifications let you follow the queue without opening the application.

**Create the bot and choose where notifications go**

1. Open [@BotFather](https://t.me/BotFather) in Telegram, send `/newbot`, and choose a name and a username for the bot. Keep the token BotFather returns for the HWEncoderX settings.
2. **Private chat:** open your new bot and send `/start`. **Channel:** add the bot as an administrator with permission to post and publish a new channel post. For a public channel, you can use its username, such as `@my_channel`, and go straight to the HWEncoderX settings.

For the numeric ID of a private chat or channel, paste this block into a terminal with Python 3 and enter the token at the prompt. Find the destination name and copy the entire number, including any minus sign. If it is missing, send a new message to that destination and run the command again. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)

```bash
--8<-- "telegram-chat-id.sh"
```

**Connect HWEncoderX and check delivery**

1. In **Settings → Telegram notifications**, open **Set up the bot and notifications**.
2. Enter the **Bot token** and the **Chat or channel ID**.
3. Select the notifications: **Completed**, **Issues** and **Identification pending**.
4. Turn on notifications, select **Save Telegram settings** and then **Send test**.

Check that the test message arrives in the intended chat or channel. If it does not, verify the ID and check that you started the private chat or gave the bot permission to post in the channel.

The message for a completed video includes the formats, GPU, size and savings. A batch of titles from one ISO produces a single summary. **Issues** also covers videos skipped after entering the queue, and reports when a GPU stops responding and when it recovers. These notifications are sent in Spanish. The welcome and test messages use the interface language.

The welcome message contains the HWEncoderX logo, which you can use as the bot’s picture in @BotFather.

## Languages

The selector in the upper right corner changes the language of the interface, the dates and the title details from the catalog. The choice is saved in each browser. On the first visit, HWEncoderX uses the first supported language of the browser or, if there is none, English.

The available languages are Spanish, English, German, French, Italian, Portuguese, Slovak and Swedish.

### What changes when you select a language

- **Interface.** Menus and messages change. The names of files, rules and devices stay the same, as do some technical messages from external tools.
- **Processed.** TMDB details are shown in the selected language. If there is no translation, you see the original title or the data available.
- **New jobs.** Title details are saved in the language of the browser that adds the job. Automatic mode uses the language in which it was turned on.
- **Existing files.** Paths and saved NFO files and artwork do not change.
- **Audio and subtitles.** They depend on each rule, not on the interface language.

## Update HWEncoderX

Updating replaces the application and keeps the settings, queue, accounts and videos. The update stops the container, so select **Pause queue** first and wait for the videos in progress to finish. Afterwards, **Resume queue** continues with the rest. To return to an earlier image, you need to restore the backup of `/config` made before the update.

**With ProxMenux**

1. In **OCI manager Apps (Technology Preview)**, open **Manage installed OCI applications** and select HWEncoderX.
2. Select **Update the image with the saved configuration** and confirm.

ProxMenux makes a backup, replaces the container’s system and checks that the application starts. If it fails, ProxMenux restores the previous version. Updates also appear in ProxMenux Monitor.

**With Docker Compose**

Save a copy of `data/config` and run this in the project directory:

```bash
docker compose pull
docker compose up -d
```

<span id="upgrade-to-hwencoderx-40"></span>

### From version 3

Version 4 is a different application, with a web interface and its own configuration. It is installed separately, so version 3 remains available if you want to go back.

1. Note the folders that version 3 uses and save its Compose file or launch command. When the current video finishes, stop the container.
2. Follow [Set up the server](#set-up-the-server) in a new directory. Use the same originals and an output folder outside the input. If version 3 saved the `_HEVC` files next to the originals, move them out of the input so they are not processed again.
3. Recreate the rules in **Conversion profile** and set up Telegram in **Settings**. Test a video before turning on **Automatic mode**.

To go back to version 3, stop the version 4 container and start the old one. To stay on version 3, pin the image `macrimi/hwencoderx:3.0`.

### From an earlier 4.0 image

Update as with any other version. If the installation uses the `HWENCODERX_TOKEN` variable, first replace it with `HWENCODERX_ADMIN_PASSWORD` and a password of at least 8 characters. The accounts in `/config/admins.json` are kept.

## Troubleshooting

Errors are listed in **Activity → Issues**. **View details** shows the full message when it is long.

### Access and folders

| Message or symptom | Solution |
| --- | --- |
| Incorrect username or password | On a first installation, use `admin` and the initial password. If there are already accounts in `/config`, the initial password has no effect. |
| Too many attempts. Wait before you try again | Wait 1 to 15 minutes, depending on the number of attempts. |
| The password is correct, but the sign-in page comes back | With `HWENCODERX_SECURE_COOKIES=1`, you can only sign in over HTTPS. |
| The input folder is not available, or appears empty | Check the NAS mount and the [permissions](#folder-permissions). Then select **Refresh**. |
| Recent file: wait at least 30 seconds after the last write | The file is still being copied. Wait for it to finish. |
| Could not analyze | Check that the file plays and that the application can read it. The analysis runs again when the file changes or one hour after the failure. Then select **Refresh** in **Files**. |

### Queue waiting

| Message | Solution |
| --- | --- |
| The input folder is empty or not available | Check the NAS mount and the [permissions](#folder-permissions). The queue continues on its own once the folder shows the originals again. |
| The output folder is not available | Check the output mount. The queue continues on its own once the folder responds. |
| Not enough space in the output folder | Free up [space](#free-space). The message says how much is needed. |
| There is not enough free space for the perceptual analysis | Free up space on the container’s disk or enlarge it. |
| All GPUs are reserved, or the GPUs that are compatible with the job are reserved | Turn on a card’s switch in **GPU acceleration**. To use another card, change **Processing GPUs** in the rule and [return the video to the queue](#conversion-rules). |
| The GPUs chosen for the job are not detected | The card named in the rule is not in the container. [Assign it](#add-or-remove-cards), or choose another one in the rule and [return the video to the queue](#conversion-rules). |
| The GPU is not responding. It is checked every few minutes | If it does not recover, check the driver on the server and restart the container. |
| The GPU does not have enough free memory for the job | Another application is using the card’s memory. The job starts once it is released. |

### Failed conversions

| Message | Solution |
| --- | --- |
| A compatible GPU is required to process videos | Check that the card is passed to the container and use **Check GPUs**. |
| No GPU passes the test of the complete video path | The card does not support that combination of format, filters and codec. Try another output codec or no filters. |
| No audio track matches the selected languages | Add one of the file’s languages to the rule. |
| MKV does not support the subtitles in track… | Exclude that subtitle language in the rule. |
| MP4: the … audio track cannot be copied compatibly | Choose **MKV** as the container. |
| The original has changed since it was queued | Add the file again once it stops changing. |
| The output video is incomplete | Check that the original plays to the end and retry. |
| The output already exists. It will not be overwritten | Another file in the output has that name. Move or rename it. |
| The job needs … free, and the output folder has … in total | Use a larger disk for `/output`. |
| Keeping HDR requires HEVC/H.265, 10-bit output or MKV | Adjust the output format as described in [HDR and Dolby Vision](#hdr-and-dolby-vision). |
| The image is encrypted | Use an unencrypted ISO. |
| A selected title uses a codec that is turned off for ISO | Select that input codec in the rule that accepts ISO. |
| Interrupted by a restart; you can retry | Use **Retry failed jobs**. |

### Catalog

| Symptom | Solution |
| --- | --- |
| A movie is still pending identification | Confirm the title and year in **Processed**. For a series, also confirm the season and episode. |
| The title details appear in another language | Wait for the translation to load. TMDB may not have one. |

## More information

- [Perceptual mode](modo-perceptual.md): distance, limits and measurements.
- [GPU validation](validacion-perfiles-gpu.md): results on three cards.
- [Technical reference](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md): variables, deployment and development.
