# Perceptual mode

HWEncoderX uses VMAF in perceptual mode to tune video conversion or recompression for your screen and viewing distance. The GPU encodes scenes from the original at several settings. The encoding engine compares the samples to find the setting that saves the most space within the quality limits.

## How far do you sit from the TV?

Measure **D** from the screen to your eyes while seated. The screen size in inches is the diagonal. HWEncoderX calculates the screen height **H** and divides D by H. Move the sliders to see how the model changes.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Distance from a TV screen to the eyes of a person seated on a sofa" width="2172" height="724">
    <span class="height">H = <b data-height>0.81</b> m</span>
    <span class="distance">D = <b data-distance>3.00</b> m</span>
  </div>
  <div class="controls">
    <label>Screen diagonal <b><output data-inches>65</output>″</b>
      <input type="range" name="inches" min="10" max="200" value="65" step="1">
    </label>
    <label>Distance to your eyes <b><output data-meters>3.00</output> m</b>
      <input type="range" name="distance" min="0.3" max="12" value="3" step="0.1">
    </label>
  </div>
  <output class="result" aria-live="polite">D / H = <b data-ratio>3.71</b> · 4K <b data-model>3H</b> · SDR <b data-target>6 / 9</b></output>
  <p>Example for a 16:9 4K screen. The diagram is schematic. The result shows the model and the mean and P95 loss limits for SDR.</p>
</div>

A 65-inch screen is about 81 cm high. At 3 m, you sit 3.71 screen heights away. At 1.5 m, that distance is 1.85 screen heights. When you sit closer, both details and defects occupy more of your field of view. In **Custom**, HWEncoderX uses the 4K 1.5H model below 2.25H and the 3H model from that point onward. Full HD uses 3H.

## How quality loss is measured

**VMAF** (*Video Multi-Method Assessment Fusion*) is a visual quality metric that Netflix developed with university researchers and released as an [open-source project on GitHub](https://github.com/Netflix/vmaf). Its models combine image measurements to estimate how viewers would rate video quality. They are trained on ratings collected under controlled conditions. A texture that loses detail or a sky that breaks into bands of colour can lower the score.

HWEncoderX selects the VMAF model for the target display and the dynamic range of the video (SDR or HDR). At 48 frames per second and above, it uses the high-frame-rate variant.

For a 90-minute film, HWEncoderX takes six samples across the video. It aligns frames and compares the original with itself and with each compressed version. For a 4K TV, both images are evaluated at 3840 × 2160. For HDR10+ and Dolby Vision 8.1, the app measures the compatible HDR base layer and checks metadata separately.

Frame loss is the reference score minus the output score, with negative differences counted as zero. A change from 98 to 94 means a loss of 4 points. The **mean** summarizes the scene. The **95th percentile (P95)** helps reveal losses the mean can hide. A P95 of 7 points means that at least 95% of the measured frames lost 7 points or less.

## Where the limits come from

HWEncoderX set these limits through compression tests on different GPUs. VMAF supplies the scores. The project determines the acceptable loss for each viewing condition. Both limits apply to every scene, and the highest mean and P95 can occur in different scenes. These are VMAF points. They do not predict savings or guarantee identical picture quality.

| Display / Model | SDR target | HDR target |
| --- | ---: | ---: |
| Full HD · 3H | 3.5 / 7 | 5 / 9 |
| 4K at normal viewing distance · 3H | 6 / 9 | 7.5 / 11 |
| 4K up close · 1.5H | 3 / 6 | 4 / 8 |

At normal 4K viewing distance, the SDR mean loss limit is 6 points. In test video 1, tightening the limit to 4.5 on NVIDIA reduced video savings for the clip from 94.67% to 91.04%. Maximum mean loss fell from 5.95 to 4.34 points.

## One video on three displays

An H.264 sample at 1920 × 960 converted to HEVC with Intel Quick Sync (ICQ 14) was 30.69% smaller.

| Display / Model | Mean / P95 | SDR | Result |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3.40 / 4.30 | 3.5 / 7 | Both pass |
| 4K at normal viewing distance · 3H | 6.52 / 7.63 | 6 / 9 | Mean exceeds limit |
| 4K up close · 1.5H | 5.89 / 7.16 | 3 / 6 | Both exceed limits |

## Set up a rule

In **Conversion profile**, select **Convert** or **Recompress**, enable **Perceptual mode** and choose the target display. For a 1080p movie on a 4K TV, choose your viewing distance and keep the original resolution. The analysis simulates 4K playback and the file stays at 1080p.

Analysis has a budget of up to 90 seconds. For a standalone video, HWEncoderX retains the original if no tested setting saves space and meets both limits. It also checks the final size and bitrate. For ISO titles, conversion and recompression prioritize completing the title and report any missed target. Use **Files → Test settings** to compare a scene first.

If no H.265 setting reduces video size within the quality limits, HWEncoderX checks the audio filter. If the filter removes tracks, it copies the original video and saves the selected tracks only when the final file is smaller. If all audio tracks are retained, it skips the job.

## Sources and measurements

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Perceptual mode](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Tests on three GPUs](validacion-perfiles-gpu.md)
