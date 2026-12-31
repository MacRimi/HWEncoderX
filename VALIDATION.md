# HWEncoderX · Validation history

Each section describes the build tested and the settings used. For the current workflow, see the [user guide](docs/guia-hwencoderx.en.md) and [technical reference](TECHNICAL.md).

## Deployment

- Deployment with Docker Compose inside a Proxmox LXC on a private network.
- Compose service `hwencoderx`.
- Image: `hwencoderx:4.0-alpha`; non-root UID/GID 10001.
- GPU: Intel Alder Lake-P GT1 / UHD Graphics, PCI `8086:46a3`, `/dev/dri/renderD128`.
- Initial baseline: a Quadro P1000 was present but not exposed to LXC Docker. The later multi-GPU revision below documents its activation and real validation.
- Authentication used the Compose environment.

## Verified behavior

| Check | Result |
| --- | --- |
| GPU probe | Actual H.264 and HEVC encodes succeeded with QSV and VAAPI. |
| AV1 probe | Unavailable on this GPU; no software fallback. |
| Instance without GPU device mounts | All hardware probes rejected; encoding unavailable. |
| H.264 + AAC + SRT → HEVC MKV (QSV) | Completed; audio bitstream SHA256 identical; subtitle text and timestamps identical. |
| MPEG-4/MOV + PCM → HEVC MKV (QSV) | Completed; PCM bitstream SHA256 identical. Output slightly larger, demonstrating that size reduction is not guaranteed. |
| HEVC 10-bit PQ / BT.2020 → HEVC SDR (Vulkan + QSV) | Completed; BT.709 primaries, transfer and matrix confirmed with ffprobe; audio bitstream SHA256 identical. |
| Dolby Vision profile 5 → SDR (Vulkan + QSV) | Completed with a one-second Chromium DV test clip; detected profile 5 and verified SDR output. Clip has no audio. |
| Dolby Vision profile 8.1 → SDR (Vulkan + QSV) | Completed with a one-second Chromium DV test clip; detected profile 8 and verified SDR output. Clip has no audio. |
| DV RPU present but dvcC/profile lost by remux | Both lab clips blocked with an explanatory error, without publishing outputs. |
| Duplicate scan | Added zero already registered files. |
| Unauthenticated state API | HTTP 401. |
| Path traversal request | HTTP 409. |
| Invalid quality setting | HTTP 422. |
| Automatic mode | Persisted on/off through API; restored to manual after tests. |
| Safari interface | Activity view, profile, advanced controls, and saving a changed profile reviewed on the local instance. Remote login page opened successfully. |
| Unit tests | 17 passed locally; includes source changes, symlinks/traversal, deduplication, profile snapshots, restart recovery, no overwrites, no GPU, DV profile policy and XML-safe exclusive NFO creation. |
| JavaScript | `node --check` passed. HTML/CSS/JS formatted with Prettier. |

The QSV driver omitted transfer/primaries signaling from the first synthetic HDR input. That first run was **not** accepted as evidence of HDR tone mapping. The source was corrected with HEVC VUI metadata and tested again as `hevc-hdr10-pq.mkv`. The application now sets and verifies BT.709 bitstream metadata after tone mapping; missing signaling fails verification.

Remuxing the initial Dolby sample clips also dropped the container's DV configuration while retaining frame RPU metadata. The app now inspects HEVC/AV1 frame side data in addition to stream metadata and blocks an unidentified DV profile. One early lab result created before this fix was withdrawn into `data/quarantine`; its job was retried and correctly blocked. It is not evidence of DV support. Only the Chromium clips with their valid DV configuration count as passing DV tests.

No personal videos were used or modified. Synthetic fixtures were generated in the isolated lab folder. Public test clips were downloaded solely into that folder, not committed to the source repository.

## Test media sources

- [Chromium media test-data documentation](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/media/test/data/README.md), sections `glass-blowing2-dolby-vision-profile-5-frag.mp4` and `glass-blowing2-dolby-vision-profile-8-1-frag.mp4`; these identify the original Dolby samples and their packaging.
- [Dolby public test-content repository](https://github.com/DolbyLaboratories/dolby-vision-contents) for additional future profile coverage.
- [FFmpeg libplacebo filter documentation](https://ffmpeg.org/ffmpeg-filters.html#libplacebo) and [bitstream metadata filters](https://ffmpeg.org/ffmpeg-bitstream-filters.html#hevc_005fmetadata).

## Remaining gaps in the first 4.0 alpha build

This list describes the first build tested. Later sections record what was added afterwards. For current limits, see [Color support and limits](TECHNICAL.md#color-support-and-limits).

- These short DV clips establish detection and a functioning conversion path. They do **not** establish colorimetric correctness, certification, all DV versions, full-film reliability or subjective quality.
- Dolby Vision 7/FEL and other profiles remain blocked; enhancement-layer reconstruction is not implemented.
- HLG, Dolby Vision 8.4, HDR10+ dynamic metadata, AMD and NVIDIA HDR need further validation. NVIDIA SDR and concurrent processing were subsequently validated below. HDR10+ currently uses its PQ base, without an explicit dynamic-metadata processing path.
- HDR preservation and HDR output are not implemented. HDR + VAAPI is intentionally blocked pending Vulkan/VAAPI interoperability validation.
- The GPU requirement applies to encoding and HDR tone mapping; decoding and optional filters can use CPU.
- Denoise/deinterlacing/scaling have not received real-content quality review. Cancellation/retry and recovery have unit coverage, but forced process hangs and crash/disk-loss scenarios need further testing.
- AI proposal parsing/NFO safeguards have unit coverage; an external AI provider was not configured or contacted in these tests. NFO is for Jellyfin/Emby; Plex-specific catalogue matching and naming are not implemented.
- The original baseline had a single serial worker. The multi-GPU scheduler is now implemented and tested below; Internet-facing authentication hardening, log/history retention and stable migration policy still remain.

## GPU prominence and advanced-filter revision

- Replaced the decorative hero with a primary GPU dashboard: actual device model, driver, PCI identity, tested codecs, selected profile compatibility, frequency, temperature and memory when exposed, last encode probe, FFmpeg version and a list of detected GPUs.
- Real Intel readout: Alder Lake-P GT1 / UHD Graphics, i915, PCI 0000:00:02.0, 850 MHz during inspection, configured maximum 1200 MHz, shared system memory. Temperature and utilization are not exposed in this LXC and are displayed as unavailable. Frequency is a changing reading, not a promised operating speed.
- Added pciutils to the container for model identification; no extra privileges or device permissions were granted. NVIDIA sensor parsing is covered by unit tests; no NVIDIA runtime was added.
- Added denoise strength, sharpening, bounded image controls, forced/automatic deinterlace, 2160p/1440p/1080p/720p limits and three HDR tone-mapping methods. All new image corrections default to off/neutral; existing saved settings and queued profiles inherit neutral defaults.
- Combined denoise + sharpening + brightness/contrast/saturation/gamma + forced deinterlacing completed on Intel QSV; the source audio bitstream SHA256 was unchanged.
- A valid profile-5 DV clip completed with both Mobius and Reinhard, with actual 1920×1080 → 1280×720 scaling and verified SDR BT.709 metadata. These are pipeline tests, not subjective or colorimetric quality certification.
- Local unit suite: **25 passed**. Added range/nonfinite-value validation, neutral defaults, filter ordering, existing-config compatibility, sensor absence versus true zero, Intel identity/frequency/shared-memory and NVIDIA N/A parsing.
- Fixed duplicate scan SVG/button IDs that could prevent the scan button's click handler from attaching correctly. Checked unique HTML IDs and literal JS element references.
- AI scope is unchanged: optional provider proposals with review and NFO output. No external provider was configured or contacted. Verified catalogue matching, automatic enrichment, episode-specific metadata and Plex naming remain unfinished.

## Multi-GPU and GPU telemetry revision

- The host had NVIDIA driver 580.173.02 and toolkit 1.20.1. The LXC also needed NVIDIA userspace, device nodes and a Docker NVIDIA runtime.
- The LXC received persistent device mappings for NVIDIA with video-group access.
- Installed official NVIDIA 580.173.02 userspace inside LXC with `--no-kernel-modules --no-install-libglvnd --no-systemd`; no host kernel module/driver was changed. Added official toolkit 1.20.2 in the LXC, generated `/etc/cdi/nvidia.yaml`, and registered/reloaded Docker's NVIDIA runtime.
- Deployment now uses `docker compose -f compose.yaml -f compose.nvidia.yaml`; explicit CDI selection avoids this Docker build's ambiguous `--gpus all` discovery. Driver/setup artifacts and logs are excluded from the build context.
- Actual codec tests passed: Quadro P1000 NVENC H.264/HEVC; Intel Alder Lake QSV and VAAPI H.264/HEVC. The two Intel APIs are grouped under the same physical PCI identity, so they do not create duplicate scheduling slots.
- Two 128-second synthetic inputs ran as real overlapping FFmpeg processes on separate cards. Four consecutive API samples observed both PIDs on distinct GPUs. Cancelling the NVIDIA job left Intel running; retry completed successfully. Both completed outputs had audio bitstreams with SHA256 identical to their originals.
- A live Intel process exposed Render/3D 84.2%, Video 17.1%, Blitter 0% and VideoEnhance 0% in one sample. These are observed job counters, not permanent values or whole-host utilization. Numbered i915 memory regions (`drm-resident-system0`) are now parsed; a captured client reported 47504 KiB resident. Duplicate FDs for one DRM client are counted once.
- NVIDIA whole-board metrics expose GPU/encoder/decoder utilization, temperature, frequency and VRAM; whole-board scope is labeled because other applications also use this P1000. It already had approximately 3839 MiB of 4096 MiB occupied during inspection; those services were retained.
- The Intel GPU has no separate exposed thermal sensor here. The UI instead labels the available `coretemp` reading as CPU-package temperature (53 °C in one sample). NVIDIA reported its own GPU temperature (38 °C in a sample). An absent temperature cell is hidden, not shown as “No disponible”. CPU-package power is likewise labeled separately if RAPL permissions allow it.
- AMD adapters read DRM fdinfo activity, sysfs busy percentage/VRAM/sensors, and selected clock from hwmon or `pp_dpm_sclk`; adapter behavior has unit fixtures, but no AMD hardware was available for a real run.
- Added explicit GPU preference, total parallelism limit, assigned device/backend and timing columns, isolated per-job process handles, safe cancellation/retry, concurrent disk reservations, and single-flight manual GPU checks. Existing SQLite history/settings are migrated in place.
- Local Python suite: **36 tests** after HDR-routing coverage, plus Node UI checks for hidden missing temperature, correctly labeled CPU-package temperature and a legitimate zero sensor value. These cover physical-card grouping, slot limits, pinning, cancellation isolation, actual i915 memory formats, AMD sysfs and engine counter rate calculations.

### NVIDIA HDR investigation and policy of that build

The initial NVIDIA ICD could not load Vulkan because the image lacked dynamically loaded EGL/GL userspace. Adding `libegl1` and `libgl1` fixed Vulkan initialization. Explicitly selecting the CUDA context also permits a tiny combined Vulkan/NVENC test. However, the real 1080p Dolby Vision 5 clip still fails `OpenEncodeSessionEx` in this P1000 stack. Reducing encode buffers did not resolve it; no cause is claimed beyond the observed failure. No valid output from that failed path was published.

NVENC HDR was therefore disabled by default in that build rather than advertised as working. When automatic scheduling discovered HDR, it persisted the analysis, released an unsuitable slot and selected an enabled Intel QSV HDR route. A manual incompatible pin produced an explanatory error. Separately validated setups could opt into `NVENC_HDR_EXPERIMENTAL=1`. The restriction and the variable were later removed: see [P1000 HDR → SDR clarification and revalidation](#p1000-hdr--sdr-clarification-and-revalidation). The original DV 7/FEL, HDR preservation and AMD HDR limitations remained.

- Final real check after the routing change: a fresh DV5 input in Auto mode completed on Intel QSV. A running Intel job reported **46.4 MiB** resident DRM memory through the new `system0` parser. The incompatible NVIDIA HDR route was not used.

- Final-image parallel regression check passed again: four consecutive samples showed simultaneous CUDA/NVENC and Intel QSV child processes, with Intel Video 17.1% and resident DRM memory 46.4 MiB in a sample. NVIDIA-only cancellation/retry left Intel unaffected; both audio SHA256 comparisons matched.
- CUDA enumeration is fixed to PCI bus order in the image and NVIDIA readings are sorted by PCI before assigning CUDA indices. This avoids assigning a fast-first CUDA ordinal to the wrong physical card on future multi-NVIDIA hosts. The local suite now has **37 passing tests**, including out-of-order utility enumeration. Multi-NVIDIA hardware itself was not available for a physical test.

## Queue-first interface revision

- Activity now opens with the job counters and transcoding queue. Hardware is a compact secondary panel below the queue; full sensor/engine/process information is in a native disclosure, closed by default.
- Outside the disclosure, only one encoding/video utilization meter can appear while an HWEncoderX FFmpeg child is active on the selected GPU. Both Intel and NVIDIA hide all idle engine bars, even if NVIDIA reports unrelated global activity. Polling preserves a disclosure the user has opened.
- Removed the ambiguous “Añadir archivo” action and its JavaScript handler. Manual selection remains in “Archivos de entrada”; the main queue action is explicitly “Escanear carpeta”. No upload feature is implied.
- Replaced promotional page headings with “Actividad”, “Archivos de entrada”, “Perfil de transcodificación” and “Ajustes”. Retained the requested activity-page line “Misma historia, menos espacio.”
- All three job tabs now show their displayed record counts, including completed jobs. A running job has an emphasized orange progress bar and large percentage labeled “Progreso del archivo”; hardware meters use a smaller muted color and explicit utilization labels.
- Existing Node UI checks extended: NVIDIA idle/global counters remain hidden, one active hardware meter, polling preserves open/closed disclosure, completion/active/error counts, and a file at 42.5% displays a 42.5-valued progress element and Spanish 42,5% text. Checks passed alongside JavaScript syntax and the unchanged 37-test Python suite.

## Real input library, automatic quality and processed workspace

- The NFS input mount rejected writes (EROFS). The output write check passed as UID 10001 with the media group.
- Source media is never removed, moved or overwritten. Outputs use exclusive publication; repeated full conversions create new version filenames. Samples live under `HWEncoderX-Pruebas` and do not count toward size reduction.
- Actual input exclusion was tested through the authenticated API: disabling accepted containers rejected a real MP4 before queue insertion. Unit tests cover extension/codec/range distinctions, re-enabling excluded/skipped inputs, rule changes before execution, source-cache invalidation, sample/full deduplication and retry identity.
- Both the Intel Alder Lake QSV/VAAPI routes and NVIDIA Quadro P1000 passed actual HEVC p010le probes, in addition to NV12. H.264 remains 8-bit; unsupported AV1 hardware output stays disabled. High-depth jobs require a probed matching route; no silent 8-bit fallback or software encoding is permitted.
- The local suite has **62 passing Python tests**, including catalogue response validation, exact-match ambiguity handling, episode NFO IDs, private provider-key storage, version grouping and negative net reduction. Node UI checks cover idle GPU behavior, file progress, all job counts, sample separation, escaped metadata, retained-version selection, manual quality controls and net-increase labeling. JavaScript syntax and HTML/control references were checked.
- Real short H.264/AAC input: 25,146,940 bytes, 76.765 s, 1920×1080. Initial P1000 generic CQ23 output was 35,862,057 bytes (growth, correctly labeled without savings). Intel QSV automatic standard/value24 produced 7,130,178 bytes, **71.6% smaller**. Both original and resulting full audio bitstreams had identical SHA256 hashes. The earlier NVIDIA result was retained as a separate version and did not double the library count.
- Real Dolby Vision profile 8 HEVC input: 3840×2160, 10 bits. A 45-second QSV/libplacebo sample capped at 1080p produced 9,998,116 bytes, verified HEVC SDR **10-bit BT.709**, 45.024 s, with the same audio/subtitle codec counts. This is technical pipeline verification, not universal DV certification or a subjective quality assessment.
- Separate 45-second quality/manual/compression samples completed from the real short clip. API polling observed simultaneous independent Intel and NVIDIA FFmpeg children and intermediate per-file progress. A real regression revealed that samples of the same source were being grouped; fixed and revalidated with all four initial samples independently visible.
- Real 1,641.12-second episode: original 1,604,004,899 bytes. P1000's initial generic CQ23 output grew to 1,924,923,591 bytes. Whole-file SHA256 confirmed the source unchanged; all audio stream hashes matched. This result motivated device-specific calibration rather than claiming universal compression from a quantizer number.
- The P1000's adjusted standard profile uses CQ28. Its same-source 45-second sample was 17,762,971 bytes versus a 46,316,850-byte stream-copied reference excerpt. Sample bytes are recorded for calibration only and never extrapolated into library savings.
- Net reduction now subtracts outputs that grew. A mixed set with a larger episode and smaller clip correctly showed a **302,901,930-byte net increase**, instead of showing only the clip's positive reduction. Missing outputs are separated from the default processed view; surviving versions remain usable.
- Catalogue credentials were not provided. TMDB requests/poster downloads are implemented and fixture-tested, but an authenticated real-catalogue run remains pending a user key. The key can be entered in Settings and is stored privately without appearing in API state. AI stays disabled as requested. Legacy AI-generated plot/NFO actions were removed from the UI; optional AI is limited to supplying a search query for confirmed catalogue data.
- During the two-full-file comparison, the 2-CPU Docker quota was the bottleneck. It was temporarily raised to 3 within the 4-CPU LXC, keeping the 2-GiB memory limit; final deployment restores the Compose default of 2 CPUs. Portainer was left running.
- Final same-episode full-file comparison passed: original **1,604,004,899 bytes**; calibrated P1000 NVENC standard/CQ28 **1,301,773,415 bytes (18.8% smaller)**; Intel QSV standard/value24 **747,662,970 bytes (53.4% smaller)**. Both audio stream SHA256 hashes matched the source; whole-source SHA256 was unchanged. These size results are not claims of equal perceptual quality across encoders.
- Ten real conversions completed in this session: five full outputs across two source files/retained versions, plus five independent samples (including DV8). The latest complete output per original yields **2 library items**, 1,629,151,839 source bytes → 754,793,148 output bytes and **874,358,691 bytes of net size reduction**. Every original and earlier test output remains present; actual freed bytes are zero. The UI separates samples and missing old lab outputs from the normal processed view.

- Final served-application check passed authenticated ranged downloads, local JPEG artwork, real codec/range exclusion without queue insertion, all five visible samples, retained full versions, exact net statistics, two physical GPUs, no active jobs and AI/automatic mode off. Docker reported healthy with the restored 2-CPU / 2-GiB limits. Direct library-result lookup is independent of the recent 300-job activity window.


## Container and HDR output revision

- Added MKV/MP4 output with copied-track compatibility checks, MP4 HEVC hvc1/faststart, correct filename/partial extension and range labels, container verification and MP4 download MIME type. No audio/subtitle conversion or omission is introduced.
- Color is independent from codec/container, with SDR, preserve HDR10/HLG, and explicit HDR10-base conversion from compatible DV8.1/HDR10+ inputs. Per the user's later instruction, any selected resolution cap forces SDR in the UI; API and engine reject preservation plus resizing. Original resolution restores valid preservation choices.
- Exact DV/RPU and dynamic HDR10+ preservation remain unsupported and blocked explicitly. Preserve does not silently downgrade either format. DV8.1 → HDR10 requires compatibility ID 1 and no enhancement layer; DV5/7/other compatibility IDs are rejected for this path.
- Isolated real 3-second tests passed DV8.1+HDR10+ → HDR10 at 3840×2160 with QSV, followed by HDR10 → HDR10 on QSV and VAAPI, preserving 10-bit depth, BT.2020/PQ, mastering-display values and content-light metadata. No tone mapping was applied to preserved HDR. A real H.264/AAC excerpt also passed HEVC MP4 with audio copy. HLG has unit coverage but no real HLG source validation yet.
- The initial NVIDIA 4K/10-bit test failed CreateInputBuffer with out-of-memory while the P1000 reported only about 194 MiB free. Added best-effort VRAM admission to route automatic jobs to a compatible available GPU. This is not an encoder-quality or HDR-format failure.
- 77 local Python tests and Node UI controls passed, including incompatible MP4 tracks, HDR static metadata loss, prohibited resolution/color combinations, compatible DV8.1 extraction, VRAM admission, and built-in project-key configuration. The UI resolution test verifies preservation options are disabled when scaling and restored for original resolution.
- Metadata provisioning now supports a HWEncoderX-owned application key embedded once at image build, with optional user overrides. No project key has been supplied, so real catalogue authentication is still pending; no other application's key was copied. Current official Plex documentation now describes NFO Movie/Series agents, correcting the earlier documentation's blanket claim that Plex cannot consume NFO.

- With the other GPU workloads paused, NVIDIA usage fell from 3,839 MiB to 2 MiB, leaving 4,030 MiB free.
- With VRAM freed, NVENC encoded the 3-second 4K/10-bit HDR sample but failed strict mastering-display metadata verification. This is a distinct limitation from the earlier out-of-memory error. Automatic HDR-static-metadata preservation now excludes NVENC on this build and uses validated Intel QSV/VAAPI; no invalid HDR output is published by the queue. The isolated lab output is retained only as diagnostic evidence.

- Final deployed API test passed: invalid resolution/HDR-preserve settings return 422; a complete real H.264/AAC clip converted to HEVC MP4 using NVENC (18,137,987 bytes), with identical source/output audio SHA256; a real 45-second DV8.1/HDR10+ input converted explicitly to HDR10 MKV using QSV (18,751,904 bytes), preserving original 3840×2160 dimensions, 10-bit depth, BT.2020/PQ and static HDR metadata while removing DV/HDR10+ dynamic metadata. HDR preview generation passed. Both jobs completed; the previous profile and automatic-off settings were restored.


## Per-device capability validation

- Removed the vendor-wide `hdr_static_metadata = backend != nvenc` assumption. Each operative API/device must now round-trip a generated four-frame HEVC 128×128 HDR10 fixture and pass the normal output verifier before static HDR is enabled. QSV/VAAPI are not presumed to pass simply because of vendor/API name. Malformed/mislabeled probe assets are rejected before interpreting any result as a GPU limitation.
- Real isolated tests completed in about 5.9 seconds for two physical GPUs/three routes. P1000: HEVC 8/10-bit and H.264 passed; static HDR metadata failed as in the real-file test. Intel Alder Lake: QSV and VAAPI preserved static HDR metadata; QSV passed basic HDR10-to-SDR. The NVIDIA basic HDR10-to-SDR probe passed, but the existing experimental opt-in remains a policy restriction pending representative DV/resolution validation. VAAPI tone-mapping remains unvalidated. All DV-preservation entries explicitly say the application lacks an implemented RPU route.
- The UI's disabled codec/depth/HDR choices now respect the GPU and backend preferences, rather than any GPU elsewhere in the host. A synthetic newer-NVIDIA result passing HDR/AV1 probes enables those options in Node tests, while the tested P1000 outcome disables its HDR/AV1 choices. Device inspection remains separate from profile preference; physical-GPU slots are deduplicated.
- Failure states separate insufficient memory/access/timeouts, driver/runtime problems, failed metadata verification and functions not yet implemented. Scheduler explanations are computed from the selected routes instead of claiming all NVIDIA hardware cannot preserve HDR.
- 84 Python tests and the Node UI regressions pass. The small probe does not assert maximum resolution, all Dolby Vision variants, subjective quality or real-file resource availability; every output is still verified before publication.


## P1000 HDR → SDR clarification and revalidation

- With VRAM available, a real 4K DV8.1/HDR10+ file passed isolated five-second NVENC/libplacebo conversions to SDR at both 1920×1080 and original 3840×2160. Both outputs verified HEVC 8-bit, SDR BT.709, no mastering-display/content-light HDR metadata, and unchanged source size/mtime. Reports: `/config/p1000-real-sdr-validation.json`.
- The archived valid DV5 clip that previously helped trigger the provisional restriction was retested: 1920×1080, 2 seconds, successfully encoded by NVENC to SDR BT.709. Report: `/config/p1000-dv5-recheck.json`. These are pipeline checks, not universal DV-profile or subjective-quality certification.
- Removed the vendor-specific NVENC tone-mapping experimental veto: `hdr_enabled` now follows the successful device probe for NVIDIA just as for the other routes. Failed probes stay disabled. This does not enable static HDR preservation; that independent metadata test still fails on the current P1000/FFmpeg stack.
- VRAM admission now includes a conservative estimate for Vulkan intermediate textures at source resolution, in addition to encoder surfaces at output resolution. Reducing output to 1080p does not eliminate the source 4K tone-mapping allocation. Low-memory NVIDIA routes can be skipped for another compatible GPU without classifying the hardware as permanently incompatible.
- 85 Python tests pass, including probe-based NVIDIA enablement and source-resolution HDR memory admission. Existing Node UI capability tests also pass.

## Optimization profile and HDR metadata restoration

- Added convert, recompress and copy operations. Recompression uses the input codec, dimensions, bit depth, frame rate and original range. Copy preserves compressed video packets and selected original tracks, including enhancement layers, and has an independent I/O slot. All operations require an operative GPU.
- VBR is separately probed for each codec/depth. Relative bitrate, average target bitrate and approximate total size are implemented on NVENC, QSV and VAAPI. Minimum bitrate and minimum measured savings are optional. The result records actual packet bytes for video, audio and subtitles.
- Installed SHA-256-pinned dovi_tool 2.3.4 and hdr10plus_tool 1.7.2 plus MKVToolNix. The four-frame 256×256 hybrid fixture is generated from the existing synthetic HDR10 probe with a generated DV 8.1 RPU and synthetic HDR10+ luminance values (no movie content). The GPU probe encodes HEVC Main 10, restores static SEI, reinserts both dynamic metadata types, and verifies timing and metadata equality.
- Real tests used temporary stream-copy excerpts of user-owned test media. Hybrid sample: 3840×1608, 24 fps, 210 frames, DV 8.1 + HDR10+, 26,646,481 bytes. The target was 40% video bitrate reduction and selected Spanish tracks, with 12.955 Mbps target VBR. P1000 output 13,734,815 bytes, Intel QSV 15,213,152 bytes, Radeon 680M 15,656,896 bytes. All three restored exact RPU hashes and HDR10+ SceneInfo/JSONInfo, quantized static mastering/color/light values, frame timeline and selected audio payload hashes. The 210-frame original and output timelines matched.
- DV 8.1-only real 4K excerpts passed target bitrate 12 Mbps and phase/frame-rate preservation. HDR10+-only real-video derivative passed approximate size targeting. QSV can round the encoded timestamps to a nominal frame clock, so the final MKV mux explicitly reinstates the source presentation timestamps after checking one-to-one frame count and order.
- A real 57,047,607-byte Dolby Vision 7 FEL 4K excerpt was verified with dovi_tool info. Copy removed unwanted tracks, resulting in 54,370,173 bytes, preserving identical compressed video packets and RPU/EL signaling. P7 FEL recompression with full EL preservation remains unavailable. DV 5 and 8.4 exact dynamic-preserving recompression are not enabled without representative validation.
- A/B samples in HDR metadata-preservation mode align to an earlier keyframe to retain the exact source packet span. File size and bitrate targets are estimates, and all results remain separately published versions. Sources are preserved.

## Perceptual quality optimization

- VMAF was built from the pinned upstream HDR-capable revision `159f2da61118d3b9f20f0ae39cf6bfa7a6057a82` with zimg, SDR/HDR v1 models and 10-bit planar comparison rasters. Reference and candidate frames use hardware decoding; comparison rasters and VMAF scoring are auxiliary analysis. The GPU encodes each candidate and the final result.
- Real tests used isolated 22–25 second stream-copy excerpts (SDR, HDR10 compatible base, DV 8.1 and DV 8.1 + HDR10+) on the Quadro P1000 and Alder Lake-P Intel UHD in LXC, plus Radeon 680M in LXC. The test queues, intermediate rasters and results were separate from the user's library. The source timeline check compares decoded presentation timestamps; an HDR10 remux had two packets at PTS zero, while both decoded 30-frame sequences matched exactly.
- The 4K/3H model uses a score range up to 110. The recorded targets compare each scene with its own reference, including a separate threshold for the worst sampled frames. Full-file quality is not certified by two short trials. Strict quality targets can omit challenging files even where the encoder supports the format. A standalone video that grows is skipped in perceptual mode; an already highly compressed HDR10 excerpt with no credible savings was rejected before full encoding.

| GPU / operation | Original bytes | Verified result bytes | Selected quality | Analysis time | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| Quadro P1000, H.264 SDR → HEVC SDR | 23,521,435 | 19,661,273 | CQ 26 | 7.6 s | VMAF 96.23 / 100 |
| Radeon 680M, H.264 SDR → HEVC SDR | 23,521,435 | 21,635,849 | QP 21 | 4.8 s | VMAF 96.57 / 100 |
| Intel QSV, SDR / 7.5 Mbps limit | 23,521,435 | 7,159,646 | ICQ 29 | 8.2 s | 2.074 Mbps verified, compression priority |
| Radeon 680M, DV 8.1 → SDR 4K (automatic resolution) | 202,615,013 | 111,605,543 | QP 18 | 31.0 s | VMAF 104.84 / 109.15; 1440p rejected |
| Radeon 680M, DV 8.1 + HDR10+ preserved | 72,311,053 | 36,690,081 | QP 15 | 38.5 s | VMAF 101.52 / 107.58; exact HDR metadata verified |
| Quadro P1000, HDR10 static preserved | 72,159,789 | 32,940,099 | CQ 26 | 36.8 s | VMAF 101.63 / 107.58; static HDR metadata verified |
| Quadro P1000, DV 8.1 + HDR10+ preserved | 72,311,053 | 33,096,272 | CQ 26 | 34.8 s | VMAF 101.63 / 107.58; exact HDR metadata verified |
| Quadro P1000, DV 8.1 + HDR10+ → SDR, Full HD display | 72,311,053 | 9,292,350 | CQ 25 | 8.0 s | VMAF 95.56 / 100; automatic 1920×804 |

Uncapped HDR restoration now performs short perceptual trials before full-stream packet scans or metadata extraction. The already-compressed HDR10 sample on Radeon was omitted during the second trial in 30.7 seconds. A demanding DV excerpt on Intel was omitted with the standard target rather than silently relaxing it. The analysis uses one shared slot to bound CPU and temporary storage demands, while independent production GPU encodes still run in parallel.

A fourth short trial was added only when a rejected third candidate is close to the target and predicts at least 10% video savings. In the Intel hybrid test it selected ICQ 9, VMAF 101.27 / 107.58, after 49.6 seconds of analysis. The 72,311,053-byte original produced 49,349,896 bytes, with DV 8.1, HDR10+, static metadata, 3840×1608, 24 fps and original track integrity verified. This matches the target met on P1000 (CQ 26) and Radeon (QP 15), with distinct optimal quantizers per GPU. A size-limit trial on Intel selected ICQ 28 with perceptual compression priority, producing 8,077,857 bytes under a 16,106,127-byte cap (6.3 seconds of perceptual analysis). A more restrictive 10,737,418-byte budget was omitted when no candidate met both the quality target and the limit. The earlier 7.5 Mbps bitrate-limit trial produced a verified 2.074 Mbps. All test files were temporary.

Python suite: 162 tests passed. Node UI suite passed, including display selection, opt-in mode, automatic geometry, and independent perceptual-analysis progress.

## Automatic preservation targets

Reevaluated 14 stored real-video calibration references across Quadro P1000 NVENC and Alder Lake-P QSV/VAAPI. The revised policy selects candidates against separate mean and 95th-percentile loss limits for the three modes and allows a higher-fidelity candidate even where it costs additional storage. Of 42 previously selected values, 33 were replaced with a finer quantizer and nine remained unchanged. For 33 mode/reference pairs a tested candidate meets the revised thresholds. Nine require conservative estimates pending additional measurement. All 33 selected trial results were checked directly against both limits. No calibration records or media were deleted.

| H.264 HD SDR → HEVC | Quality / Standard / Compression (previous) | Quality / Standard / Compression (revised measured references) |
| --- | --- | --- |
| Quadro P1000 NVENC | 20 / 26 / 28 | 20 / 23 / 26 |
| Alder Lake-P QSV | 8 / 12 / 14 | 8 / 11 / 12 |
| Alder Lake-P VAAPI | 20 / 20 / 22 | 17 / 20 / 20 |

The limits are project policy based on the actual aligned-reference measurements; [ITU-R BT.500](https://www.itu.int/rec/R-REC-BT.500-15-202305-I/en) and [ITU-T P.910](https://www.itu.int/rec/T-REC-P.910/en) provide evaluation methodology. Calibration uses short samples, with individual-video scene analysis available through the perceptual mode. The Python suite passes 204 tests and the Node UI suite passes.

## Radeon 680M native HEVC profile validation

Real Rembrandt VAAPI tests used the same aligned UHD remux fragments as the NVIDIA and Intel comparison. These are video-only sample savings, with relative VMAF losses measured against identical decoded original frames. The values in each cell are savings and maximum mean loss, in quality / standard / compression order.

| Source | Prioritize quality | Standard | Prioritize compression | Perceptual |
| --- | --- | --- | --- | --- |
| Test video 1, UHD SDR 10-bit | QP 15, 71.52%, 2.51 | QP 18, 85.72%, 3.38 | QP 22, 90.57%, 4.39 | QP 25, 94.01%, 5.67, passed |
| Test video 2, UHD HDR10 | QP 14, 51.67%, 2.29 | QP 16, 60.33%, 3.67 | QP 18, 72.19%, 5.74 | QP 19, 74.81%, 6.49, passed |
| Test video 3, UHD Dolby Vision 8.1 | VBR 83.96 Mbps, 6.96%, 7.35 | VBR 76.96 Mbps, 12.04%, 7.46 | VBR 64.72 Mbps, 24.41%, 8.60 | VBR 79.22 Mbps, 10.04%, 7.40, passed |
| Test video 4, AVC HD SDR to HEVC | QP 17, 4.64%, 7.22 | QP 18, 51.72%, 8.97 | QP 20, 61.01%, 9.84 | QP 17, 4.64%, 7.22, target missed |

Profile version 26 keeps the validated QP route for SDR and HDR10. Dense UHD 10-bit native Dolby Vision uses device-specific VBR when supported, with source bitrate fractions .96/.88/.74 at the tested density and a finer adaptive perceptual search. The earlier DV quality QP 14 increased this sample by 17.75% with a 5.57-point loss. The VBR route yields a modest reduction at a larger measured loss. HDR10 and Dolby Vision metadata restoration passed in the tested samples. AVC compression was adjusted from QP 22 to QP 20 after the measured loss improved from 11.00 to 9.84 points. All three AVC automatic modes were subsequently verified on the actual device using the version 26 image. Radeon 680M results do not establish equivalent behavior on untested GPU families.

The full-length validation runs separately from the production queue, preserving all audio and subtitle tracks. Three UHD sources were tested on both P1000 and Alder Lake-P, plus Test video 3 on Radeon 680M. Six evenly distributed positions per result are independently measured, and the original track payload and HDR metadata are checked. The full-length results are recorded in the following section.

Python suite: 219 tests passed. Node UI suite passed.


## Completed full-length HEVC GPU validation

All seven full-length Standard runs completed and passed the track-payload and HDR metadata checks. Each result was measured at six identical chronological positions. The detailed Spanish technical report includes the 36 UHD fragment-mode trials, 12 AVC fragment-mode trials, full-file metrics, per-scene losses, profile settings, and recommendations for joint review. See [GPU profile validation](docs/validacion-perfiles-gpu.en.md).

| Source | GPU | Input → output (GiB) | Total saving | Video saving | Max mean loss / P95 | Job minutes |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Test video 1 (SDR) | P1000 | 91.57 → 31.88 | 65.19% | 73.21% | 2.81 / 2.98 | 64.8 |
| Test video 1 (SDR) | Alder Lake QSV | 91.57 → 27.95 | 69.47% | 78.02% | 2.85 / 3.64 | 93.3 |
| Test video 2 (HDR10) | P1000 | 91.46 → 48.31 | 47.17% | 55.75% | 7.76 / 9.00 | 142.2 |
| Test video 2 (HDR10) | Alder Lake QSV | 91.46 → 53.33 | 41.69% | 49.26% | 6.11 / 8.53 | 260.8 |
| Test video 3 (DV 8.1) | P1000 | 58.43 → 40.73 | 30.29% | 32.18% | 8.49 / 8.76 | 200.8 |
| Test video 3 (DV 8.1) | Alder Lake QSV | 58.43 → 46.74 | 20.01% | 21.27% | 7.39 / 9.28 | 181.5 |
| Test video 3 (DV 8.1) | Radeon 680M | 58.43 → 50.92 | 12.86% | 13.67% | 7.42 / 7.73 | 67.2 |

Long HDR remuxes exposed floating-point comparisons that incorrectly rejected exact 3 ms DTS timestamp deviations. Detailed packet scans confirmed identical track hashes and counts with a maximum of 3,000 microseconds (486 false comparisons in the NVIDIA HDR10 run). The corrected verifier uses integral microseconds at ffprobe precision, preserving the existing tolerances. Retained HDR outputs were recovered only after a fresh complete verification. The AMD output passed a SHA-256 check after transfer.

Keep the measured UHD SDR defaults for P1000 and Alder Lake. Review the more demanding HDR10 and Dolby Vision scenes before making the HDR quality defaults final. Radeon full-length verification covers Test video 3, with SDR/HDR10 evidence limited to fragments. Intel/NVIDIA used profile 24 and Radeon profile 26. The revision 26 profile and timestamp fixes are prepared for joint review before production deployment. Python suite: 220 tests passed. Node UI suite passed.


### HDR10 and Dolby Vision retuning (profile 27)

82 successful verified fragment encodes on four demanding UHD HDR scenes. Review the selected parameters, prior values, weighted video savings and worst VMAF mean/P95 loss in [the GPU validation report](docs/validacion-perfiles-gpu.en.md#second-hdr10-and-dolby-vision-calibration--revision-27). HDR10 Standard meets the internal 6/9 reference on all three GPUs. Dolby Vision retains a positive compression margin on the tested fragments, with losses above the Standard reference in the most demanding window. Independent perceptual seeds and SDR profiles are retained. The candidate is prepared locally for joint review. Full-length results in the earlier sections refer to the prior profile.
