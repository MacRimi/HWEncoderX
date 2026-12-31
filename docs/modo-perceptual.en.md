# Perceptual mode

Perceptual mode tunes the compression of each video to the screen you watch it on and your distance from it. The GPU encodes scenes from the original at several settings. HWEncoderX uses VMAF to compare each sample with the original and finds the setting that saves the most space within the quality limits.

## How far do you sit from the TV?

Measure the distance **D** from the screen to your eyes when you sit on the sofa. The screen size in inches is the diagonal. HWEncoderX calculates the screen height **H** and divides D by H. Move the sliders to see how the model changes.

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

**VMAF** (*Video Multi-Method Assessment Fusion*) is a visual quality metric that Netflix developed with university researchers and released as an [open-source project on GitHub](https://github.com/Netflix/vmaf). Its models combine image measurements to estimate how viewers would rate video quality. They are trained on ratings collected under controlled conditions. A texture that loses detail or a sky that breaks into bands of color can lower the score.

HWEncoderX selects the VMAF model for the target display and the dynamic range of the result (SDR or HDR). If a rule converts HDR to SDR, the SDR model and limits apply. At 48 frames per second and above, it uses the high-frame-rate variant.

For a 90-minute movie, HWEncoderX takes six samples across the video. It aligns frames and compares the original with itself and with each compressed version. For a 4K TV, both images are presented at 3840 × 2160 during the analysis. For HDR10+ and Dolby Vision 8.1, it measures the compatible HDR layer and checks the metadata separately.

The loss for each frame is the reference score minus the score of the result, with negative differences counted as zero. A drop from 98 to 94 means a loss of 4 points. The **mean** summarizes the scene. The **95th percentile (P95)** helps reveal losses the mean can hide. A P95 of 7 points means that at least 95% of the measured frames lost 7 points or less.

## Where the limits come from

VMAF supplies the scores. HWEncoderX sets the acceptable loss from [compression tests on three GPUs](validacion-perfiles-gpu.md). In every scene, the mean and the P95 must stay within their respective limits. The worst mean and the worst P95 can occur in different scenes. The values are VMAF points, and staying within them means that the samples passed the test.

| Display / Model | SDR target | HDR target |
| --- | ---: | ---: |
| Full HD · 3H | 3.5 / 7 | 5 / 9 |
| 4K at the usual distance · 3H | 6 / 9 | 7.5 / 11 |
| 4K up close · 1.5H | 3 / 6 | 4 / 8 |

For 4K at the usual distance, the mean loss limit for SDR is 6 points. When a limit of 4.5 points was tried on NVIDIA with test video 1, the video savings for the clip went from 94.67% to 91.04%. Maximum mean loss fell from 5.95 to 4.34 points. The comparison shows how much space it cost to keep more detail in that clip.

<span id="one-video-on-three-displays"></span>

## One video under three viewing conditions

An H.264 sample at 1920 × 960 converted to HEVC with Intel Quick Sync (ICQ 14) was 30.69% smaller.

| Display / Model | Mean loss / P95 | SDR limit | Result |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3.40 / 4.30 | 3.5 / 7 | Meets both |
| 4K at the usual distance · 3H | 6.52 / 7.63 | 6 / 9 | Exceeds the mean limit |
| 4K up close · 1.5H | 5.89 / 7.16 | 3 / 6 | Exceeds both |

If you watch the video on a 4K TV at the usual distance, perceptual mode looks for another setting. If you choose Full HD, this setting meets both limits. The savings for the whole file depend on the other scenes and on the audio and subtitle tracks.

## Set up a rule

1. In **Conversion profile**, open a rule that uses **Convert video** or **Recompress video**.
2. Turn on **Perceptual mode** and choose the **Target display**: **Full HD · 1080p**, **4K · Usual distance**, **4K · Close viewing** or **Custom**, which asks for the screen resolution, its size in inches and the distance.
3. Under **Convert video**, leave **Output resolution** set to **Original**. **Recompress video** does not show that field and always keeps the resolution. A 1080p movie for a 4K TV stays at 1080p, and the analysis simulates its playback in 4K. When converting to SDR, **Automatic · Based on viewing conditions** lets the analysis choose a lower resolution as well.
4. Save the rule and use **Files → Test settings** to try a scene before processing the whole video.

The analysis takes up to 90 seconds per video and needs [temporary space on the container’s disk](guia-hwencoderx.md#free-space).

### If no setting meets the limits

| Video | Result |
| --- | --- |
| Standalone video | It is skipped and the original is kept. |
| **Recompress video** on H.265 with an audio filter that removes tracks | The video is copied untouched with the selected tracks. The result is saved only if it is smaller. |
| ISO title | The best measured option is saved, with a warning. |

For an ISO, the preferred result is the smallest one that meets the limits and saves space. If only larger files meet them, the smallest of those is chosen. If no option meets them, HWEncoderX chooses the one with the best quality among those that save space or, if all of them grow, the one with the best measured quality. If the analysis runs out of time, the choice is made among the options already measured. When there is no usable measurement, **Prioritize quality** is applied.

## Sources and measurements

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Perceptual mode](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Tests on three GPUs](validacion-perfiles-gpu.md)
