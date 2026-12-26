# Synthetic HDR10 capability probe

`hdr10.mkv` contains four generated gray frames at 256×256, 25 FPS, HEVC Main10, BT.2020 non-constant-luminance/PQ with limited range. It contains generated mastering-display metadata (BT.2020-D65, 1000/0.0001 nits) and MaxCLL/MaxFALL (790/152), solely to verify metadata round-trips. It contains no user media, audio or copyrighted reference footage.

The frames were generated offline with FFmpeg and libx265; mastering display and light-level metadata were supplied when generating the gray pattern. Explicit HEVC VUI was applied before Matroska packaging. The 256×256 dimensions satisfy the minimum decoding width of the tested Pascal NVDEC device. The application reads this packaged file and never patches user media for the probe.

This verifies a specific GPU/driver/encoder path on a tiny fixture. It does not certify perceptual quality, maximum resolution, HDR10+ dynamics, Dolby Vision profiles or availability of enough resources for a real file. Normal per-job checks and output verification remain mandatory.
