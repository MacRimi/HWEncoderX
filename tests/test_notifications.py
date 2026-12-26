import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from hwencoderx import app, catalog, iso, library, metadata, telegram
from hwencoderx.engine import Engine


class NotificationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.open_engine()
        self.engine.source.mkdir()
        self.engine.destination.mkdir()
        self.config = app.TelegramProvider(token='123:' + 'x' * 32, chat_id='-100123', enabled=True)
        app.telegram_provider(self.config, self.request)

    def open_engine(self):
        self.engine = Engine(self.root / 'config', self.root / 'in', self.root / 'out')
        self.addCleanup(self.engine.db.close)
        self.engine.gpu = {'ready': True, 'backends': []}
        self.request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=self.engine)))

    def source(self, name):
        path = self.engine.source / name
        path.write_bytes(b'input')
        os.utime(path, (time.time() - 60,) * 2)
        return path

    def complete(self, ident, size=5):
        path = self.engine.destination / (ident + '.mkv')
        path.write_bytes(b'video')
        info = {'codec': 'h264', 'height': 1080, 'hdr': 'SDR',
                'output': {'codec': 'hevc', 'height': 1080, 'hdr': 'SDR'}}
        self.engine.update(ident, state='completed', output=str(path), input_size=10 * 1024**3,
                           output_size=size * 1024**3, info=json.dumps(info), started=100, finished=160)
        return path

    def test_batch_waits_for_every_title_and_survives_restart(self):
        self.engine.configure({'input_extensions': ['.iso']})
        source = self.source('Show.iso')
        titles = [{'playlist': index, 'size': 1, 'duration': 3600, 'width': 1920, 'height': 1080,
                   'codec': 'h264', 'suggested': True} for index in (801, 802, 803)]
        with patch.object(iso, 'inspect', return_value=titles):
            disc = self.engine.inspect_iso(source.name)
            ids = self.engine.enqueue_iso(source.name, disc['fingerprint'], None, 'convert')
        self.complete(ids[0])
        self.complete(ids[1], 7)
        with patch.object(telegram, 'send') as send, patch.object(catalog, 'configured', return_value=False):
            telegram.process(self.engine)
            send.assert_not_called()
            self.engine.db.close()
            self.open_engine()
            self.engine.update(ids[2], state='failed')
            self.engine.enriching.add(ids[1])
            telegram.process(self.engine)
            send.assert_not_called()
            self.engine.enriching.clear()
            telegram.process(self.engine)
            telegram.process(self.engine)
            send.assert_called_once()
            message = send.call_args.args[1]
            self.assertIn('2 de 3 títulos completados', message)
            self.assertIn('Errores · 1', message)
            self.assertIn('20,00 GB → 12,00 GB', message)
            self.assertIn('Ahorro · 8,00 GB (40,0 %)', message)

    def test_photo_and_savings_without_samples_or_duplicate_delivery(self):
        source = self.source('Film (2020).mkv')
        ident = self.engine.enqueue(source.name)
        self.complete(ident)
        self.complete(self.engine.enqueue(source.name, sample=True))
        cover = b'\xff\xd8mock-cover'
        (self.engine.data / 'artwork' / (ident + '.jpg')).write_bytes(cover)
        with patch.object(catalog, 'configured', return_value=False), patch('urllib.request.urlopen') as http:
            http.return_value.__enter__.return_value.read.return_value = b'{"ok":true}'
            telegram.process(self.engine)
            telegram.process(self.engine)
            http.assert_called_once()
            req = http.call_args.args[0]
            self.assertTrue(req.full_url.endswith('/sendPhoto'))
            self.assertIn(cover, req.data)
            self.assertIn(b'5,00 GB (50,0 %)', req.data)
            self.assertIn(b'HEVC', req.data)
        self.assertNotIn(self.config.token, json.dumps(telegram.status(self.engine)))

    def test_settings_are_private_and_shared_with_existing_catalog(self):
        with patch.dict(os.environ, {}, clear=True):
            app.catalog_key(app.CatalogKey(key='a'*32), self.request)
            config = app.AIProvider(base='https://example.com/v1', model='name', key='fake-credential')
            app.ai_provider(config, self.request)
            self.assertTrue(metadata.configured(self.engine.providers))
            self.assertEqual(self.engine.providers['tmdb_key'], 'a'*32)
            self.assertEqual(self.engine.providers['telegram']['token'], self.config.token)
            with self.assertRaises(ValueError):
                app.ai_provider(app.AIProvider(base='https://other.example', model='name'), self.request)
            self.assertEqual((self.engine.data / 'providers.json').stat().st_mode & 0o777, 0o600)

    def test_legacy_export_and_organize_both_organize_and_export_on_confirmation(self):
        for mode, name in [('export', 'Film'), ('organize', 'Other')]:
            self.assertEqual(app.Settings(metadata_output=mode).metadata_output, 'organize')
            self.engine.configure({'metadata_output': mode})
            source = self.source(f'{name} (2020).mkv')
            ident = self.engine.enqueue(source.name)
            path = self.complete(ident)
            self.engine.update(ident, output_size=path.stat().st_size)
            value = {'title': name, 'year': 2020, 'plot': 'Synopsis', 'genres': [],
                     'tmdb_id': 9, 'media_type': 'movie'}
            with patch.object(catalog, 'details', return_value=value), \
                    patch.object(catalog, 'download_poster', return_value=False), \
                    patch.object(library, 'ensure_artwork', return_value=None):
                library.match(self.engine, self.engine.jobs()[0], 9, 'movie')
            output = Path(self.engine.jobs()[0]['output'])
            self.assertEqual(output.parent, self.engine.destination / 'Películas' / f'{name} (2020)')
            self.assertFalse(path.exists())
            self.assertTrue(output.with_suffix('.nfo').is_file())
            self.assertTrue(source.is_file())
