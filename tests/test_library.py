import json
import os
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from pydantic import ValidationError
from hwencoderx import catalog, library, media, metadata, policy, quality, local_metadata
from hwencoderx.app import Settings
from hwencoderx.engine import DEFAULTS, Engine


class InputRulesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.e=Engine(self.root/'data',self.root/'in',self.root/'out');self.e.source.mkdir()
        self.f=self.e.source/'film.mkv';self.f.write_bytes(b'original');os.utime(self.f,(time.time()-60,)*2)
        self.e.gpu={'ready':True,'backends':[]}
    def tearDown(self):
        self.e.db.close();self.tmp.cleanup()
    def test_excluded_extension_never_queued_and_can_be_enabled_later(self):
        self.e.configure({'input_extensions':['.mp4']})
        self.assertTrue(self.e.files()[0]['excluded'])
        self.assertEqual(self.e.scan(),{'added':0,'errors':[],'skipped':1})
        with self.assertRaisesRegex(ValueError,'contenedor'):self.e.enqueue('film.mkv')
        self.e.configure({'input_extensions':['.mkv']});self.assertIsNotNone(self.e.enqueue('film.mkv'))
    def test_container_and_video_codec_are_independent(self):
        self.e.configure({'input_codecs':['h264']})
        with patch.object(media,'probe',return_value={'codec':'hevc','hdr':'SDR'}):
            with self.assertRaisesRegex(ValueError,'códec'):self.e.enqueue('film.mkv')
        self.assertEqual(len(self.e.jobs()),0)
    def test_hdr_hevc_is_not_already_compliant_with_sdr(self):
        self.assertIsNone(policy.exclusion('a.mkv',{**DEFAULTS,'skip_compliant':True},{'codec':'hevc','hdr':'HDR10'}))
        self.assertIn('ya cumple',policy.exclusion('a.mkv',{**DEFAULTS,'skip_compliant':True},{'codec':'hevc','hdr':'SDR','width':1920,'height':1080}))
    def test_execution_rechecks_changed_rules_before_gpu_encoding(self):
        ident=self.e.enqueue('film.mkv');job=dict(self.e.db.execute('SELECT * FROM jobs').fetchone())
        self.e.configure({'input_extensions':[]})
        info={'codec':'h264','hdr':'SDR'}
        with patch.object(media,'probe_engine'),patch.object(media,'probe',return_value=info),patch.object(media,'plan') as plan:
            self.e.execute(job,{'id':'qsv','codecs':['hevc']})
        self.assertEqual(self.e.jobs()[0]['state'],'skipped');plan.assert_not_called()
        self.e.configure({'input_extensions':['.mkv']})
        self.assertEqual(self.e.enqueue('film.mkv'),ident)
    def test_sample_does_not_block_full_job(self):
        sample=self.e.enqueue('film.mkv',sample=True);full=self.e.enqueue('film.mkv')
        self.assertNotEqual(sample,full)
        jobs=self.e.jobs();self.assertEqual({j['kind'] for j in jobs},{'sample','full'})
        self.assertEqual(next(j for j in jobs if j['kind']=='sample')['settings']['sample_seconds'],45)
    def test_reconvert_creates_a_version_without_losing_source_fingerprint(self):
        first=self.e.enqueue('film.mkv');self.e.update(first,state='completed')
        second=self.e.reconvert(first)
        self.assertNotEqual(first,second)
        a,b=self.e.jobs()
        self.assertEqual(a['source_fingerprint'],b['source_fingerprint'])
        self.assertTrue(a['settings']['_version'])

    def test_retry_keeps_sample_duration_and_version_identity(self):
        ident=self.e.enqueue('film.mkv',sample=True)
        self.e.cancel(ident);self.e.retry(ident)
        self.assertEqual(self.e.jobs()[0]['settings']['sample_seconds'],45)
        self.assertEqual(self.e.jobs()[0]['kind'],'sample')

    def test_library_result_lookup_is_independent_of_recent_job_window(self):
        from types import SimpleNamespace
        from hwencoderx.app import completed_job
        ident=self.e.enqueue('film.mkv');self.e.update(ident,state='completed',output='/output/film.mkv')
        request=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=self.e)))
        with patch.object(self.e,'jobs',return_value=[]):
            engine,job=completed_job(request,ident)
        self.assertEqual(job['id'],ident)
        self.assertEqual(job['output'],'/output/film.mkv')

    def test_history_artwork_is_cached_and_detail_selects_correct_source(self):
        from types import SimpleNamespace
        from hwencoderx.app import completed_jobs, processed_detail
        ident = self.e.enqueue('film.mkv')
        self.e.update(ident, state='completed')
        other = self.e.source/'other.mkv'
        other.write_bytes(b'other')
        os.utime(other, (time.time()-60,)*2)
        other_id = self.e.enqueue('other.mkv')
        self.e.update(other_id, state='completed')
        poster = self.e.data/'artwork'/(ident+'.jpg')
        poster.write_bytes(b'poster')
        still = self.e.data/'artwork'/(ident+'-still.jpg')
        still.write_bytes(b'still')
        request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=self.e)))
        with patch.object(catalog, 'download_image') as download, patch.object(library, 'ensure_artwork') as generate:
            page = completed_jobs(request, 1)
            item = next(j for j in page['items'] if j['id'] == ident)
            self.assertEqual(library.cached_artwork(self.e, item), still)
            self.assertIn(f'/api/library/{ident}/cached-artwork?v=', item['artwork'])
            self.assertIsNone(next(j for j in page['items'] if j['id'] == other_id)['artwork'])
            self.assertEqual(processed_detail(ident, request)['id'], ident)
            download.assert_not_called()
            generate.assert_not_called()

    def test_samples_never_appear_in_processed_library(self):
        for mode in ['balanced','quality','compression']:
            self.e.configure({'quality_mode':mode})
            ident=self.e.enqueue('film.mkv',sample=True)
            self.e.update(ident,state='completed',output='/missing/output.mkv')
        self.assertEqual(len(library.entries(self.e)),0)

    def test_probe_cache_invalidates_on_changed_original(self):
        with patch.object(media,'probe',return_value={'codec':'h264'}) as p:
            self.e.inspect(self.f);self.e.inspect(self.f);self.assertEqual(p.call_count,1)
            self.f.write_bytes(b'changed file');self.e.inspect(self.f);self.assertEqual(p.call_count,2)


class QualityTests(unittest.TestCase):
    def test_modes_have_backend_specific_values_and_manual_is_preserved(self):
        for backend in ['qsv','nvenc','vaapi']:
            values=[quality.resolve({**DEFAULTS,'quality_mode':m},{'height':1080},{'id':backend})['value'] for m in ['quality','balanced','compression']]
            self.assertEqual(values,sorted(set(values)))
            self.assertEqual(quality.resolve({**DEFAULTS,'quality_mode':'manual','quality':31},{},{'id':backend})['value'],31)
        self.assertNotEqual(quality.resolve(DEFAULTS,{}, {'id':'qsv'})['value'],quality.resolve(DEFAULTS,{}, {'id':'nvenc'})['value'])
    def test_nvenc_automatic_profile_uses_shared_defaults(self):
        engine={'id':'nvenc','name':'Quadro P1000'}
        self.assertEqual(quality.resolve(DEFAULTS,{},engine)['value'],23)
        self.assertEqual(quality.resolve(DEFAULTS,{},engine)['value'],quality.resolve(DEFAULTS,{}, {'id':'nvenc','name':'RTX 4060'})['value'])
        self.assertEqual(quality.resolve({**DEFAULTS,'quality_mode':'manual','quality':23},{},engine)['value'],23)

    def test_auto_ten_bit_requires_probed_support_never_silent_downgrade(self):
        gpu={'backends':[{'id':'nvenc','codecs':['hevc'],'pixel_formats':{'hevc':['nv12']}}, {'id':'qsv','codecs':['hevc'],'pixel_formats':{'hevc':['nv12','p010le']}}]}
        choices=media.compatible_engines(DEFAULTS,gpu,{'hdr':'SDR','bit_depth':10})
        self.assertEqual([c['id'] for c in choices],['qsv'])
        self.assertEqual(quality.resolve(DEFAULTS,{'bit_depth':10},choices[0])['pixel_format'],'p010le')
    def test_ten_bit_hdr_plan_does_not_intermediately_truncate_to_eight(self):
        gpu={'backends':[{'id':'qsv','codecs':['hevc'],'pixel_formats':{'hevc':['nv12','p010le']}}],'libplacebo':True}
        args,_=media.plan('a','b',{'hdr':'HDR10','bit_depth':10,'dv_profile':None,'video_index':0},DEFAULTS,gpu)
        vf=args[args.index('-vf')+1]
        self.assertIn('format=p010le', vf);self.assertIn('apply_dolbyvision=true', vf);self.assertTrue(vf.endswith('format=p010le'));self.assertIn('-noauto_conversion_filters', args)
    def test_settings_reject_unsupported_depth_and_input_values(self):
        for values in [{'codec':'h264','bit_depth':'10'},{'input_extensions':['.exe']},{'quality_mode':'magic'},{'input_ranges':['DV7']}]:
            with self.assertRaises(ValidationError):Settings(**values)


class LibraryTests(unittest.TestCase):
    def test_savings_exclude_samples_missing_outputs_and_do_not_claim_freed_bytes(self):
        items=[{'kind':'full','available':True,'input_size':100,'output_size':40,'reduction':60},
               {'kind':'sample','available':True,'input_size':5000,'output_size':5,'reduction':None},
               {'kind':'full','available':False,'input_size':1000,'output_size':100,'reduction':900}]
        result=library.summary(items);self.assertEqual(result['count'],1);self.assertEqual(result['reduction_bytes'],60);self.assertEqual(result['freed_bytes'],0)
    def test_negative_saving_is_subtracted_in_net_reduction(self):
        result=library.summary([{'kind':'full','available':True,'input_size':100,'output_size':120,'reduction':-20}])
        self.assertEqual(result['reduction_bytes'],-20)
    def test_filename_parser_extracts_episode_without_ai(self):
        value=catalog.identify('El.hombre.y.la.tierra.(1974).S02E44.1080p.mkv')
        self.assertEqual((value['title'],value['year'],value['season'],value['episode']),('El hombre y la tierra',1974,2,44))
    def test_filename_categories_and_nested_seasons_without_ai(self):
        episode=catalog.identify('Series/Serie (2020)/Season 02/Episode 03.mkv')
        self.assertEqual((episode['title'],episode['year'],episode['category'],episode['season'],episode['episode']),
                         ('Serie',2020,'tv',2,3))
        self.assertEqual(catalog.identify('Documentales/Naturaleza (2022).mkv')['category'],'documentary')
        self.assertEqual(catalog.identify('Film (2020) [1080p].mkv')['category'],'movie')
        personal=catalog.identify('VID_20231225_123000.mp4')
        self.assertEqual((personal['category'],personal['year']),('personal',2023))

    def test_episode_nfo_uses_episode_id_not_series_id_and_is_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'episode.mkv'
            metadata.write_nfo(p,{'title':'Serie','episode_title':'Capítulo & uno','year':2020,'plot':'Historia','genres':['Drama'],'media_type':'tv','season':2,'episode':3,'tmdb_id':10,'episode_tmdb_id':99})
            root=ET.parse(p.with_suffix('.nfo')).getroot();self.assertEqual(root.tag,'episodedetails');self.assertEqual(root.find('title').text,'Capítulo & uno');self.assertEqual(root.find('uniqueid').text,'99');self.assertEqual(root.find('showtitle').text,'Serie')
    def test_poster_download_cannot_choose_arbitrary_host_or_path(self):
        with patch.object(catalog.urllib.request,'urlopen') as request:
            self.assertFalse(catalog.download_poster({'poster_path':'https://example.com/secret'},Path('/tmp/not-created')))
            request.assert_not_called()
    def test_unavailable_catalog_is_clear_and_not_ai_fallback(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaisesRegex(ValueError,'TMDB'):catalog.search('Film')

class CatalogFlowTests(unittest.TestCase):
    def test_catalogue_language_and_independent_localized_views(self):
        self.assertEqual(catalog.locale('fr-CA'), 'fr-FR')
        self.assertEqual(catalog.locale('sk'), 'sk-SK')
        self.assertEqual(catalog.locale('invalid'), 'es-ES')
        with patch.object(catalog, 'get', return_value={'results': []}) as get:
            catalog.search('Film', language='de')
            self.assertEqual(get.call_args.kwargs['language'], 'de-DE')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            e = Engine(root/'data', root/'in', root/'out')
            original = {'provider': 'TMDB', 'tmdb_id': 12, 'media_type': 'tv', 'season': 1,
                        'episode': 2, 'title': 'Serie', 'episode_title': 'Capítulo', 'category': 'documentary'}
            with patch.object(catalog, 'configured', return_value=True), \
                    patch.object(catalog, 'get', side_effect=[
                        {'name': 'Série', 'genres': [{'id': 99, 'name': 'Documentaire'}]},
                        {'name': 'Épisode', 'overview': 'Histoire'}]) as get:
                library.localized_details(e, original, 'fr-FR')
                for worker in list(e.worker_threads):
                    worker.join(timeout=3)
                translated = library.localized_details(e, original, 'fr-FR')
                self.assertEqual((translated['title'], translated['episode_title']), ('Série', 'Épisode'))
                self.assertEqual(translated['category'], 'documentary')
                self.assertEqual(library.localized_details(e, original, 'es-ES'), original)
                self.assertEqual(library.localized_details(e, {**original, 'provider': 'NFO'}, 'fr-FR')['title'], 'Serie')
                self.assertEqual([x.kwargs['language'] for x in get.call_args_list], ['fr-FR', 'fr-FR'])
            e.db.close()

    def test_verified_series_details_use_separate_episode_metadata(self):
        responses=[{'name':'Serie','first_air_date':'2020-01-01','overview':'Serie plot','genres':[{'name':'Drama'}],'poster_path':'/poster.jpg'},
                   {'id':99,'name':'Episodio','overview':'Episode plot','air_date':'2021-02-03'}]
        with patch.object(catalog,'get',side_effect=responses) as request:
            value=catalog.details(10,'tv',2,3)
        self.assertEqual(value['episode_tmdb_id'],99)
        self.assertEqual(value['plot'],'Episode plot')
        self.assertEqual(request.call_args_list[-1].args[0],'tv/10/season/2/episode/3')

    def test_existing_nfo_and_season_artwork_are_read_without_catalogue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);e=Engine(root/'data',root/'in',root/'out')
            season=e.source/'Serie (2020)'/'Season 02';season.mkdir(parents=True)
            src=season/'Serie S02E03.mkv';src.write_bytes(b'original');os.utime(src,(time.time()-60,)*2)
            (season.parent/'tvshow.nfo').write_text('<tvshow><title>Serie</title><year>2020</year><genre>Documental</genre><uniqueid type="tvdb">123</uniqueid></tvshow>')
            src.with_suffix('.nfo').write_text('<episodedetails><title>Capítulo real</title><season>2</season><episode>3</episode><plot>Sinopsis</plot></episodedetails>')
            (season/'poster.jpg').write_bytes(b'poster')
            (season.parent/'poster.jpg').write_bytes(b'show')
            e.destination.mkdir();out=e.destination/'encoded.mkv';out.write_bytes(b'encoded')
            e.gpu={'ready':True};ident=e.enqueue(str(src.relative_to(e.source)))
            e.update(ident,state='completed',output=str(out))
            item=library.entries(e)[0]
            self.assertEqual(item['metadata']['provider'],'NFO')
            self.assertEqual(item['metadata']['category'],'documentary')
            self.assertEqual(item['metadata']['episode_title'],'Capítulo real')
            self.assertEqual(item['metadata']['tvdb_id'],123)
            self.assertEqual(item['metadata_status'],'matched')
            self.assertTrue(item['season_artwork'].endswith('/image/season'))
            self.assertEqual(library.image_file(e,item,'season').read_bytes(),b'poster')
            self.assertEqual(library.ensure_artwork(e,item).read_bytes(),b'show')
            e.db.close()

    def test_provider_identifiers_and_season_posters(self):
        value=catalog.identify('1917 (2019) [tmdb-530915].mkv')
        self.assertEqual((value['title'],value['year'],value['tmdb_id']),('1917',2019,530915))
        data={'name':'Serie','first_air_date':'2020-01-01','seasons':[{'season_number':2,'poster_path':'/second.jpg','name':'Season 2'}]}
        with patch.object(catalog,'get',side_effect=[data,{'id':99,'name':'Episode'}]):
            self.assertEqual(catalog.details(10,'tv',2,3)['season_poster_path'],'/second.jpg')

    def test_catalogue_provides_verified_rating_cast_and_trailer(self):
        data={'title':'Film','release_date':'2020-06-01','overview':'Plot','genres':[{'name':'Documental'}],
              'vote_average':8.2,'vote_count':150,'runtime':95,'original_language':'es','production_countries':[{'iso_3166_1':'ES'}],'production_companies':[{'name':'Studio'}],'credits':{'cast':[{'name':'Actor','character':'Narrator','profile_path':'/actor.jpg'}]},
              'videos':{'results':[{'site':'YouTube','type':'Trailer','official':True,'key':'abcdefghijk'}]}}
        with patch.object(catalog,'get',return_value=data):
            value=catalog.details(12,'movie')
        self.assertEqual(value['category'],'documentary')
        self.assertEqual(value['rating'],8.2)
        self.assertEqual(value['cast'],[{'name':'Actor','role':'Narrator','profile_path':'/actor.jpg'}])
        self.assertEqual(value['country_codes'],['ES'])
        self.assertEqual(value['studios'],['Studio'])
        self.assertEqual(value['original_language'],'es')
        self.assertEqual(value['trailer_url'],'https://www.youtube.com/watch?v=abcdefghijk')
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)/'Film.mkv';metadata.write_nfo(output,value)
            root=ET.parse(output.with_suffix('.nfo')).getroot()
            self.assertEqual(root.find('ratings/rating/value').text,'8.2')
            self.assertEqual(root.find('actor/name').text,'Actor')
            self.assertIn('abcdefghijk',root.find('trailer').text)

    def test_automatic_identification_refuses_ambiguous_and_yearless_matches(self):
        from types import SimpleNamespace
        e=SimpleNamespace()
        candidates=[{'id':1,'title':'Film','year':'2020'}, {'id':2,'title':'Film','year':'2020'}]
        with patch.object(catalog,'search',return_value=candidates),patch.object(library,'match') as match:
            library.automatic_match(e,{'id':'x'},{'title':'Film','year':2020,'media_type':'movie'})
            match.assert_not_called()
        with patch.object(catalog,'search') as search:
            library.automatic_match(e,{'id':'x'},{'title':'Film','year':None,'media_type':'movie'})
            search.assert_not_called()

    def test_identification_mode_controls_organization_and_export(self):
        for mode, requested, expected in [('review', 'organize', 'manual'), ('automatic', 'manual', 'organize')]:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                e = Engine(root/'data', root/'in', root/'out')
                self.addCleanup(e.db.close)
                e.source.mkdir()
                e.destination.mkdir()
                e.gpu = {'ready': True, 'backends': []}
                settings = Settings(metadata_mode=mode, metadata_output=requested)
                self.assertEqual(settings.metadata_output, expected)
                e.configure({'metadata_mode': mode, 'metadata_output': requested})
                self.assertEqual(e.settings['metadata_output'], expected)
                source = e.source/'Film (2020).mkv'
                source.write_bytes(b'original')
                os.utime(source, (time.time()-60,)*2)
                ident = e.enqueue(source.name)
                output = e.destination/'Film_HEVC_SDR.mkv'
                output.write_bytes(b'encoded')
                e.update(ident, state='completed', output=str(output), output_size=output.stat().st_size)
                value = {'title':'Film', 'year':2020, 'plot':'Verified plot', 'genres':['Drama'],
                         'tmdb_id':12, 'media_type':'movie', 'provider':'TMDB'}
                poster = root/'poster.jpg'
                poster.write_bytes(b'poster')
                with patch.object(catalog, 'configured', return_value=True), \
                        patch.object(catalog, 'search', return_value=[{'id':12, 'title':'Film', 'year':'2020'}]) as search, \
                        patch.object(catalog, 'details', return_value=value), \
                        patch.object(catalog, 'download_poster', return_value=False), \
                        patch.object(library, 'ensure_artwork', return_value=poster):
                    library.record(e, ident)
                    if mode == 'review':
                        search.assert_not_called()
                        library.match(e, e.jobs()[0], 12, 'movie')
                        self.assertTrue(output.is_file())
                        self.assertFalse(output.with_suffix('.nfo').exists())
                    else:
                        search.assert_called_once()
                        organized = Path(e.jobs()[0]['output'])
                        self.assertEqual(organized.parent, e.destination/'Películas'/'Film (2020)')
                        self.assertTrue(organized.with_suffix('.nfo').is_file())
                        self.assertEqual((organized.parent/'poster.jpg').read_bytes(), b'poster')
                    self.assertEqual(source.read_bytes(), b'original')

    def test_confirmed_catalog_metadata_exports_without_overwriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);e=Engine(root/'data',root/'in',root/'out');e.source.mkdir();e.destination.mkdir()
            src=e.source/'Film (2020).mkv';src.write_bytes(b'original');os.utime(src,(time.time()-60,)*2)
            e.configure({'metadata_mode':'review'})
            e.gpu={'ready':True};ident=e.enqueue(src.name)
            out=e.destination/'Film_HEVC_SDR.mkv';out.write_bytes(b'encoded')
            e.update(ident,state='completed',output=str(out));job=e.jobs()[0]
            value={'title':'Film','year':2020,'plot':'Verified plot','genres':['Drama'],'tmdb_id':12,'media_type':'movie'}
            with patch.object(catalog,'details',return_value=value),patch.object(catalog,'download_poster',return_value=False):
                library.match(e,job,12,'movie')
            library.export(e,job)
            xml=ET.parse(out.with_suffix('.nfo')).getroot()
            self.assertEqual(xml.find('uniqueid').text,'12')
            with self.assertRaises(FileExistsError):library.export(e,job)
            self.assertEqual(src.read_bytes(),b'original');self.assertEqual(out.read_bytes(),b'encoded')
            e.db.close()

    def test_organize_episode_writes_series_metadata_and_keeps_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);e=Engine(root/'data',root/'in',root/'out')
            e.source.mkdir();e.destination.mkdir()
            src=e.source/'Serie (2020) S01E02.mkv'
            src.write_bytes(b'original');os.utime(src,(time.time()-60,)*2)
            e.configure({'metadata_mode':'review'})
            e.gpu={'ready':True};ident=e.enqueue(src.name)
            out=e.destination/'processed.mkv';out.write_bytes(b'processed')
            e.update(ident,state='completed',output=str(out),output_size=out.stat().st_size)
            job=e.jobs()[0]
            value={'title':'Serie','year':2020,'plot':'Episode','series_plot':'Series','genres':['Drama'],
                   'tmdb_id':12,'episode_tmdb_id':34,'media_type':'tv','season':1,'episode':2,'episode_title':'Chapter','category':'tv'}
            with patch.object(catalog,'details',return_value=value),patch.object(catalog,'download_poster',return_value=False),patch.object(library,'ensure_artwork',return_value=None):
                library.match(e,job,12,'tv',1,2)
                result=library.organize(e,job)
                target=e.destination/result['path']
                self.assertEqual(target.parent.name,'Season 01')
                self.assertIn('S01E02',target.name)
                self.assertEqual(target.read_bytes(),b'processed')
                self.assertFalse(out.exists())
                self.assertEqual(src.read_bytes(),b'original')
                self.assertEqual(ET.parse(target.with_suffix('.nfo')).getroot().tag,'episodedetails')
                self.assertEqual(ET.parse(target.parent.parent/'tvshow.nfo').getroot().tag,'tvshow')
                self.assertEqual(library.organize(e,e.jobs()[0])['path'],result['path'])
            e.db.close()

    def test_saved_catalog_key_is_private_and_never_in_response(self):
        from types import SimpleNamespace
        from hwencoderx.app import catalog_key, CatalogKey
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{},clear=True):
            root=Path(tmp);e=Engine(root/'data',root/'in',root/'out')
            response=catalog_key(CatalogKey(key='f'*32),SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=e))))
            self.assertEqual(response,{'configured':True})
            self.assertEqual((e.data/'providers.json').stat().st_mode & 0o777,0o600)
            e.db.close()


if __name__=='__main__':unittest.main()
