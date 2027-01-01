import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from hwencoderx import app, catalog, disc_catalog, iso, library, media, perceptual, policy
from hwencoderx.engine import Engine


def title(number, duration, clips):
    return {'playlist': number, 'duration': duration, 'width': 3840, 'height': 2160,
            'codec': 'hevc', 'chapters': [0, 90000], 'size': 100, 'clips': clips,
            'audio': [{'codec': 'dts', 'language': 'spa'}], 'subtitle': []}


class IsoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.engine = Engine(base / 'data', base / 'input', base / 'output')
        self.addCleanup(self.engine.db.close)
        self.image = self.engine.source / 'series' / 'Disc.ISO'
        self.image.parent.mkdir(parents=True)
        self.image.write_bytes(b'iso')
        os.utime(self.image, (time.time() - 60,) * 2)
        self.relative = 'series/Disc.ISO'
        self.titles = iso.suggest([title(801, 3534, ['20']), title(802, 3896, ['21']),
                                   title(803, 3707, ['22']), title(201, 152, ['04'])])

    def test_suggest_episodes_but_keep_alternate_playlists(self):
        self.assertEqual([t['playlist'] for t in self.titles if t['suggested']], [801, 802, 803])
        film = iso.suggest([title(349, 9807, ['334', '335']), title(348, 9807, ['334', '335']),
                            title(335, 9698, ['335']), title(95, 4690, ['98'])])
        self.assertEqual([t['playlist'] for t in film if t['suggested']], [348])
        self.assertEqual(len(film), 4)

    def test_looping_menu_is_not_suggested_as_an_episode(self):
        film = title(0, 5303.965, ['00001'])
        menu = title(2, 4620, ['00002'] * 77)
        menu['chapters'] = [0]
        for duration in (4620, 6000):
            menu['duration'] = duration
            titles = iso.suggest([film, menu, title(1, 142, ['00000'])])
            self.assertEqual([t['playlist'] for t in titles if t['suggested']], [0])
            self.assertEqual(len(titles), 3)
        menu = title(95, 5884.92, ['00099'] * 100 + ['00098'])
        film = title(1, 7010, ['00370'])
        titles = iso.suggest([film, menu])
        self.assertEqual([t['playlist'] for t in titles if t['suggested']], [1])

    def test_mpeg2_probe_warning_does_not_hide_other_errors(self):
        warning = b'[mpeg2video @ 0x1234abcd] Invalid frame dimensions 0x0.\n    Last message repeated 8 times\n'
        self.assertTrue(iso.only_mpeg2_startup_warning(io.BytesIO(warning)))
        self.assertFalse(iso.only_mpeg2_startup_warning(io.BytesIO(warning + b'Corrupt packet\n')))

    def test_inventory_and_disabled_profiles_do_not_open_or_enqueue_discs(self):
        self.engine.gpu = {'ready': True, 'backends': []}
        with patch.object(iso, 'inspect') as inspect:
            self.assertTrue(self.engine.files()[0]['iso'])
            self.assertEqual(self.engine.scan()['added'], 0)
            inspect.assert_not_called()
        with self.assertRaises(ValueError):
            self.engine.enqueue(self.relative)

    def test_scans_queue_selected_iso_titles_once_and_use_codec_rules(self):
        self.engine.gpu = {'ready': True, 'backends': []}
        self.engine.configure({'automatic': True})
        rules = [
            {'id': 'audio', 'name': 'audio', 'enabled': True,
             'settings': {'input_extensions': ['.iso'], 'input_codecs': ['hevc']}},
            {'id': 'blueray', 'name': 'blueray', 'enabled': True,
             'settings': {'input_extensions': ['.iso'], 'input_codecs': ['h264']}},
        ]
        self.engine.configure_rules({'rules': rules, 'fallback': 'skip'})
        self.titles[0]['codec'] = 'h264'
        self.titles[2]['codec'] = 'vc1'
        with patch.object(iso, 'inspect', return_value=self.titles) as inspect:
            self.assertEqual(self.engine.scan(automatic=True)['added'], 2)
            self.assertEqual(self.engine.scan()['added'], 0)
            for job in self.engine.jobs():
                self.engine.update(job['id'], state='completed')
            self.assertEqual(self.engine.scan(automatic=True)['added'], 0)
            inspect.assert_called_once()
        jobs = {j['settings']['_iso']['playlist']: j for j in self.engine.jobs()}
        self.assertEqual(set(jobs), {801, 802})
        for number, name in [(801, 'blueray'), (802, 'audio')]:
            info = {**jobs[number]['info'], 'hdr': 'SDR'}
            profile, _ = self.engine.route_profile(self.image, info, disc=jobs[number]['settings']['_iso'])
            self.assertEqual(profile['_rule_name'], name)

    def test_hevc_in_video_rule_does_not_allow_hevc_in_iso(self):
        self.engine.gpu = {'ready': True, 'backends': []}
        rules = [
            {'id': 'audio', 'name': 'audio', 'enabled': True,
             'settings': {'input_extensions': ['.mkv'], 'input_codecs': ['hevc']}},
            {'id': 'blueray', 'name': 'blueray', 'enabled': True,
             'settings': {'input_extensions': ['.iso'], 'input_codecs': ['h264']}},
        ]
        self.engine.configure_rules({'rules': rules, 'fallback': 'skip'})
        with patch.object(iso, 'inspect', return_value=self.titles):
            disc = self.engine.inspect_iso(self.relative)
            self.assertFalse(any(t['convertible'] for t in disc['titles']))
            self.assertEqual(self.engine.scan()['added'], 0)
            for selection in (None, [801]):
                with self.assertRaisesRegex(ValueError, 'códec'):
                    self.engine.enqueue_iso(self.relative, disc['fingerprint'], selection, 'convert')
            self.assertFalse(self.engine.jobs())
            profile, _ = self.engine.route_profile(self.engine.source / 'movie.mkv', {'codec': 'hevc', 'hdr': 'SDR'})
            self.assertEqual(profile['_rule_name'], 'audio')
            rules[1]['settings']['input_codecs'].append('hevc')
            self.engine.configure_rules({'rules': rules, 'fallback': 'skip'})
            self.assertTrue(self.engine.inspect_iso(self.relative)['titles'][0]['convertible'])
            self.engine.enqueue_iso(self.relative, disc['fingerprint'], [801], 'convert')
            rules[1]['settings']['input_codecs'].remove('hevc')
            self.engine.configure_rules({'rules': rules, 'fallback': 'skip'})
            job = dict(self.engine.db.execute('SELECT * FROM jobs').fetchone())
            with patch.object(self.engine, 'extract_iso') as extract:
                self.engine.execute(job)
                extract.assert_not_called()
            self.assertEqual(self.engine.jobs()[0]['state'], 'skipped')

    def test_legacy_resolution_filter_does_not_exclude_hevc_titles(self):
        self.engine.gpu = {'ready': True, 'backends': []}
        self.engine.configure({'automatic': True})
        rule = {'id': '4k', 'name': 'iso 4k', 'enabled': True,
                'settings': {'input_extensions': ['.iso'], 'input_codecs': ['hevc'], 'input_resolution': '4k',
                             'operation': 'recompress', 'resolution': '720'}}
        self.engine.configure_rules({'rules': [rule], 'fallback': 'skip'})
        self.titles[0].update(width=1920, height=1080)
        self.titles[1].update(width=3840, height=2160)
        self.titles[2].update(width=4096, height=2160)
        with patch.object(iso, 'inspect', return_value=self.titles):
            disc = self.engine.inspect_iso(self.relative)
            self.assertEqual([t['convertible'] for t in disc['titles'][:3]], [True, True, True])
            self.assertEqual(self.engine.scan(automatic=True)['added'], 3)
            self.assertEqual({j['settings']['_iso']['playlist'] for j in self.engine.jobs()}, {801, 802, 803})
            self.assertEqual(self.engine.scan()['added'], 0)
        settings = self.engine.routing['rules'][0]['settings']
        self.assertNotIn('input_resolution', settings)
        self.assertEqual(settings['resolution'], 'original')
        self.assertNotIn('input_resolution', app.Settings(input_resolution='4k').model_dump())

    def test_recompression_omits_titles_before_extraction_when_no_card_encodes_them(self):
        self.engine.gpu = {'ready': True, 'error': '', 'backends': [
            {'id': 'vaapi', 'gpu_id': 'card', 'name': 'card', 'codecs': ['h264']}]}
        rule = {'id': 'iso', 'name': 'iso', 'enabled': True,
                'settings': {'input_extensions': ['.iso'], 'operation': 'recompress'}}
        self.engine.configure_rules({'rules': [rule], 'fallback': 'skip'})
        for title in self.titles:
            title['codec'] = 'hevc'
        with patch.object(iso, 'inspect', return_value=self.titles):
            disc = self.engine.inspect_iso(self.relative)
            self.assertFalse(any(title['convertible'] for title in disc['titles']))
            self.assertIn('Recomprimir vídeo', disc['titles'][0]['reason'])
            result = self.engine.scan()
            self.assertEqual((result['added'], result['skipped'], result['errors']), (0, 1, []))
            with self.assertRaisesRegex(ValueError, 'Recomprimir vídeo no está disponible'):
                self.engine.enqueue_iso(self.relative, disc['fingerprint'], [801], 'convert')
            # With a chosen card missing the titles wait, and nothing is extracted meanwhile.
            waiting = {**rule, 'settings': {**rule['settings'], 'gpus': ['pci:01', 'pci:02']}}
            self.engine.gpu['backends'][0]['gpu_id'] = 'pci:01'
            self.engine.configure_rules({'rules': [waiting], 'fallback': 'skip'})
            self.engine.enqueue_iso(self.relative, disc['fingerprint'], [801], 'convert')
            with patch.object(self.engine, 'launch') as launch:
                self.engine.dispatch_once()
            launch.assert_not_called()
            self.assertEqual(self.engine.jobs()[0]['state'], 'queued')
            self.assertEqual(self.engine.missing_cards, {'pci:02'})
            # A second rule that converts the codec keeps the titles available.
            self.engine.configure_rules({'rules': [rule, {**rule, 'id': 'b', 'name': 'b', 'settings': {
                'input_extensions': ['.iso'], 'operation': 'convert', 'codec': 'h264'}}], 'fallback': 'skip'})
            self.assertTrue(self.engine.inspect_iso(self.relative)['titles'][0]['convertible'])

    def test_scans_respect_disc_manual_selection_and_stop_during_analysis(self):
        self.engine.gpu = {'ready': True, 'backends': []}
        self.engine.configure({'automatic': True, 'input_extensions': ['.iso']})
        def disable(path):
            self.engine.configure({'automatic': False})
            return self.titles
        with patch.object(iso, 'inspect', side_effect=disable):
            self.assertEqual(self.engine.scan(automatic=True)['added'], 0)
            disc = self.engine.inspect_iso(self.relative)
            self.engine.enqueue_iso(self.relative, disc['fingerprint'], [801], 'extract')
            self.assertEqual(self.engine.scan()['added'], 0)
            self.assertEqual(len(self.engine.jobs()), 1)
            self.assertEqual(self.engine.jobs()[0]['settings']['_iso']['action'], 'extract')

    def test_only_stable_contained_images_and_valid_selections(self):
        with patch.object(iso, 'inspect', return_value=self.titles) as inspect:
            with self.assertRaises(ValueError):
                self.engine.inspect_iso('../Disc.ISO')
            self.assertEqual(inspect.call_count, 0)
            disc = self.engine.inspect_iso(self.relative)
            for bad in ([801, 801], [999], []):
                with self.assertRaises(ValueError):
                    self.engine.enqueue_iso(self.relative, disc['fingerprint'], bad, 'extract')
            self.assertEqual(len(self.engine.jobs()), 0)
            self.image.write_bytes(b'changed')
            os.utime(self.image, (time.time() - 60,) * 2)
            with self.assertRaises(ValueError):
                self.engine.enqueue_iso(self.relative, disc['fingerprint'], [801], 'extract')

    def test_title_jobs_are_distinct_and_publish_without_overwriting(self):
        with patch.object(iso, 'inspect', return_value=self.titles):
            disc = self.engine.inspect_iso(self.relative)
            self.engine.enqueue_iso(self.relative, disc['fingerprint'], [801, 802], 'extract')
            with self.assertRaises(ValueError):
                self.engine.enqueue_iso(self.relative, disc['fingerprint'], [801], 'extract')

        def extract(job, source, target, settings):
            target.write_bytes(str(settings['playlist']).encode())
            return {'bit_depth': 10, 'codec': 'hevc', 'hdr': 'HDR10', 'streams': []}

        with patch.object(self.engine, 'extract_iso', side_effect=extract), patch.object(library, 'ensure_artwork'):
            for row in self.engine.db.execute('SELECT * FROM jobs').fetchall():
                self.engine.execute(dict(row))
        items = library.entries(self.engine)
        self.assertEqual(len(items), 2)
        request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=self.engine)))
        for item in items:
            self.assertEqual(app.processed_detail(item['id'], request)['id'], item['id'])
            self.assertTrue(Path(item['output']).is_file())
            self.assertEqual(Path(item['output']).parent, self.engine.destination / 'series' / 'Disc')
        self.assertEqual(self.image.read_bytes(), b'iso')

    def test_iso_conversion_and_recompression_publish_verified_video_even_if_larger(self):
        card = {'id': 'nvenc', 'name': 'GPU', 'codecs': ['hevc']}
        self.engine.gpu = {'ready': True, 'backends': [card]}
        for operation, codec, use_perceptual in [('convert', 'h264', True), ('recompress', 'hevc', False)]:
            with self.subTest(operation=operation):
                settings = {'input_extensions': ['.iso'], 'input_codecs': [codec], 'operation': operation,
                            'codec': 'hevc', 'perceptual': use_perceptual, 'skip_compliant': True}
                self.engine.configure_rules({'rules': [{'id': 'disc', 'name': 'Blu-ray', 'enabled': True,
                                                         'settings': settings}], 'fallback': 'skip'})
                self.titles[0]['codec'] = codec
                with patch.object(iso, 'inspect', return_value=self.titles):
                    self.engine.iso_cache.clear()
                    disc = self.engine.inspect_iso(self.relative)
                    ident = self.engine.enqueue_iso(self.relative, disc['fingerprint'], [801], 'convert')[0]
                job = dict(self.engine.db.execute('SELECT * FROM jobs WHERE id=?', (ident,)).fetchone())
                info = {'duration': 300, 'video_index': 0, 'codec': codec, 'hdr': 'SDR', 'width': 1920,
                        'height': 1080, 'bit_depth': 8, 'fps': 25, 'dv_profile': None,
                        'streams': [{'index': 0, 'codec_type': 'video', 'codec_name': codec}]}
                def extract(job, source, target, disc):
                    target.write_bytes(b'original')
                    return info
                def plan(source, target, info, settings, *args):
                    self.assertEqual(settings['codec'], 'hevc')
                    return ['ffmpeg', '-hwaccel', 'cuda', '-vf', 'scale_cuda', '-progress', 'pipe:1', str(target)], 'nvenc'
                def encode(args, **kwargs):
                    Path(args[-1]).write_bytes(b'encoded video')
                    return Mock(stdout=[], wait=Mock(return_value=0), poll=Mock(return_value=0))
                with patch.object(self.engine, 'extract_iso', side_effect=extract), \
                        patch.object(disc_catalog, 'identify', return_value={'title': 'Serie', 'media_type': 'tv',
                                                                           'season': 1, 'episode': 1}), \
                        patch.object(media, 'compatible_engines', return_value=[card]), \
                        patch.object(perceptual, 'optimize', side_effect=perceptual.NoCandidate({'time_limited': True})), \
                        patch.object(media, 'plan_verified', side_effect=plan), \
                        patch.object(media, 'verify_output', return_value={**info, 'codec': 'hevc'}), \
                        patch.object(self.engine, 'analyze_packets', side_effect=[{'sizes': {'0': 8}}, {'sizes': {'0': 13}}]), \
                        patch.object(self.engine, 'estimate_growth') as estimate, \
                        patch('hwencoderx.engine.subprocess.Popen', side_effect=encode):
                    self.engine.execute(job)
                estimate.assert_not_called()
                result = next(j for j in self.engine.jobs() if j['id'] == ident)
                self.assertEqual(result['state'], 'completed', result['detail'])
                self.assertEqual(result['info']['output']['codec'], 'hevc')
                self.assertEqual(result['resolved']['video_processing'], 'gpu')
                self.assertIn('más que el original', result['detail'])
                self.assertEqual(Path(result['output']).read_bytes(), b'encoded video')
                self.assertEqual(result['settings']['operation'], operation)

    def test_iso_avc_copy_selects_tracks_and_checks_video_payload(self):
        info = {'streams': [
            {'index': 0, 'codec_type': 'video', 'codec_name': 'h264'},
            {'index': 1, 'codec_type': 'audio', 'tags': {'language': 'eng'}, 'disposition': {'default': 1}},
            {'index': 2, 'codec_type': 'audio', 'tags': {'language': 'spa'}},
        ]}
        settings = {'operation': 'copy', 'audio_mode': 'languages', 'audio_languages': ['spa']}
        tracks = [{'id': n + 4, 'properties': {'number': n + 1}} for n in range(3)]
        args = media.plan_iso_avc_copy('in.mkv', 'out.mkv', info, settings,
                                       lambda _: json.dumps({'tracks': tracks}))
        self.assertEqual(args[args.index('--audio-tracks') + 1], '6')
        self.assertIn('6:1', args)
        self.assertIn('--no-subtitle', args)
        digest = '0,v,SHA256=' + 'a' * 64
        media.verify_avc_payload('in.mkv', 'out.mkv', Mock(return_value=digest))
        runner = Mock(return_value=digest)
        media.verify_avc_payload('in.ts', 'out.mkv', runner, info={'deep_read': True})
        self.assertEqual(['-probesize' in call.args[0] for call in runner.call_args_list], [True, False])
        with self.assertRaises(ValueError):
            media.verify_avc_payload('in.mkv', 'out.mkv', Mock(side_effect=[digest, digest + 'b']))

    def test_auto_selection_and_iso_profile_do_not_match_regular_mkv(self):
        self.engine.gpu = {'ready': True, 'backends': []}
        rules = [{'id': ext, 'name': ext, 'enabled': True, 'settings': {'input_extensions': [ext]}}
                 for ext in ('.mkv', '.iso')]
        self.engine.configure_rules({'rules': rules, 'fallback': 'skip'})
        with patch.object(iso, 'inspect', return_value=self.titles):
            file = self.engine.files()[0]
            self.assertTrue(file['iso_convert'])
            body = app.IsoSelection(path=self.relative, fingerprint=file['source_fingerprint'])
            self.assertEqual(body.action, 'convert')
            with self.assertRaises(ValueError):
                app.IsoSelection(path=self.relative, fingerprint=file['source_fingerprint'], action='extract')
            ids = self.engine.enqueue_iso(body.path, body.fingerprint, body.playlists, body.action)
            self.assertEqual(len(ids), 3)
            self.assertEqual({j['settings']['_iso']['playlist'] for j in self.engine.jobs()}, {801, 802, 803})
        staged = self.engine.source / 'title.mkv'
        info = {'codec': 'hevc', 'hdr': 'SDR'}
        normal, _ = self.engine.route_profile(staged, info)
        settings, _ = self.engine.route_profile(staged, info, disc={'playlist': 801})
        self.assertEqual(normal['_rule_id'], '.mkv')
        self.assertEqual(settings['_rule_id'], '.iso')
        self.assertIsNone(policy.input_exclusion(staged, settings, info))
        self.engine.configure_rules({'rules': rules[:1], 'fallback': 'skip'})
        self.assertFalse(self.engine.files()[0]['iso_convert'])

    def test_episode_index_requires_a_unique_structural_match(self):
        index = self.engine.data / 'disc-index'
        index.mkdir()
        record = {'season': 1, 'episode': 4, 'playlist': 801, 'size': 123456, 'duration': 3899}
        path = index / '87108.json'
        path.write_text(json.dumps({'tmdb_id': 87108, 'titles': [record]}))
        disc = {'playlist': 801, 'size': 123456}
        self.assertEqual(disc_catalog.indexed_episode(index, 87108, [1, 2], disc, 3899.03), (1, 4))
        self.assertIsNone(disc_catalog.indexed_episode(index, 87108, [2], disc, 3899))
        self.assertIsNone(disc_catalog.indexed_episode(index, 87108, [1], {**disc, 'size': 999}, 3899))
        self.assertIsNone(disc_catalog.indexed_episode(index, 87108, [1], disc, 3901))
        path.write_text(json.dumps({'tmdb_id': 87108, 'titles': [record, {**record, 'season': 2}]}))
        self.assertIsNone(disc_catalog.indexed_episode(index, 87108, [1, 2], disc, 3899))
        self.assertEqual(disc_catalog.indexed_episode(index, 87108, [1], disc, 3899), (1, 4))
        path.write_text(json.dumps({'tmdb_id': 87108, 'titles': [record, {**record, 'episode': 5}]}))
        self.assertIsNone(disc_catalog.indexed_episode(index, 87108, [1], disc, 3899))

    def test_ai_cannot_replace_the_release_year_of_a_disc(self):
        source = Path('National Geographic - Los Misterios de Egipto (2008) - Disco 1.iso')
        disc = {'multiple': True, 'playlist': 1}
        with patch.object(catalog, 'configured', return_value=True), \
                patch.object(disc_catalog, 'read_cards', return_value=[]), \
                patch.object(disc_catalog, 'lookup', return_value=None) as lookup, \
                patch.object(disc_catalog.metadata, 'suggest') as suggest:
            suggest.return_value = {'title': 'Mysteries of Egypt', 'year': 1998}
            result = disc_catalog.identify(source, disc, self.image, 3000, {}, assistant={'ai': True})
            self.assertEqual(result['year'], 2008)
            self.assertEqual(lookup.call_count, 1)
            suggest.return_value = {'title': 'Los Misterios de Egipto', 'year': None}
            disc_catalog.identify(source, disc, self.image, 3000, {}, assistant={'ai': True})
            lookup.assert_called_with({'title': 'Los Misterios de Egipto', 'year': 2008}, ('tv',))

    def test_title_card_resolves_episodes_without_using_playlist_order(self):
        source = Path('Chernobyl Disco 1 [FullUHD 2160p].iso')
        disc = {'multiple': True, 'playlist': 801}
        show = {'title': 'Chernobyl', 'year': 2019, 'media_type': 'tv', 'category': 'tv'}
        episodes = [{'name': 'Tierra, ábrete', 'episode_number': 3, 'runtime': 65},
                    {'name': 'Por favor, mantengan la calma', 'episode_number': 2, 'runtime': 65}]
        def details(ident, kind, season=None, number=None):
            return {**show, 'season': season, 'episode': number, 'episode_title': 'Tierra, ábrete'}
        with patch.object(catalog, 'configured', return_value=True), \
                patch.object(catalog, 'search', return_value=[{**show, 'id': 87108}]), \
                patch.object(catalog, 'details', side_effect=details), \
                patch.object(catalog, 'get', return_value={'seasons': [{'season_number': 1}], 'episodes': episodes}), \
                patch.object(disc_catalog, 'read_cards', side_effect=[['TIERRA ABRETE'], []]):
            cache = {}
            disc['metadata'] = disc_catalog.identify(source, disc, self.image, 3900, cache)
            self.assertEqual(str(disc_catalog.destination(source, disc)),
                             'Series/Chernobyl (2019)/Temporada 01/Chernobyl (2019) S01E03 - Tierra, ábrete.mkv')
            disc['playlist'] = 802
            disc['metadata'] = disc_catalog.identify(source, disc, self.image, 3900, cache)
            self.assertIsNone(disc['metadata']['episode'])
            self.assertTrue(disc_catalog.destination(source, disc).name.endswith('Título 00802.mkv'))

    def test_title_cards_resolve_multiple_seasons_without_assuming_disc_order(self):
        source = Path('Misterios (2008) [DISCO 1].iso')
        disc = {'multiple': True, 'playlist': 801}
        show = {'title': 'Misterios', 'year': 2008, 'media_type': 'tv', 'original_language': 'en'}
        def get(path, language='es-ES'):
            if path == 'tv/123':
                return {'seasons': [{'season_number': 1}, {'season_number': 2}]}
            season = int(path.rsplit('/', 1)[-1])
            titles = {1: ['La primera', 'Capítulo común'], 2: ['Episodio 1', 'Capítulo común']}
            if language == 'en-US':
                titles = {1: ['The first', 'Shared'], 2: ['The second', 'Shared']}
            return {'episodes': [{'name': title, 'episode_number': n}
                                 for n, title in enumerate(titles[season], 1)]}

        def details(ident, kind, season=None, number=None):
            return {**show, 'season': season, 'episode': number}

        with patch.object(catalog, 'configured', return_value=True), \
                patch.object(catalog, 'search', return_value=[{**show, 'id': 123}]), \
                patch.object(catalog, 'details', side_effect=details), \
                patch.object(catalog, 'get', side_effect=get) as fetch, \
                patch.object(disc_catalog, 'read_cards', side_effect=[
                    ['THE SECOND'], ['LA PRIMERA'], ['CAPÍTULO COMÚN'], ['EPISODIO 1'], []]):
            cache = {}
            for playlist, expected in enumerate([(2, 1), (1, 1), (None, None), (None, None), (None, None)], 801):
                result = disc_catalog.identify(source, {**disc, 'playlist': playlist}, self.image, 3600, cache)
                self.assertEqual((result['season'], result['episode']), expected)
            self.assertEqual(fetch.call_count, 5)

    def test_movie_and_documentary_destinations(self):
        source = Path('Película (2024).iso')
        disc = {'metadata': {'media_type': 'movie', 'category': 'movie'}}
        self.assertEqual(disc_catalog.destination(source, disc), source)
        disc['metadata']['category'] = 'documentary'
        self.assertEqual(disc_catalog.destination(source, disc).parent, Path('Documentales/Películas'))
