#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p data/input
test ! -e data/input/h264-audio-subtitles.mkv
printf '1\n00:00:00,000 --> 00:00:06,000\nHWEncoderX · prueba de subtítulos\n' > data/input/captions.srt
chown -R 10001:10001 data/input
# These are synthetic fixtures only; software encoding here creates INPUTS, never app outputs.
docker run --rm --cpus=2 --user 10001:10001 -v "$PWD/data/input:/fixtures" --entrypoint /usr/lib/jellyfin-ffmpeg/ffmpeg hwencoderx:4.0-alpha -hide_banner -v error -f lavfi -i testsrc2=size=1280x720:rate=25 -f lavfi -i sine=frequency=440:sample_rate=48000 -i /fixtures/captions.srt -t 8 -map 0:v -map 1:a -map 2:s -c:v libx264 -preset ultrafast -c:a aac -c:s srt /fixtures/h264-audio-subtitles.mkv
docker run --rm --cpus=2 --user 10001:10001 -v "$PWD/data/input:/fixtures" --entrypoint /usr/lib/jellyfin-ffmpeg/ffmpeg hwencoderx:4.0-alpha -hide_banner -v error -f lavfi -i testsrc2=size=640x360:rate=25 -f lavfi -i sine=frequency=880:sample_rate=48000 -t 5 -c:v mpeg4 -c:a pcm_s16le /fixtures/mpeg4-pcm.mov
docker run --rm --cpus=2 --device /dev/dri --group-add 993 --user 10001:10001 -v "$PWD/data/input:/fixtures" --entrypoint /usr/lib/jellyfin-ffmpeg/ffmpeg hwencoderx:4.0-alpha -hide_banner -v error -init_hw_device qsv=enc,child_device=/dev/dri/renderD128 -f lavfi -i testsrc2=size=1280x720:rate=25 -f lavfi -i sine=frequency=660:sample_rate=48000 -t 6 -vf format=p010le -c:v hevc_qsv -global_quality 23 -color_primaries bt2020 -color_trc smpte2084 -colorspace bt2020nc -bsf:v hevc_metadata=colour_primaries=9:transfer_characteristics=16:matrix_coefficients=9 -c:a aac /fixtures/hevc-hdr10.mkv
# Stability guard applies in application; mark only finished synthetic files as stable.
touch -d '2 minutes ago' data/input/*.mkv data/input/*.mov
