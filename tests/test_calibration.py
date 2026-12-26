import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from hwencoderx import calibration, quality, perceptual, profiles
from hwencoderx.engine import Engine, DEFAULTS

GPU = {'ready':True,'ffmpeg_version':'7','backends':[{
    'id':'nvenc','name':'Quadro P1000','gpu_id':'cuda:0','driver':'nvidia','driver_version':'580',
    'codecs':['hevc'],'pixel_formats':{'hevc':['nv12','p010le']},'hdr_repack_verified':True,
    'hdr_enabled':True}]}
INFO = {'codec':'hevc','width':3840,'height':2160,'fps':24,'duration':120,
        'hdr':'Dolby Vision','dv_profile':8,'dv_compatibility_id':1,'dv_el_present':False,
        'bit_depth':10,'source_video_bitrate':24_000_000,
        'color_primaries':'bt2020','color_space':'bt2020nc','color_transfer':'smpte2084'}
PROFILE = {**DEFAULTS,'operation':'recompress','color':'preserve','perceptual':False}

class CalibrationTests(unittest.TestCase):
    def test_hdr_quality_baseline_uses_density_and_same_nvenc_for_perceptual(self):
        card=GPU['backends'][0]
        low=[quality.resolve({**PROFILE,'quality_mode':mode},INFO,card)['value'] for mode in calibration.MODES]
        big={**INFO,'source_video_bitrate':90_000_000}
        high=[quality.resolve({**PROFILE,'quality_mode':mode},big,card)['value'] for mode in calibration.MODES]
        self.assertEqual(low,[24,26,28])
        self.assertEqual(high,[18,19,20])
        for media_info in (INFO,big):
            for mode in calibration.MODES:
                fixed=quality.resolve({**PROFILE,'quality_mode':mode},media_info,card)
                adaptive=quality.resolve({**PROFILE,'quality_mode':mode,'perceptual':True,'perceptual_trial':True},media_info,card)
                self.assertEqual(fixed['value'],adaptive['value'])
                self.assertEqual(fixed['cq_maxrate'],adaptive['cq_maxrate'])
                manual=quality.resolve({**PROFILE,'quality_mode':'manual','quality':24},media_info,card)
                self.assertEqual(fixed['cq_maxrate'],manual['cq_maxrate'])

    def test_calibration_only_applies_matching_device_and_signal(self):
        card=GPU['backends'][0]
        keys=quality.quality_class(PROFILE,INFO)
        anchor={**keys, 'values':{'quality':24,'balanced':25,'compression':28},
                'trials':[{'value':24,'bytes':100,'saving':16.7,'loss':3,'p95':5},
                          {'value':25,'bytes':80,'saving':33.3,'loss':5,'p95':8},
                          {'value':28,'bytes':60,'saving':50,'loss':7,'p95':10}]}
        records={calibration.identity(card,GPU):{'at':1,'anchors':[anchor]}}
        calibrated=calibration.attach(GPU,records)['backends'][0]
        result=quality.resolve(PROFILE,INFO,calibrated)
        self.assertEqual(result['value'],25)
        self.assertIn('calibration_densities',result)
        self.assertNotIn('calibration_densities',quality.resolve(PROFILE,{**INFO,'source_video_bitrate':90_000_000},calibrated))
        changed={**GPU,'ffmpeg_version':'8'}
        self.assertNotIn('quality_calibration',calibration.attach(changed,records)['backends'][0])
        manual=quality.resolve({**PROFILE,'quality_mode':'manual','quality':19},INFO,calibrated)
        self.assertEqual(manual['value'],19)

    def test_calibrated_interpolation_preserves_quality_order(self):
        card = {'id':'vaapi','name':'Alder Lake-P'}
        low = {**INFO, 'source_video_bitrate':26_000_000}
        high = {**INFO, 'source_video_bitrate':90_000_000}
        anchors = [
            {**quality.quality_class(PROFILE,low),'baseline':{'quality':19,'balanced':22,'compression':25},
             'recompression_values':{'quality':18,'balanced':20,'compression':22}},
            {**quality.quality_class(PROFILE,high),'baseline':{'quality':14,'balanced':16,'compression':18},
             'recompression_values':{'quality':14,'balanced':18,'compression':20}},
        ]
        for bitrate in range(13_000_000,120_000_000,1_000_000):
            info = {**INFO,'source_video_bitrate':bitrate}
            values = [quality.automatic_value(PROFILE,info,{**card,'quality_calibration':anchors},m)[0] for m in calibration.MODES]
            self.assertEqual(values,sorted(values))

    def test_calibration_searches_higher_fidelity_if_all_seeds_fail(self):
        trials = [{'value':8,'loss':9.67,'p95':15.1},
                  {'value':12,'loss':12.44,'p95':19.35},
                  {'value':16,'loss':17.42,'p95':27.27}]
        self.assertEqual(calibration.higher_quality_value(trials,(7.5,11)),4)
        tone = [{'value':14,'loss':10.25,'p95':14.95},
                {'value':18,'loss':13.05,'p95':19.05}]
        self.assertEqual(calibration.higher_quality_value(tone,(6,9)),7)

    def test_automatic_modes_prioritize_fidelity_and_keep_perceptual_goal_independent(self):
        targets = quality.automatic_targets(quality.quality_class(PROFILE, INFO))
        trials=[{'value':18,'bytes':105,'saving':-5,'loss':3.0,'p95':4},
                {'value':20,'bytes':89,'saving':11,'loss':5.3,'p95':7},
                {'value':23,'bytes':80,'saving':20,'loss':7.3,'p95':10},
                {'value':28,'bytes':60,'saving':40,'loss':8.9,'p95':12}]
        self.assertEqual(calibration.mode_values(trials,targets),{'quality':18,'balanced':20,'compression':23})
        self.assertEqual(perceptual.QUALITY_TARGETS['uhd_living'][True],(7.5,11))
        # A small mean loss cannot compensate for damage in the worst frames.
        self.assertEqual(calibration.mode_values([{'value':20,'bytes':50,'loss':1,'p95':12}],targets),{})

    def test_saved_trials_are_reclassified_and_missing_targets_only_lower_the_seed(self):
        keys = quality.quality_class(PROFILE, INFO)
        card = GPU['backends'][0]
        anchor = {**keys,'values':{'quality':28,'balanced':28,'compression':28},
                  'trials':[{'value':24,'bytes':100,'loss':4.5,'p95':7},
                            {'value':26,'bytes':80,'loss':6.5,'p95':9},
                            {'value':28,'bytes':60,'loss':9,'p95':12}]}
        reviewed = calibration.review_anchor(anchor,card)
        self.assertEqual(reviewed['values'],{'balanced':24,'compression':26})
        self.assertLess(reviewed['estimated_values']['quality'],24)
        self.assertEqual(anchor['values']['quality'],28)
        calibrated = {**card,'quality_calibration':[reviewed]}
        result = quality.resolve({**PROFILE,'operation':'convert','quality_mode':'quality'},INFO,calibrated)
        self.assertLess(result['value'],24)
        self.assertNotIn('calibration_densities',result)
        # Legacy values alone cannot be presented as evidence of the new goal.
        legacy = calibration.review_anchor({**keys,'values':{'balanced':28}},card)
        self.assertEqual(legacy['values'],{})
        self.assertEqual(legacy['estimated_values'],{'balanced':28})

    def test_revised_sdr_mode_values_match_original_measurements(self):
        targets = quality.automatic_targets({'resolution':'hd','signal':'sdr'})
        trials=[{'value':23,'bytes':1164817,'saving':-12.68,'loss':2.18,'p95':3.49},
                {'value':20,'bytes':1613422,'saving':-56.08,'loss':.84,'p95':1.93},
                {'value':26,'bytes':812013,'saving':21.45,'loss':3.86,'p95':5.73},
                {'value':28,'bytes':639034,'saving':38.18,'loss':5.57,'p95':7.19}]
        self.assertEqual(calibration.mode_values(trials,targets),{'quality':20,'balanced':23,'compression':26})

    def test_h264_to_hevc_standard_uses_saving_aware_calibration(self):
        profile = {**DEFAULTS, 'operation': 'convert', 'codec': 'hevc', 'color': 'sdr'}
        info = {'codec': 'h264', 'hdr': 'SDR', 'width': 1920, 'height': 1080,
                'fps': 24, 'bit_depth': 8, 'source_video_bitrate': 7_820_000}
        trials = [{'value': 23, 'bytes': 113, 'saving': -13, 'loss': 2.18, 'p95': 3.49},
                  {'value': 26, 'bytes': 79, 'saving': 21, 'loss': 3.86, 'p95': 5.73},
                  {'value': 28, 'bytes': 62, 'saving': 38, 'loss': 5.57, 'p95': 7.19}]
        anchor = {**quality.quality_class(profile, info), 'trials': trials}
        for backend, name, expected in (('nvenc', 'Quadro P1000', 26),
                                        ('qsv', 'Alder Lake-P', 14),
                                        ('vaapi', 'Alder Lake-P', 16)):
            card = {'id': backend, 'name': name}
            reviewed = calibration.review_anchor(anchor, card)
            self.assertNotIn('balanced', reviewed['values'])
            self.assertNotIn('balanced', reviewed['estimated_values'])
            resolved = quality.resolve(profile, info, {**card, 'quality_calibration': [reviewed]})
            self.assertEqual(resolved['value'], expected)
            self.assertNotIn('calibration_densities', resolved)
        card = {'id': 'nvenc', 'name': 'Quadro P1000'}
        passing = {**anchor, 'trials': [*trials, {'value': 28, 'bytes': 59, 'saving': 41, 'loss': 4.1, 'p95': 6.5}]}
        reviewed = calibration.review_anchor(passing, card)
        self.assertEqual(reviewed['values']['balanced'], 28)
        self.assertEqual(quality.resolve(profile, info, {**card, 'quality_calibration': [reviewed]})['value'], 27)

    def test_avc_quality_margin_is_applied_to_the_three_automatic_modes_only(self):
        info = {'codec': 'h264', 'hdr': 'SDR', 'width': 1920, 'height': 1080,
                'fps': 24, 'bit_depth': 8, 'source_video_bitrate': 7_820_000}
        profile = {**DEFAULTS, 'operation': 'convert', 'codec': 'hevc', 'color': 'sdr'}
        for backend, name, values in (('nvenc', 'Quadro P1000', [25,26,29]),
                                      ('qsv', 'Alder Lake-P', [13,14,16]),
                                      ('vaapi', 'Alder Lake-P', [15,16,20])):
            card = {'id': backend, 'name': name}
            resolved = [quality.resolve({**profile, 'quality_mode': mode}, info, card)['value']
                        for mode in calibration.MODES]
            self.assertEqual(resolved, values)
            self.assertEqual(quality.resolve({**profile, 'quality_mode': 'manual', 'quality': 24}, info, card)['value'], 24)
        card = {'id':'nvenc','name':'Quadro P1000'}
        self.assertEqual(quality.resolve({**profile, 'operation':'recompress'}, {**info, 'codec':'hevc'}, card)['value'], 23)
        self.assertEqual(quality.resolve({**profile, 'quality_mode':'disabled','perceptual':True,'perceptual_trial':True}, info, card)['value'], 27)

    def test_avc_quality_prefers_fidelity_among_measured_smaller_files(self):
        profile = {**DEFAULTS, 'operation': 'convert', 'codec': 'hevc', 'color': 'sdr', 'quality_mode': 'quality'}
        info = {'codec': 'h264', 'hdr': 'SDR', 'width': 1920, 'height': 1080,
                'fps': 24, 'bit_depth': 8, 'source_video_bitrate': 7_820_000}
        card = {'id': 'nvenc', 'name': 'Quadro P1000'}
        anchor = {**quality.quality_class(profile, info), 'trials': [
            {'value': 19, 'bytes': 170, 'saving': -70, 'loss': .5, 'p95': 1},
            {'value': 24, 'bytes': 94, 'saving': 6, 'loss': 1.1, 'p95': 2.5},
            {'value': 26, 'bytes': 75, 'saving': 25, 'loss': 1.9, 'p95': 3.8}]}
        reviewed = calibration.review_anchor(anchor, card)
        self.assertEqual(reviewed['values']['quality'], 24)
        self.assertEqual(quality.resolve(profile, info, {**card, 'quality_calibration': [reviewed]})['value'], 24)
        growing = calibration.review_anchor({**anchor, 'trials': anchor['trials'][:1]}, card)
        self.assertNotIn('quality', growing['values'])
        self.assertNotIn('quality', growing['estimated_values'])
        self.assertEqual(quality.resolve(profile, info, {**card, 'quality_calibration': [growing]})['value'], 25)

    def test_native_uhd_recompression_rejects_calibration_that_grows_or_merges_modes(self):
        info = {**INFO, 'source_video_bitrate': 90_000_000}
        profile = {**PROFILE, 'quality_mode': 'quality'}
        card = {'id': 'qsv', 'name': 'Alder Lake-P GT1'}
        anchor = {**quality.quality_class(profile, info), 'trials': [
            {'value': 3, 'bytes': 190, 'saving': -90, 'loss': 2.5, 'p95': 4.5},
            {'value': 6, 'bytes': 125, 'saving': -25, 'loss': 5, 'p95': 7},
            {'value': 10, 'bytes': 76, 'saving': 24, 'loss': 7, 'p95': 10}]}
        reviewed = calibration.review_anchor(anchor, card)
        self.assertEqual(reviewed['recompression_values'], {})
        results = [quality.resolve({**profile, 'quality_mode': mode}, info,
                                   {**card, 'quality_calibration': [reviewed]})['value'] for mode in calibration.MODES]
        self.assertEqual(results, [8, 9, 10])
        self.assertTrue(profiles.automatic_hevc_recompression(profile, info))
        self.assertFalse(profiles.automatic_hevc_recompression({**profile,'quality_mode':'manual'}, info))
        self.assertFalse(profiles.automatic_hevc_recompression({**profile,'limit_mode':'bitrate_target'}, info))

    def test_calibration_persists_and_excludes_dispatch_while_running(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name);source=path/'input';source.mkdir()
            media_path=(source/'dv.mkv').resolve();media_path.write_bytes(b'video')
            os.utime(media_path,(time.time()-60,time.time()-60))
            app=Engine(path/'config',source,path/'output');app.gpu=GPU
            anchor={**quality.quality_class(PROFILE,INFO), 'values':{'quality':24,'balanced':25,'compression':28},
                    'trials':[{'value':24,'bytes':100,'loss':3,'p95':5},
                              {'value':25,'bytes':80,'loss':5,'p95':8},
                              {'value':28,'bytes':60,'loss':7,'p95':10}]}
            try:
                with patch.object(app,'calibration_sources',return_value=[(media_path,INFO)]), \
                     patch.object(calibration,'choose_cases',return_value=[('DV',media_path,INFO,PROFILE)]), \
                     patch.object(calibration,'calibrate_case',return_value=anchor), \
                     patch.object(perceptual,'available',return_value=True):
                    app.start_calibration('cuda:0')
                    for worker in list(app.worker_threads):worker.join(2)
                snap=app.calibration_snapshot()
                self.assertEqual(snap['state'],'completed',snap)
                self.assertEqual(snap['completed'],1)
                self.assertEqual(snap['devices'][0]['anchors'][0]['values']['balanced'],25)
                app.calibrating=True
                app.dispatch_once()
                app.calibrating=False
                with patch('hwencoderx.media.detect_gpu',return_value=GPU):
                    app.recheck_gpu()
                self.assertEqual(app.gpu['backends'][0]['quality_calibration'][0]['values']['balanced'],25)
            finally:app.db.close()
            reopened=Engine(path/'config',source,path/'output')
            try:
                with patch('hwencoderx.media.detect_gpu',return_value=GPU):
                    reopened.recheck_gpu()
                self.assertEqual(reopened.gpu['backends'][0]['quality_calibration'][0]['values']['balanced'],25)
            finally:reopened.db.close()
