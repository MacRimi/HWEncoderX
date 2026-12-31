import unittest
from unittest.mock import patch

from pydantic import ValidationError
from hwencoderx import media, output, policy, tracks
from hwencoderx.app import Settings
from hwencoderx.engine import DEFAULTS


def stream(index, kind, codec, language=None, **extra):
    return {'index': index, 'codec_type': kind, 'codec_name': codec,
            'tags': {'language': language} if language is not None else {}, **extra}


STREAMS = [stream(0, 'video', 'hevc'), stream(1, 'audio', 'aac', 'es-419'),
           stream(2, 'audio', 'dts', 'eng'), stream(3, 'audio', 'aac', 'spa'),
           stream(4, 'audio', 'aac', 'und'), stream(5, 'subtitle', 'subrip', 'fre'),
           stream(6, 'subtitle', 'subrip', 'spa', disposition={'forced': 1}),
           stream(7, 'subtitle', 'subrip')]
INFO = {'streams': STREAMS, 'codec': 'hevc', 'hdr': 'SDR', 'width': 1920, 'height': 1080,
        'duration': 10, 'video_index': 0, 'dv_profile': None, 'container': 'matroska'}
PROFILE = {**DEFAULTS, 'audio_mode': 'languages', 'audio_languages': ['spa'],
           'subtitle_mode': 'languages', 'subtitle_languages': ['fra']}
GPU = {'backends': [{'id': 'qsv', 'codecs': ['hevc']}], 'libplacebo': True}


class TrackSelectionTests(unittest.TestCase):
    def test_selects_all_tracks_in_wanted_languages_and_keeps_unknown(self):
        self.assertEqual([s['index'] for s in tracks.selected(INFO, PROFILE, 'audio')], [1, 3, 4])
        self.assertEqual([s['index'] for s in tracks.selected(INFO, PROFILE, 'subtitle')], [5, 7])
        self.assertEqual(tracks.language_code('fre'), 'fra')
        self.assertIsNone(tracks.language_code('und'))

    def test_default_copies_all_tracks(self):
        self.assertEqual(tracks.mapping(INFO, DEFAULTS), ['-map', '0:a?', '-map', '0:s?'])

    def test_an_empty_track_is_neither_mapped_nor_removed(self):
        broadcast = {**INFO, 'deep_read': True, 'container': 'mpegts', 'streams': [
            stream(0, 'video', 'hevc', width=1920), stream(1, 'audio', 'mp2', 'eng', sample_rate='48000'),
            stream(2, 'audio', 'mp2', 'spa', sample_rate='0', disposition={'default': 1})]}
        self.assertEqual(tracks.mapping(broadcast, DEFAULTS), ['-map', '0:1', '-map', '0:s?'])
        self.assertFalse(tracks.removes_tracks(broadcast, DEFAULTS))
        self.assertEqual([s['index'] for s in media.copy_streams(broadcast, DEFAULTS)], [0, 1])
        self.assertEqual(tracks.expected_flags(broadcast, DEFAULTS, 'audio'), [(True, False)])
        with self.assertRaisesRegex(ValueError, 'Ninguna pista de audio'):
            tracks.mapping(broadcast, PROFILE)
        # Only a complete read tells that a track is empty.
        self.assertEqual(tracks.mapping({**broadcast, 'deep_read': False}, DEFAULTS), ['-map', '0:a?', '-map', '0:s?'])

    def test_plan_maps_only_selected_tracks_and_copies_their_codecs(self):
        args, _ = media.plan('input.mkv', 'output.mkv', INFO, PROFILE, GPU)
        indexes = [args[i + 1] for i, value in enumerate(args) if value == '-map']
        self.assertEqual(indexes, ['0:0', '0:1', '0:3', '0:4', '0:5', '0:7'])
        self.assertEqual(args[args.index('-c:a') + 1], 'copy')
        self.assertEqual(args[args.index('-c:s') + 1], 'copy')

    def test_missing_selected_audio_blocks_output(self):
        info = {**INFO, 'streams': [stream(1, 'audio', 'aac', 'eng')]}
        with self.assertRaisesRegex(ValueError, 'Ninguna pista de audio'):
            tracks.mapping(info, PROFILE)

    def test_mp4_compatibility_only_checks_retained_tracks(self):
        info = {**INFO, 'streams': [STREAMS[1], STREAMS[2]]}
        self.assertEqual(output.validate_container(info, {**PROFILE, 'container': 'mp4'}), 'mp4')
        with self.assertRaisesRegex(ValueError, 'MP4'):
            output.validate_container(info, {**DEFAULTS, 'container': 'mp4'})

    def test_skip_compliant_does_not_skip_tracks_to_remove(self):
        self.assertTrue(policy.compliant(INFO, DEFAULTS))
        self.assertFalse(policy.compliant(INFO, PROFILE))

    def test_verifier_accepts_selected_tracks_and_rejects_wrong_language(self):
        chosen = [STREAMS[i] for i in [0, 1, 3, 4, 5, 7]]
        with patch.object(media, 'probe', return_value={**INFO, 'streams': chosen}):
            media.verify_output(INFO, 'output.mkv', 'hevc', PROFILE)
        chosen[1] = stream(1, 'audio', 'aac', 'eng')
        with patch.object(media, 'probe', return_value={**INFO, 'streams': chosen}):
            with self.assertRaisesRegex(ValueError, 'pistas audio'):
                media.verify_output(INFO, 'output.mkv', 'hevc', PROFILE)

    def test_api_normalizes_aliases_and_requires_language_selection(self):
        settings = Settings(audio_mode='languages', audio_languages=['ES', 'spa', 'en-US'])
        self.assertEqual(settings.audio_languages, ['spa', 'eng'])
        for args in [{'audio_mode': 'languages'}, {'subtitle_mode': 'languages', 'subtitle_languages': ['und']}]:
            with self.assertRaises(ValidationError):
                Settings(**args)


class DispositionTests(unittest.TestCase):
    def fixture(self, audio_default, subtitle_default):
        streams = [stream(0, 'video', 'hevc'),
                   stream(1, 'audio', 'aac', 'und'),
                   stream(2, 'audio', 'dts', 'spa'),
                   stream(3, 'audio', 'eac3', 'spa'),
                   stream(4, 'audio', 'ac3', 'spa'),
                   stream(5, 'audio', 'aac', 'eng'),
                   stream(6, 'subtitle', 'subrip', 'spa', disposition={'forced': 1}),
                   stream(7, 'subtitle', 'subrip', 'spa'),
                   stream(8, 'subtitle', 'subrip', 'eng')]
        for entry in streams:
            flags = entry.setdefault('disposition', {})
            flags['default'] = int(entry['index'] in (audio_default, subtitle_default))
        return {**INFO, 'streams': streams}

    def test_retained_defaults_and_forced_flags_are_preserved(self):
        info = self.fixture(3, 7)
        profile = {**PROFILE, 'subtitle_languages': ['spa']}
        self.assertEqual(tracks.expected_flags(info, profile, 'audio'),
                         [(False, False), (False, False), (True, False), (False, False)])
        self.assertEqual(tracks.expected_flags(info, profile, 'subtitle'), [(False, True), (True, False)])

    def test_removed_default_promotes_first_identified_audio_but_no_subtitle(self):
        info = self.fixture(5, 8)
        profile = {**PROFILE, 'subtitle_languages': ['spa']}
        flags = tracks.disposition_args(info, profile)
        self.assertEqual(flags[flags.index('-disposition:a:0') + 1], '-default-forced')
        self.assertEqual(flags[flags.index('-disposition:a:1') + 1], '+default-forced')
        self.assertEqual(flags[flags.index('-disposition:s:0') + 1], '-default+forced')
        self.assertEqual(flags[flags.index('-disposition:s:1') + 1], '-default-forced')

    def test_no_processing_preserves_default_and_forced(self):
        info = self.fixture(5, 8)
        self.assertEqual(tracks.expected_flags(info, DEFAULTS, 'audio')[-1], (True, False))
        self.assertEqual(tracks.expected_flags(info, DEFAULTS, 'subtitle'), [(False, True), (False, False), (True, False)])

    def test_verifier_detects_lost_forced_flag(self):
        info = self.fixture(3, 7)
        with patch.object(media, 'probe', return_value=info):
            media.verify_output(info, 'output.mkv', 'hevc', DEFAULTS)
        changed = {**info, 'streams': [{**s, 'disposition': {**s['disposition'], 'forced': 0}} for s in info['streams']]}
        with patch.object(media, 'probe', return_value=changed):
            with self.assertRaisesRegex(ValueError, 'predeterminada o forzada'):
                media.verify_output(info, 'output.mkv', 'hevc', DEFAULTS)

    def test_mp4_fallback_prefers_forced_subtitle_and_first_identified_audio(self):
        info = self.fixture(5, 8)
        profile = {**PROFILE, 'container':'mp4', 'subtitle_languages':['spa']}
        self.assertEqual(tracks.expected_flags(info, profile, 'subtitle'), [(True, True), (False, False)])
        self.assertEqual(tracks.expected_flags(info, profile, 'audio'), [(False, False), (True, False), (False, False), (False, False)])
