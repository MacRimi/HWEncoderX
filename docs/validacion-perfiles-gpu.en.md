# HWEncoderX GPU profile validation

The test bench covered three GPUs across two systems. The main system used an NVIDIA Quadro P1000 with NVENC and Intel Alder Lake-P GT1 (UHD Graphics) with Quick Sync. The second system used an AMD Rembrandt Radeon 680M with VAAPI.

## 1. Executive summary

We ran seven full-length HEVC recompressions on three 10-bit 4K test videos in Automatic · Standard mode. We compared 36 combinations of GPU and mode on clips from three UHD sources and 12 on an HD AVC clip. The results preserved resolution, frame rate, dynamic range, audio and subtitles. All seven passed integrity checks, including HDR10 and Dolby Vision 8.1 preservation where applicable. Six positions per movie gave 42 measurements.

- Test video 1 showed substantial savings with low losses. NVIDIA saved 65.19% of the file size and Intel saved 69.47%. Both versions looked identical in the visual review.
- For Test video 2, NVIDIA saved 47.17% and Intel saved 41.69%. Intel had a lower maximum mean loss across the six scenes (6.11 versus 7.76).
- Test video 3 was the most demanding source. NVIDIA saved 30.29%, Intel 20.01% and AMD 12.86%. Intel and AMD had similar maximum mean losses of 7.39 and 7.42 points. NVIDIA reached 8.49.
- The Standard UHD SDR profiles gave consistent results. HDR10 and Dolby Vision require a balance between savings and detail, particularly on NVIDIA in demanding scenes.
- Validation identified and corrected a precision error in the audio synchronization check. The copied source data remained intact.

The results describe these GPUs, drivers, sources and configurations. Section 9 details the revision 27 settings. Full-length measurements correspond to the profiles listed for each test.

## 2. Scope and methodology

### Hardware and environment

| GPU | Encoder | Driver | Test environment |
| --- | --- | --- | --- |
| NVIDIA Quadro P1000 (Pascal) | NVENC HEVC P6 | nvidia 580.173.02 | LXC with input and output on NAS |
| Intel Alder Lake-P GT1 (UHD Graphics) | Quick Sync HEVC (QSV) | i915 | LXC with input and output on NAS |
| AMD Rembrandt Radeon 680M | VAAPI HEVC | amdgpu | LXC with local input and output |

The tests used Jellyfin FFmpeg 7.1.4 with MKVToolNix, dovi_tool and hdr10plus_tool to rebuild and verify HDR. AMD passed 8-bit and 10-bit HEVC tests using hardware QP and VBR. Limited QVBR remains unverified. Intel passed adaptive 10-bit HEVC VBR tests. The kernel module identifies the driver for Intel and AMD.

NVIDIA and Intel used profile 24 for six full-length encodes. AMD used diagnostic profile 26. The AMD calibration applies to Rembrandt / Radeon 680M. Tests used separate queues and folders with the source files mounted read-only.

### Sources and settings

| Source | Format | Size (GiB) | Resolution | Dynamic range | Container duration | Original video bitrate | Audio and subtitle tracks | Requested clip |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| Test video 1 | MKV · HEVC | 91.57 | 3840 × 2160 · 10 bits | SDR | 02:06:50 | 92.13 Mbps | 8 / 3 | 00:31:42 · 15 s |
| Test video 2 | MKV · HEVC | 91.46 | 3840 × 2160 · 10 bits | HDR10 | 02:56:47 | 64.20 Mbps | 5 / 7 | 00:44:11 · 15 s |
| Test video 3 | MKV · HEVC | 58.43 | 3840 × 2160 · 10 bits | Dolby Vision 8.1 | 01:30:01 | 87.46 Mbps | 3 / 8 | 00:22:30 · 15 s |
| Test video 4 | MKV · AVC | 3.59 | 1920 × 1080 · 8 bits | SDR | 01:04:03 | 7.82 Mbps | 2 / 3 | 00:22:31 · 15 s |
| Test video 5 | MKV · AVC | 3.40 | 1920 × 960 · 8 bits | SDR | 00:47:50 | 8.89 Mbps | 2 / 3 | 00:11:57 · 15 s |

Test videos 1–3 are high-bitrate UHD HEVC sources. We used videos 4 and 5 for AVC to HEVC conversion. The full-length UHD tests retained MKV, original resolution, 10-bit depth and every track. Image filters, scaling, compression limits and perceptual mode were disabled. Each encoder used the same video-only clip. Keyframe alignment gave 372, 384 and 408 frames, lasting 15.515, 16.058 and 17.141 seconds.

### Quality assessment

1. Each clip is copied with the original video. Every GPU processes the same block in the selected mode. We verify dimensions, frame count and dynamic range. HDR metadata is restored and checked.
2. We decode the original and the output sequentially and compare identical frames. We measure the original against itself and against the output. This yields relative loss using the project's SDR and HDR VMAF models for 4K at normal viewing distance (`3d0h`).
3. For each movie we extract 24 aligned frames at six positions, 10%, 25%, 40%, 55%, 70% and 85% of its duration. Each comparison uses the same decoder for both versions, QSV on the main system and VAAPI on AMD. Decoding can differ slightly across systems. HDR analysis measures the compatible base layer and checks dynamic metadata separately.
4. For each frame we calculate `max(0, VMAF_reference - VMAF_result)`. We record the mean and 95th percentile (P95) of these losses. Comparisons use the worst mean and worst P95 across six positions. Lower loss indicates greater fidelity under the model. The measurement covers the sampled scenes.
5. For HDR, we verify the SHA-256 hashes, counts and timing of packets for every copied track. For SDR we use FFmpeg streamhash for each track. Languages, flags, bit depth, resolution and dynamic range signaling are preserved.

HWEncoderX uses internal quality targets. The Standard UHD SDR reference is 4.5 mean loss and 7 P95. For UHD HDR/DV the values are 6 and 9. Normal-distance perceptual targets are 6/9 for SDR and 7.5/11 for HDR. The automatic presets use calibrated settings and these criteria guide their review. Perceptual mode measures the source and selects settings based on its scenes. H.264 to HEVC uses separate references.

## 3. Full-length results

### Size and bitrate

| Video | GPU | Standard setting | Original (GiB) | Output (GiB) | Total savings | Video savings | Original → output video (Mbps) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Test video 1 | NVIDIA P1000 | CQ 23 | 91.57 | 31.88 | 65.19 % | 73.21 % | 92.13 → 24.68 |
| Test video 1 | Intel QSV | VBR 20.27 Mbps | 91.57 | 27.95 | 69.47 % | 78.02 % | 92.13 → 20.25 |
| Test video 2 | NVIDIA P1000 | CQ 22 | 91.46 | 48.31 | 47.17 % | 55.75 % | 64.20 → 28.41 |
| Test video 2 | Intel QSV | VBR 32.74 Mbps | 91.46 | 53.33 | 41.69 % | 49.26 % | 64.20 → 32.57 |
| Test video 3 | NVIDIA P1000 | CQ 20 | 58.43 | 40.73 | 30.29 % | 32.18 % | 87.46 → 59.31 |
| Test video 3 | Intel QSV | VBR 69.97 Mbps | 58.43 | 46.74 | 20.01 % | 21.27 % | 87.46 → 68.86 |
| Test video 3 | AMD 680M | VBR 76.96 Mbps | 58.43 | 50.92 | 12.86 % | 13.67 % | 87.46 → 75.50 |

One GiB equals 2³⁰ bytes and Mbps means 10⁶ bits per second. Total savings include audio, subtitles and container overhead.

### Quality, integrity and performance

| Video | GPU | Mean across 6 scenes | Worst mean | Worst P95 | Scenes | Tracks (audio / subtitles) | HDR verified | Total time (min) | Encoding speed |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Test video 1 | NVIDIA P1000 | 2.46 | 2.81 | 2.98 | 6/6 | 8 / 3 · intact | SDR | 64.8 | 2.52× |
| Test video 1 | Intel QSV | 2.52 | 2.85 | 3.64 | 6/6 | 8 / 3 · intact | SDR | 93.3 | 1.63× |
| Test video 2 | NVIDIA P1000 | 4.98 | 7.76 | 9.00 | 6/6 | 5 / 7 · intact | Yes · HDR10 | 142.2 | 2.25× |
| Test video 2 | Intel QSV | 3.66 | 6.11 | 8.53 | 6/6 | 5 / 7 · intact | Yes · HDR10 | 260.8 | 1.14× |
| Test video 3 | NVIDIA P1000 | 6.50 | 8.49 | 8.76 | 6/6 | 3 / 8 · intact | Yes · Dolby Vision | 200.8 | 2.08× |
| Test video 3 | Intel QSV | 5.25 | 7.39 | 9.28 | 6/6 | 3 / 8 · intact | Yes · Dolby Vision | 181.5 | 1.22× |
| Test video 3 | AMD 680M | 5.73 | 7.42 | 7.73 | 6/6 | 3 / 8 · intact | Yes · Dolby Vision | 67.2 | 2.29× |

Queue times include initial analysis, encoding, HDR restoration and verification. Speed comes from the final encoding status. NVIDIA and Intel times include NAS I/O and concurrent GPU work. AMD used local disk. The initial transfer of Test video 3 to AMD took 89 minutes over a 100 Mbps link. Transfers and additional recovery checks were timed separately. The table measures the workflow as a whole. Periodic logs use different clocks on each system. The total queue time and reported encoding speed are the most reliable measures.

### Loss by scene for each movie

Each cell shows mean loss / P95 for the same video positions.

#### Test video 1

| Position | Time (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 761,010 | 2.32 / 2.61 | 2.33 / 2.77 |
| 25 % | 1902,484 | 1.99 / 2.59 | 1.94 / 3.08 |
| 40 % | 3043,958 | 2.74 / 2.98 | 2.85 / 3.54 |
| 55 % | 4185,431 | 2.50 / 2.73 | 2.81 / 3.62 |
| 70 % | 5326,905 | 2.38 / 2.49 | 2.33 / 2.96 |
| 85 % | 6468,379 | 2.81 / 2.92 | 2.85 / 3.64 |

#### Test video 2

| Position | Time (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 1060,726 | 5.33 / 7.64 | 4.23 / 8.53 |
| 25 % | 2651,774 | 1.76 / 3.68 | 1.05 / 3.28 |
| 40 % | 4242,780 | 4.77 / 5.28 | 2.96 / 3.99 |
| 55 % | 5833,828 | 5.01 / 6.86 | 3.63 / 4.64 |
| 70 % | 7424,876 | 7.76 / 9.00 | 6.11 / 6.75 |
| 85 % | 9015,924 | 5.23 / 5.60 | 3.97 / 4.79 |

#### Test video 3

| Position | Time (s) | NVIDIA P1000 | Intel QSV | AMD 680M |
| --- | ---: | ---: | ---: | ---: |
| 10 % | 540,165 | 8.49 / 8.76 | 7.39 / 9.28 | 7.42 / 7.73 |
| 25 % | 1350,391 | 6.69 / 6.82 | 5.39 / 6.91 | 6.15 / 6.95 |
| 40 % | 2160,575 | 6.61 / 7.09 | 5.41 / 6.89 | 5.59 / 5.76 |
| 55 % | 2970,801 | 6.25 / 6.77 | 5.21 / 6.36 | 5.97 / 6.45 |
| 70 % | 3781,027 | 5.57 / 7.37 | 4.30 / 6.31 | 4.72 / 6.04 |
| 85 % | 4591,212 | 5.42 / 8.12 | 3.81 / 8.29 | 4.55 / 7.67 |

## 4. Comparing modes on UHD HEVC clips

CQ (NVIDIA), ICQ (Intel) and QP (AMD) are encoder-specific scales. VBR is the target variable bitrate in Mbps calculated from the full source video bitrate. Savings here apply to video clips. The latest aligned measurements for each setting include tests before final profile revision. NVIDIA Dolby Vision results for CQ 18/20/22 are grouped by tested value, corresponding to quality, standard and compression in revision 24.

### Test video 1 · 4K SDR

| GPU | Mode | Tested setting | Video savings | Maximum mean loss | P95 | Perceptual target |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Quality | CQ 20 | 60.22 % | 1.99 | 2.16 | — |
| NVIDIA NVENC | Standard | CQ 23 | 73.98 % | 2.48 | 2.67 | — |
| NVIDIA NVENC | Compression | CQ 26 | 84.11 % | 3.18 | 3.44 | — |
| NVIDIA NVENC | Perceptual | CQ 32 | 94.67 % | 5.95 | 6.33 | Met |
| Intel QSV | Quality | VBR 30.40 Mbps | 67.74 % | 1.84 | 2.45 | — |
| Intel QSV | Standard | VBR 20.27 Mbps | 78.48 % | 2.32 | 2.74 | — |
| Intel QSV | Compression | VBR 16.58 Mbps | 82.21 % | 2.58 | 3.04 | — |
| Intel QSV | Perceptual | ICQ 18 | 93.30 % | 5.47 | 6.69 | Met |
| AMD VAAPI | Quality | QP 15 | 71.52 % | 2.51 | 2.57 | — |
| AMD VAAPI | Standard | QP 18 | 85.72 % | 3.38 | 3.50 | — |
| AMD VAAPI | Compression | QP 22 | 90.57 % | 4.39 | 4.64 | — |
| AMD VAAPI | Perceptual | QP 25 | 94.01 % | 5.67 | 6.01 | Met |

### Test video 2 · 4K HDR10

| GPU | Mode | Tested setting | Video savings | Maximum mean loss | P95 | Perceptual target |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Quality | CQ 18 | 19.90 % | 0.61 | 2.46 | — |
| NVIDIA NVENC | Standard | CQ 22 | 51.10 % | 2.03 | 5.04 | — |
| NVIDIA NVENC | Compression | CQ 24 | 62.93 % | 3.51 | 7.86 | — |
| NVIDIA NVENC | Perceptual | CQ 25 | 67.23 % | 4.36 | 9.48 | Met |
| Intel QSV | Quality | VBR 43.65 Mbps | 38.82 % | 1.02 | 3.49 | — |
| Intel QSV | Standard | VBR 32.74 Mbps | 54.18 % | 1.75 | 5.65 | — |
| Intel QSV | Compression | VBR 25.68 Mbps | 64.04 % | 3.16 | 8.89 | — |
| Intel QSV | Perceptual | ICQ 11 | 71.86 % | 4.92 | 9.85 | Met |
| AMD VAAPI | Quality | QP 14 | 51.67 % | 2.29 | 5.87 | — |
| AMD VAAPI | Standard | QP 16 | 60.33 % | 3.67 | 6.67 | — |
| AMD VAAPI | Compression | QP 18 | 72.19 % | 5.74 | 9.68 | — |
| AMD VAAPI | Perceptual | QP 19 | 74.81 % | 6.49 | 9.99 | Met |

### Test video 3 · 4K DV 8.1

| GPU | Mode | Tested setting | Video savings | Maximum mean loss | P95 | Perceptual target |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Quality | CQ 18 | 1.75 % | 6.66 | 7.19 | — |
| NVIDIA NVENC | Standard | CQ 20 | 29.19 % | 8.34 | 8.84 | — |
| NVIDIA NVENC | Compression | CQ 22 | 44.57 % | 9.27 | 9.90 | — |
| NVIDIA NVENC | Perceptual | CQ 19 | 14.44 % | 7.34 | 8.05 | Met |
| Intel QSV | Quality | VBR 79.59 Mbps | 9.68 % | 6.02 | 8.55 | — |
| Intel QSV | Standard | VBR 69.97 Mbps | 19.91 % | 6.76 | 9.65 | — |
| Intel QSV | Compression | VBR 64.72 Mbps | 26.06 % | 7.07 | 9.69 | — |
| Intel QSV | Perceptual | VBR 64.72 Mbps | 26.06 % | 7.07 | 9.69 | Met |
| AMD VAAPI | Quality | VBR 83.96 Mbps | 6.96 % | 7.35 | 8.24 | — |
| AMD VAAPI | Standard | VBR 76.96 Mbps | 12.04 % | 7.46 | 8.21 | — |
| AMD VAAPI | Compression | VBR 64.72 Mbps | 24.41 % | 8.60 | 9.44 | — |
| AMD VAAPI | Perceptual | VBR 79.22 Mbps | 10.04 % | 7.40 | 7.95 | Met |

### Interpreting the calibration

- Test video 1 shows substantial scope for savings. The three modes follow the expected order for savings and loss. For NVENC and QSV, full-length Standard video savings are close to the clip results. All three encoders reached the perceptual target on the sample with savings above 93%. Sample savings can differ from full-length results.
- For Test video 2, all three Standard profiles meet the perceptual target on the clip. The most demanding scene in the full-length analysis changes the result on NVIDIA. The 36 trials support separate profiles by GPU and signal for SDR and HDR.
- In Test video 3, NVENC CQ 18 saved only 1.75% of the video in the sample. CQ 20 saved 29.19% with higher loss. QSV with ICQ 3 produced a file 90.28% larger in the first test, while ICQ 6 increased it by 25.27%. Earlier QSV perceptual mode selected ICQ 8 with savings of 0.21% and maximum loss of 7.18. The revision 24 VBR search achieved 26.06% with 7.07 points and P95 of 9.69. This supports adaptive Quick Sync VBR for high-density UHD.
- On Radeon, QP worked better than using Intel bitrates for SDR and HDR10. In Dolby Vision, QP 14 increased size by 17.75%. Calibrated VBR avoided that increase in the sample. Perceptual mode saved 10.04% with maximum loss of 7.40. The new AMD settings retain QP for SDR and HDR10 and use VBR for dense Dolby Vision when available.

### Settings for the high-bitrate sources tested

| GPU / signal | Quality | Standard | Compression |
| --- | ---: | ---: | ---: |
| NVIDIA SDR | CQ 20 | CQ 23 | CQ 26 |
| NVIDIA HDR10 | CQ 18 | CQ 22 | CQ 24 |
| NVIDIA Dolby Vision | CQ 18 | CQ 20 | CQ 22 |
| Intel SDR | VBR 33 % | VBR 22 % | VBR 18 % |
| Intel HDR10 | VBR 68 % | VBR 51 % | VBR 40 % |
| Intel Dolby Vision | VBR 91 % | VBR 80 % | VBR 74 % |
| AMD SDR | QP 15 | QP 18 | QP 22 |
| AMD HDR10 | QP 14 | QP 16 | QP 18 |
| AMD Dolby Vision | VBR 96 % | VBR 88 % | VBR 74 % |

VBR percentages express the target video bitrate as a fraction of the source bitrate. The code applies the settings to high-density sources and adjusts them according to bits per pixel per frame.

## 5. HD AVC to HEVC conversion

| GPU | Mode | Value | Video savings | Maximum mean loss | P95 | Perceptual target |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| NVIDIA P1000 | Quality | CQ 25 | 12.42 % | 7.81 | 8.04 | — |
| NVIDIA P1000 | Standard | CQ 26 | 23.29 % | 8.27 | 8.91 | — |
| NVIDIA P1000 | Compression | CQ 29 | 54.91 % | 10.40 | 10.71 | — |
| NVIDIA P1000 | Perceptual | CQ 25 | 12.42 % | 7.81 | 8.04 | Missed |
| Intel QSV | Quality | ICQ 13 | 36.95 % | 8.68 | 10.12 | — |
| Intel QSV | Standard | ICQ 14 | 48.76 % | 9.27 | 10.43 | — |
| Intel QSV | Compression | ICQ 16 | 63.95 % | 10.76 | 12.13 | — |
| Intel QSV | Perceptual | ICQ 11 | 8.55 % | 7.53 | 9.52 | Missed |
| AMD 680M | Quality | QP 17 | 4.64 % | 7.22 | 7.82 | — |
| AMD 680M | Standard | QP 18 | 51.72 % | 8.97 | 9.41 | — |
| AMD 680M | Compression | QP 20 | 61.01 % | 9.84 | 10.34 | — |
| AMD 680M | Perceptual | QP 17 | 4.64 % | 7.22 | 7.82 | Missed |

The reference is Test video 4, with a 15-second clip requested at 00:22:31. The actual block has 432 frames, lasts 18.018 seconds and contains 12,133,049 video bytes. The full source video bitrate is 7.82 Mbps. This previously compressed HD source offers different savings from UHD recompression.

The final isolated check of the three presets and perceptual mode on P1000 and Intel used revision 24 and the same reference as AMD. Standard CQ 26, ICQ 14 and QP 18 saved 23.29%, 48.76% and 51.72%, with maximum losses of 8.27, 9.27 and 8.97. In this challenging clip, none met both the HD perceptual target (3.5/7) and the savings goal. The perceptual rows show the available test candidate and the missed target. In Test video 5, ICQ 14 saved 30.69% with a loss of 3.21 and P95 of 4.30, meeting the target. Keep separate settings for AVC conversion and UHD recompression.

The initial Prioritize quality tests with CQ 19 and ICQ 7 increased size by 94.52% and 54.39%. The revised defaults avoid those settings for this class. On Radeon, Prioritize compression moved from QP 22 (68.14% savings, 11.00 loss) to QP 20 (61.01% savings, 9.84 loss) after testing intermediate values.

## 6. HDR audio verification fix

During verification of Test video 2 and Test video 3, floating-point subtraction caused some recompressions to fail. MKVToolNix can shift certain DTS packet timestamps by up to 3 ms. Across a long movie an exact 3 ms difference can be represented as 3.000000000156 ms, incorrectly triggering the `> 0.003` condition.

The complete NVIDIA check for Test video 2 covered five audio and seven subtitle tracks. It identified 486 false rejections in DTS packets, with maximum differences of exactly 3,000 µs, identical counts and matching hashes on every track. Test video 3 on AMD showed eight false DTS rejections with the same exact difference. The Intel results for Test video 2 and Test video 3 were recovered by repeating full verification.

The new `hdr.timeline_matches` function compares integer microsecond timestamps at ffprobe precision. It retains the 3 ms tolerance for HDR restoration and 2 ms where previously applicable. Copy verification, HDR recompression and samples use it. A regression test covers the exact limit and values beyond it. Hash, packet count and HDR metadata checks remain active. Recovered files were published only after verifying all tracks, metadata and timing.

The first full AMD run was repeated because the temporary output had been cleaned up after the failure. Subsequent tests kept temporary files in isolation for explicit verification, allowing recovery of finished encodes. The second AMD run and Intel/NVIDIA recoveries validated the fix on complete files.

## 7. Calibration conclusions and proposed revision

### Settings to retain

- Retain the current NVENC and QSV values for high-bitrate UHD SDR HEVC recompression. The full movies show maximum losses of 2.81 and 2.85 points, with video savings of 73.21% and 78.02%. Both were reviewed visually. AMD SDR profiles performed consistently on clips. A full-length AMD SDR trial would expand coverage.
- Retain separate settings by encoder and dynamic range, preserve geometry, bit depth and tracks, and retain specific Quick Sync and Radeon Dolby Vision VBR controls. Keep AMD QP for SDR/HDR10 on the tested Rembrandt systems.
- Include the timestamp precision fix in revision 26 after review.

### Settings for further testing

| Source / GPU | Full-length observation | Proposed test |
| --- | --- | --- |
| Test video 2 · NVENC | 47.17% savings, worst mean 7.76 / P95 9.00. The mean exceeds the Standard HDR reference of 6/9. | Compare CQ 21 and 20 to CQ 22 at 7424.876 s (70%) and another challenging scene. Keep the setting that reduces loss while maintaining adequate savings. |
| Test video 2 · QSV | 41.69% savings, 6.11 / 8.53. Very close to the Standard HDR reference. | Start with VBR 51% and test 53–55% to recover the 0.11 point margin in the scene at 70%. |
| Test video 3 · NVENC | 30.29% savings, 8.49 / 8.76. The largest Dolby Vision reduction and the highest mean loss of the three encoders. | Test CQ 19 against 20 at 540.165 s (10%). The earlier perceptual trial selected CQ 19 and met 7.5/11 with lower savings. |
| Test video 3 · QSV | 20.01% savings, 7.39 / 9.28. Meets the normal-distance 4K perceptual target with a narrow margin. | Compare VBR 88% to 80% and, if needed, 91%. Retain the setting meeting the chosen fidelity target. |
| Test video 3 · Radeon | 12.86% savings, 7.42 / 7.73. Metadata and tracks are preserved. Raising the bitrate from 88% to 96% barely improves the sample. | Mantener 88 % como referencia de equilibrio y revisar el perceptual por escena. Probar la zona intermedia y verificar si el aumento de bitrate mejora realmente el detalle. |

These settings are candidates for the next review. Test them on demanding scenes to balance compression and quality.

### Study limitations

- Three specific GPUs were measured. New hardware and driver revisions require their own tests.
- The three automatic modes and perceptual mode were compared in 36 UHD HEVC clip trials and 12 HD AVC trials. The full-length tests cover Standard mode.
- Radeon completed the Dolby Vision source. SDR and HDR10 results are for clips. Processing times reflect differences in I/O and metadata restoration.
- HDR base-layer measurements and Dolby Vision metadata checks provide objective evidence. Subjective evaluation depends on the TV and display mode. Test video 1 was reviewed visually.
- Savings depend on source bitrate, content, grain, motion, dynamic range and retained tracks. Full-length results can differ from samples.

## 8. Result verification

All seven outputs passed packet count, retained track hash and timing checks. The AMD copy also passed size and SHA-256 verification. Sections 3 to 5 give measurements for movies and clips.

Videos and raw logs belong to the test environment. This report publishes the measurements and settings.

## 9. Second HDR10 and Dolby Vision calibration · revision 27

82 valid UHD HEVC recompression trials used two additional clips from Test video 2 (HDR10, 64.20 Mbps) and two from Test video 3 (Dolby Vision 8.1, 87.46 Mbps). Scenes were at 10% and 70% of Test video 2 and 10% and 85% of Test video 3, matching the full-length tests. Each clip contains 377 to 387 frames, approximately 16 seconds. We compared two windows of 24 frames per clip, at the verified instant and five seconds later. All 82 outputs passed frame, resolution, depth and HDR metadata checks. We used the VMAF method and 4K model from section 2. Combined savings use total video bytes across both clips. Mean loss and P95 show the worst of four windows for each setting.

The final frames of some clips had irregular cadence at the GOP boundary. Four initial QSV runs with frame reordering failed because DTS values were non-monotonic. They were repeated with `qsv_no_b_frames`. QSV results here use that sample path. The earlier full-length tests used adaptive frame reordering. All four samples used the same QSV method. New full-length tests are needed before comparing these savings with section 3.

### Selected settings and comparison with the previous profile

| Signal | GPU | Mode | Previous → new setting | Video savings | Maximum mean loss | Maximum P95 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | Quality | CQ 18 → CQ 18 | 20.73 → 20.73 % | 5.18 → 5.18 | 5.96 → 5.96 |
| HDR10 | NVIDIA P1000 | Standard | CQ 22 → CQ 19 | 54.44 → 30.80 % | 7.79 → 5.79 | 9.07 → 6.68 |
| HDR10 | NVIDIA P1000 | Compression | CQ 24 → CQ 21 | 66.93 → 47.51 % | 8.74 → 7.13 | 10.64 → 8.08 |
| HDR10 | Intel QSV | Quality | VBR 68 % → VBR 68 % | 35.75 → 35.75 % | 5.51 → 5.51 | 5.84 → 5.84 |
| HDR10 | Intel QSV | Standard | VBR 51 % → VBR 60 % | 51.67 → 43.18 % | 6.11 → 5.81 | 6.40 → 6.39 |
| HDR10 | Intel QSV | Compression | VBR 40 % → VBR 40 % | 62.12 → 62.12 % | 6.86 → 6.86 | 7.36 → 7.36 |
| HDR10 | AMD 680M | Quality | QP 14 → QP 8 | 67.31 → 17.63 % | 9.03 → 4.84 | 10.07 → 5.72 |
| HDR10 | AMD 680M | Standard | QP 16 → QP 10 | 75.69 → 37.65 % | 10.70 → 5.98 | 11.91 → 7.08 |
| HDR10 | AMD 680M | Compression | QP 18 → QP 11 | 86.36 → 47.71 % | 12.73 → 6.96 | 13.44 → 8.30 |
| Dolby Vision | NVIDIA P1000 | Quality | CQ 18 → CQ 18 | 8.54 → 8.54 % | 9.92 → 9.92 | 12.17 → 12.17 |
| Dolby Vision | NVIDIA P1000 | Standard | CQ 20 → CQ 19 | 29.97 → 21.39 % | 11.36 → 10.34 | 13.86 → 12.37 |
| Dolby Vision | NVIDIA P1000 | Compression | CQ 22 → CQ 20 | 48.61 → 29.97 % | 13.52 → 11.36 | 16.20 → 13.86 |
| Dolby Vision | Intel QSV | Quality | VBR 91 % → VBR 91 % | 9.60 → 9.60 % | 8.89 → 8.89 | 10.64 → 10.64 |
| Dolby Vision | Intel QSV | Standard | VBR 80 % → VBR 85 % | 20.07 → 15.23 % | 9.63 → 9.00 | 11.93 → 10.54 |
| Dolby Vision | Intel QSV | Compression | VBR 74 % → VBR 80 % | 25.90 → 20.07 % | 10.15 → 9.63 | 13.89 → 11.93 |
| Dolby Vision | AMD 680M | Quality | VBR 96 % → VBR 96 % | 6.17 → 6.17 % | 9.33 → 9.33 | 11.06 → 11.06 |
| Dolby Vision | AMD 680M | Standard | VBR 88 % → VBR 90 % | 13.86 → 11.90 % | 10.06 → 9.85 | 12.18 → 11.78 |
| Dolby Vision | AMD 680M | Compression | VBR 74 % → VBR 80 % | 27.72 → 21.46 % | 11.30 → 10.78 | 13.27 → 13.34 |

- HDR10 Standard. NVIDIA CQ 19, Intel VBR 60% and AMD QP 10 meet the 6/9 reference across all four windows, with savings of about 31%, 43% and 38%. Intel at 58% also reached 5.98 points. The 60% setting gives a small fidelity margin. AMD needs a larger reduction in QP than initially proposed. Compression uses QP 11 because QP 12 slightly exceeds the mean loss reference of 7.5.
- Dolby Vision. The new values reduce measured loss while keeping positive savings on both clips. In the second window at 85% of Test video 3, even the highest fidelity modes exceed the Standard mean loss reference of 6 points. Bitrates close to the original give diminishing returns. Per-file perceptual analysis retains its original targets and starting points. NVIDIA CQ 20 is preferred to CQ 21 for compression in this window. Intel VBR 80% improves P95 over 78%. AMD VBR 90% balances quality and savings better than 92%.
- The changes apply to automatic UHD HEVC HDR recompression of high-density sources and their interpolation points. SDR, AVC conversion and perceptual settings retain separate profiles.
- Revision 27 is ready for review. These measurements cover clips. The full-length results above use earlier profiles.

### Second calibration results

| Signal | GPU | Setting | Combined savings | Maximum mean loss | Maximum P95 |
| --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | CQ 18 | 20.73 % | 5.18 | 5.96 |
| HDR10 | NVIDIA P1000 | CQ 19 | 30.80 % | 5.79 | 6.68 |
| HDR10 | NVIDIA P1000 | CQ 20 | 41.65 % | 6.34 | 7.28 |
| HDR10 | NVIDIA P1000 | CQ 21 | 47.51 % | 7.13 | 8.08 |
| HDR10 | NVIDIA P1000 | CQ 22 | 54.44 % | 7.79 | 9.07 |
| HDR10 | NVIDIA P1000 | CQ 23 | 60.70 % | 8.01 | 9.54 |
| HDR10 | NVIDIA P1000 | CQ 24 | 66.93 % | 8.74 | 10.64 |
| HDR10 | Intel QSV | VBR 40 % | 62.12 % | 6.86 | 7.36 |
| HDR10 | Intel QSV | VBR 51 % | 51.67 % | 6.11 | 6.40 |
| HDR10 | Intel QSV | VBR 54 % | 48.80 % | 6.11 | 6.50 |
| HDR10 | Intel QSV | VBR 58 % | 45.07 % | 5.98 | 6.40 |
| HDR10 | Intel QSV | VBR 60 % | 43.18 % | 5.81 | 6.39 |
| HDR10 | Intel QSV | VBR 68 % | 35.75 % | 5.51 | 5.84 |
| HDR10 | AMD 680M | QP 8 | 17.63 % | 4.84 | 5.72 |
| HDR10 | AMD 680M | QP 9 | 26.16 % | 5.31 | 6.20 |
| HDR10 | AMD 680M | QP 10 | 37.65 % | 5.98 | 7.08 |
| HDR10 | AMD 680M | QP 11 | 47.71 % | 6.96 | 8.30 |
| HDR10 | AMD 680M | QP 12 | 53.46 % | 7.55 | 8.61 |
| HDR10 | AMD 680M | QP 13 | 60.31 % | 8.28 | 9.39 |
| HDR10 | AMD 680M | QP 14 | 67.31 % | 9.03 | 10.07 |
| HDR10 | AMD 680M | QP 15 | 71.40 % | 9.71 | 10.91 |
| HDR10 | AMD 680M | QP 16 | 75.69 % | 10.70 | 11.91 |
| HDR10 | AMD 680M | QP 17 | 78.58 % | 11.74 | 12.28 |
| HDR10 | AMD 680M | QP 18 | 86.36 % | 12.73 | 13.44 |
| Dolby Vision | NVIDIA P1000 | CQ 18 | 8.54 % | 9.92 | 12.17 |
| Dolby Vision | NVIDIA P1000 | CQ 19 | 21.39 % | 10.34 | 12.37 |
| Dolby Vision | NVIDIA P1000 | CQ 20 | 29.97 % | 11.36 | 13.86 |
| Dolby Vision | NVIDIA P1000 | CQ 21 | 39.34 % | 12.62 | 15.18 |
| Dolby Vision | NVIDIA P1000 | CQ 22 | 48.61 % | 13.52 | 16.20 |
| Dolby Vision | Intel QSV | VBR 74 % | 25.90 % | 10.15 | 13.89 |
| Dolby Vision | Intel QSV | VBR 78 % | 21.90 % | 9.68 | 12.00 |
| Dolby Vision | Intel QSV | VBR 80 % | 20.07 % | 9.63 | 11.93 |
| Dolby Vision | Intel QSV | VBR 85 % | 15.23 % | 9.00 | 10.54 |
| Dolby Vision | Intel QSV | VBR 88 % | 12.36 % | 9.26 | 11.38 |
| Dolby Vision | Intel QSV | VBR 91 % | 9.60 % | 8.89 | 10.64 |
| Dolby Vision | AMD 680M | VBR 74 % | 27.72 % | 11.30 | 13.27 |
| Dolby Vision | AMD 680M | VBR 80 % | 21.46 % | 10.78 | 13.34 |
| Dolby Vision | AMD 680M | VBR 88 % | 13.86 % | 10.06 | 12.18 |
| Dolby Vision | AMD 680M | VBR 90 % | 11.90 % | 9.85 | 11.78 |
| Dolby Vision | AMD 680M | VBR 92 % | 9.82 % | 9.82 | 11.98 |
| Dolby Vision | AMD 680M | VBR 96 % | 6.17 % | 9.33 | 11.06 |

## Perceptual assessment of HD content on 4K displays

Independent perceptual analysis uses a 3840 × 2160 playback canvas and the VMAF model for the selected viewing distance when the target is 4K. Both signals are fitted to the same canvas using Lanczos, with bars where the aspect ratio requires them. Original resolution preserves the encoded dimensions. Full HD and automatic profile measurements keep their previous calibration.

Videos 4 and 5 are AVC SDR sources. We compared 18 GPU HEVC encodes with two aligned 24-frame windows per file, each under three display conditions. Mean loss/P95 criteria are 3.5/7 for Full HD, 6/9 for 4K at normal distance and 3/6 for close 4K viewing.

| Video | GPU | Fixed setting | Sample savings | Full HD mean/P95 | 4K normal distance mean/P95 | 4K close mean/P95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Test video 4 | NVIDIA P1000 | 24 | -1.61 % | 7.26/7.73 | 9.43/9.76 | 12.49/12.77 |
| Test video 4 | NVIDIA P1000 | 25 | 12.42 % | 7.81/8.04 | 10.19/10.37 | 13.74/14.19 |
| Test video 4 | NVIDIA P1000 | 26 | 23.29 % | 8.27/8.91 | 10.80/11.50 | 14.43/15.20 |
| Test video 4 | Intel QSV | 11 | 8.55 % | 7.53/9.52 | 9.64/12.49 | 12.22/14.89 |
| Test video 4 | Intel QSV | 13 | 36.95 % | 8.68/10.12 | 11.16/13.60 | 14.33/16.63 |
| Test video 4 | Intel QSV | 14 | 48.76 % | 9.27/10.43 | 12.07/14.13 | 15.58/17.72 |
| Test video 4 | AMD 680M | 16 | -7.55 % | 6.26/6.58 | 7.76/7.98 | 10.36/10.92 |
| Test video 4 | AMD 680M | 17 | 4.64 % | 7.22/7.82 | 8.83/9.20 | 11.64/11.84 |
| Test video 4 | AMD 680M | 18 | 51.72 % | 8.97/9.41 | 11.53/12.35 | 14.98/15.26 |
| Test video 5 | NVIDIA P1000 | 23 | 7.83 % | 3.84/4.31 | 7.28/7.57 | 7.16/7.56 |
| Test video 5 | NVIDIA P1000 | 24 | 21.74 % | 4.22/4.48 | 7.81/8.54 | 7.85/8.14 |
| Test video 5 | NVIDIA P1000 | 26 | 44.82 % | 5.00/5.23 | 8.84/9.44 | 9.33/9.98 |
| Test video 5 | Intel QSV | 12 | -5.52 % | 2.72/3.57 | 5.61/7.03 | 4.58/6.04 |
| Test video 5 | Intel QSV | 14 | 30.69 % | 3.40/4.30 | 6.52/7.63 | 5.89/7.16 |
| Test video 5 | Intel QSV | 16 | 56.56 % | 4.24/5.15 | 7.53/8.78 | 7.26/8.46 |
| Test video 5 | AMD 680M | 16 | -25.06 % | 2.77/3.07 | 5.70/6.21 | 4.79/5.08 |
| Test video 5 | AMD 680M | 17 | -6.59 % | 3.21/3.51 | 6.26/6.73 | 5.67/5.99 |
| Test video 5 | AMD 680M | 18 | 46.18 % | 4.02/4.42 | 7.32/7.54 | 7.06/7.38 |

In test video 5, Intel ICQ 14 reduced size by 30.69%. The Full HD mean loss of 3.40 meets the 3.5 target. Simulating a 4K display at normal distance raises the mean loss to 6.52 points, above the target of 6. This shows why the display canvas matters for HD sources.

### Validation of the perceptual search

The optimizer ran on both clips with three GPUs and three display conditions. The results describe actual sample savings and the measured target.

| Video | GPU | Display | Result | Analysis time |
| --- | --- | --- | --- | ---: |
| Test video 5 | NVIDIA P1000 | Full HD | Keep original | 18.5 s |
| Test video 5 | NVIDIA P1000 | 4K at normal distance | Keep original | 26.9 s |
| Test video 5 | NVIDIA P1000 | 4K up close | Keep original | 31.1 s |
| Test video 5 | Intel QSV | Full HD |  30.69 % | 12.5 s |
| Test video 5 | Intel QSV | 4K at normal distance | Keep original | 24.3 s |
| Test video 5 | Intel QSV | 4K up close | Keep original | 32.5 s |
| Test video 4 | NVIDIA P1000 | Full HD | Keep original | 18.7 s |
| Test video 4 | NVIDIA P1000 | 4K at normal distance | Keep original | 29.0 s |
| Test video 4 | NVIDIA P1000 | 4K up close | Keep original | 34.7 s |
| Test video 4 | Intel QSV | Full HD | Keep original | 30.9 s |
| Test video 4 | Intel QSV | 4K at normal distance | Keep original | 40.1 s |
| Test video 4 | Intel QSV | 4K up close | Keep original | 48.9 s |
| Test video 5 | AMD 680M | Full HD | Keep original | 11.4 s |
| Test video 5 | AMD 680M | 4K at normal distance | Keep original | 23.3 s |
| Test video 5 | AMD 680M | 4K up close | Keep original | 35.7 s |
| Test video 4 | AMD 680M | Full HD | Keep original | 15.5 s |
| Test video 4 | AMD 680M | 4K at normal distance | Keep original | 28.6 s |
| Test video 4 | AMD 680M | 4K up close | Keep original | 35.4 s |

In test video 5, Intel ICQ 14 met the Full HD target with 30.69% savings. At normal 4K distance, ICQ 13 saved 13.67% but lost 6.21 points in the most demanding window (target 6). ICQ 12 lost 5.72 points but the clip grew 5.52%. The optimizer skipped conversion.

We also tested the full-episode path on Intel QSV, using five windows across the 47:50 runtime of test video 5. Analysis ended in 17.3 seconds within the 90-second budget. No setting met both quality and savings goals. ICQ 3 achieved a loss of 3.97/6.55 with estimated growth of 262.2% in the windows. The original was retained and the full episode was left unencoded.

The new perceptual canvas passed 223 Python tests and the UI suite. NVIDIA and Intel routes were verified with revision 24 profiles.

## Comparing perceptual targets for 4K at normal viewing distance

Nine movie and GPU pairs were compared in isolated environments. The test included 30 optimizer runs across five clips, three GPUs and two targets, with two retries for irregular cadence. Each search had a 90-second limit. SDR compared the current 6/9 target to 4.5/7. HDR10 and Dolby Vision compared 7.5/11 to 6/9. Values are maximum mean loss and P95 in VMAF points.

We used the original Test video 1 clip and the second calibration clips from Test video 2 at 10% and 70% and Test video 3 at 10% and 85%. SHA-256 verified all five files across systems. Each clip was optimized independently. Subsequent assessment used two aligned windows of 24 frames per clip. HDR tests measured the selected scene and another window five seconds later. Resolution, depth, range, timeline and metadata were checked.

| Video | GPU | Current · savings and mean loss/P95 | Proposed · savings and mean loss/P95 |
| --- | --- | --- | --- |
| Test video 1 | NVIDIA P1000 | 94.67 % · 5.95/6.33 | 91.04 % · 4.34/4.41 |
| Test video 1 | Intel QSV | 93.30 % · 5.47/6.69 | 88.69 % · 4.22/5.27 |
| Test video 1 | AMD 680M | 94.01 % · 5.67/6.01 | 90.57 % · 4.39/4.64 |
| Test video 2 | NVIDIA P1000 | 59.61 % · 7.20/9.77 | 37.16 % · 5.34/7.54 |
| Test video 2 | Intel QSV | 61.33 % · 7.96/11.90 (rejected) | Keep original |
| Test video 2 | AMD 680M | 64.03 % · 8.83/11.91 (rejected) | 48.37 % · 6.64/9.39 (rejected) |
| Test video 3 | NVIDIA P1000 | Keep original | Keep original |
| Test video 3 | Intel QSV | Keep original | Keep original |
| Test video 3 | AMD 680M | Keep original | Keep original |

All three GPUs met both targets for Test video 1. The proposal yielded 91.04% savings on NVIDIA, 90.57% on AMD and 88.69% on Intel. For Test video 2, only NVIDIA met the criteria in both scenes. Maximum mean loss fell from 7.20 to 5.34 and P95 from 9.77 to 7.54, with savings down 22.45 percentage points. The scenes used different settings. The full-length test used one setting throughout.

Independent checks found missed targets that the automatic search had overlooked. The HDR10 clip at 10% on AMD reached 6.64/9.39 against a target of 6/9. Intel repeated the 70% scene with B-frame reordering disabled in ICQ because DTS values were non-monotonic at the end of the clip. The test container applied this safeguard. Some Intel and NVIDIA searches reached the 90-second limit. Skipped cases indicate that no valid output was found within that budget.

### Full-length results with the proposed target

**Test video 1 · NVIDIA P1000**. Encoded and verified. Total savings 68.81%, CQ 24, maximum mean loss 3.11 and maximum P95 3.37 across 6 scenes. Both limits were met.

**Test video 2 · NVIDIA P1000**. Encoded and verified. Total savings 35.93%, CQ 20, maximum mean loss 6.36 and maximum P95 7.31 across 6 scenes. The scene at 70% exceeded the mean loss limit of 6 points. The optimizer measured six different positions and selected CQ 20 with maximum loss of 5.52 points. Independent assessment at 70% found 6.36 points. Earlier calibration with CQ 19 achieved 5.79/6.68 on both demanding scenes. It is a candidate for another full-length trial.

For Test video 3, the AMD queue's space reservation exceeded available capacity. The optimizer ran directly on the read-only original at six positions. All three candidates failed both limits at the third position, which the optimizer tested first. The lowest mean loss was 7.05 and P95 was 11.83. Analysis took 27.6 seconds and the original was retained.

### Audio and subtitle verification

For Test video 1, checks covered eight audio tracks and three subtitle tracks using hashes, packet counts and timing comparisons. The maximum difference was 0 µs. An independent diagnostic repeated the check using integer microseconds.

The HDR10 output of Test video 2 failed floating-point timing checks. Independent verification found 546 false rejections across three DTS tracks. Packet hashes and counts were verified across five audio and seven subtitle tracks. The maximum difference relative to video was exactly 3,000 µs, within the 3 ms limit. The result was recovered in an isolated queue and HDR10 metadata was validated. Section 6 describes the integer microsecond fix.

Compared with earlier NVIDIA Standard tests, Test video 1 saved 3.62 percentage points more with an increase of 0.30 in maximum mean loss. Test video 2 saved 11.24 percentage points less and reduced maximum mean loss by 1.40. These tests excluded full-length encodes with the previous perceptual target.

The normal-distance 4K targets remain 6/9 for SDR and 7.5/11 for HDR.
