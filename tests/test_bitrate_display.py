import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from hwencoderx import media, library
from hwencoderx.engine import Engine


class BitrateDisplayTests(unittest.TestCase):
    def test_scene_measures_only_video_packets_inside_requested_interval(self):
        process = MagicMock()
        process.stdout = iter([
            'stream_index=0|pts_time=9.5|duration_time=0.5|size=9000',
            'stream_index=0|pts_time=10.5|duration_time=0.5|size=1500',
            'stream_index=0|pts_time=10.0|duration_time=0.5|size=1000',
            'stream_index=0|pts_time=11.0|duration_time=0.5|size=9000',
        ])
        process.wait.return_value = 0
        process.poll.return_value = 0
        with patch.object(media.subprocess, 'Popen', return_value=process) as start:
            rate = media.measure_video_bitrate('input.mkv', {'video_index': 0, 'duration': 60},
                                               sample_start=10, sample_seconds=1)
        self.assertEqual(rate, 20000)
        args = start.call_args.args[0]
        self.assertEqual(args[args.index('-select_streams')+1], '0')
        self.assertIn('-read_intervals', args)

    def test_packet_analysis_reports_measured_bytes_until_success(self):
        process = MagicMock()
        process.stdout = iter([
            'stream_index=0|pts_time=0.0|duration_time=0.5|size=1000',
            'stream_index=1|pts_time=0.0|duration_time=0.5|size=500',
            'stream_index=0|pts_time=0.5|duration_time=0.5|size=2000',
        ])
        process.wait.return_value = 0
        process.poll.return_value = 0
        reports = []
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'video.mkv'
            path.write_bytes(b'0'*4000)
            with patch.object(media.subprocess, 'Popen', return_value=process), patch.object(media.time, 'monotonic', side_effect=[0, 1, 2, 3]):
                result = media.packet_stats(path, report=lambda read,total: reports.append((read,total)))
        self.assertEqual(reports, [(0,4000),(1000,4000),(1500,4000),(3500,4000),(4000,4000)])
        self.assertEqual(result['sizes'], {'0':3000,'1':500})

    def test_engine_exposes_analysis_separately_from_encoding_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = Engine(root/'data', root/'input', root/'output')
            try:
                engine.db.execute("INSERT INTO jobs(id,fingerprint,source,state,created,settings,kind,progress) VALUES(?,?,?,?,?,?,?,?)",
                                  ('test','test','movie.mkv','running',0,'{}','full',0))
                engine.db.commit(); engine.active['test'] = {}
                def scan(path, report, **kwargs):
                    report(250,1000)
                    job = engine.jobs()[0]
                    self.assertEqual(job['progress'],0)
                    self.assertEqual(job['analysis'], {'phase':'input','percent':25.0,'bytes_read':250,'total_bytes':1000})
                    report(1000,1000)
                    self.assertEqual(engine.jobs()[0]['analysis']['percent'],100)
                    return {'sizes':{'0':1000}}
                with patch.object(media,'packet_stats',side_effect=scan):
                    engine.analyze_packets('test','movie.mkv','input','Analizando tamaño real de vídeo y pistas…')
                self.assertNotIn('analysis',engine.jobs()[0])
            finally:
                engine.db.close()

    def test_historical_result_uses_video_bytes_and_caches_without_file_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = Engine(root/'data', root/'input', root/'output')
            info = {'duration':10,'streams':[{'codec_type':'video'},{'codec_type':'audio'}],
                    'output':{'duration':10,'streams':[{'codec_type':'video'},{'codec_type':'audio'}]},
                    'stream_savings':{'video':{'input':10000000,'output':5000000},
                                      'audio':{'input':90000000,'output':90000000}}}
            try:
                engine.db.execute("INSERT INTO jobs(id,fingerprint,source,state,created,settings,kind,info) VALUES(?,?,?,?,?,?,?,?)",
                                  ('result','test','movie.mkv','completed',0,'{}','full',json.dumps(info)))
                engine.db.commit()
                with patch.object(media, 'measure_video_bitrate') as measure:
                    result = library.video_bitrates(engine,'result')
                measure.assert_not_called()
                self.assertEqual(result, {'original':8000000,'result':4000000,'scope':'full'})
                self.assertEqual(engine.jobs()[0]['info']['video_bitrates'],result)
            finally:
                engine.db.close()


if __name__ == '__main__':
    unittest.main()
