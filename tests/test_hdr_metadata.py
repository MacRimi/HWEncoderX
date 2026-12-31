import json
import tempfile
import tracemalloc
import unittest
from pathlib import Path
from unittest.mock import patch

from hwencoderx import hdr


def scene(index):
    return {'SceneFrameIndex': index, 'Anchors': list(range(9)), 'Knee': index / 7, 'Text': 'á"[]{},:'}


class DynamicMetadataTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def write(self, name, value, **options):
        path = self.folder / name
        path.write_text(json.dumps(value, **options), encoding='utf-8')
        return path

    def test_sections_match_the_content_and_not_its_layout(self):
        document = {'JSONInfo': {'Version': '1.0'}, 'SceneInfo': [scene(n) for n in range(300)], 'Frames': 1234567, 'Empty': []}
        first = hdr.hdr10plus_sections(self.write('a.json', document))
        self.assertEqual({key: value[0] for key, value in first.items()}, {'JSONInfo': 1, 'SceneInfo': 300, 'Frames': 1, 'Empty': 0})
        reordered = dict(reversed(list(document.items())))
        self.assertEqual(first, hdr.hdr10plus_sections(self.write('b.json', reordered, indent=2, ensure_ascii=False)))
        document['SceneInfo'][250]['Anchors'][3] += 1
        changed = hdr.hdr10plus_sections(self.write('c.json', document))
        self.assertNotEqual(first['SceneInfo'], changed['SceneInfo'])
        self.assertEqual(first['JSONInfo'], changed['JSONInfo'])

    def test_every_part_boundary_gives_the_same_result(self):
        path = self.write('a.json', {'Frames': 1234567, 'SceneInfo': [scene(1), scene(20)], 'Rate': 23.976})
        expected = hdr.hdr10plus_sections(path)
        content = path.read_text(encoding='utf-8')
        for size in range(1, 12):
            class Parts:
                position = 0
                def __enter__(self): return self
                def __exit__(self, *_): return False
                def read(self, _):
                    self.position += size
                    return content[self.position - size:self.position]
            with patch.object(hdr.Path, 'open', return_value=Parts()):
                self.assertEqual(hdr.hdr10plus_sections(path), expected)

    def test_truncated_or_foreign_documents_are_rejected(self):
        content = json.dumps({'SceneInfo': [scene(1), scene(2)]})
        for value in (content[:-1], content[:-2], content[:40], '', '[1]', '{"SceneInfo" 1}'):
            path = self.folder / 'bad.json'
            path.write_text(value)
            with self.subTest(value=value[:20]), self.assertRaisesRegex(ValueError, 'metadatos HDR10'):
                hdr.hdr10plus_sections(path)

    def test_long_films_are_not_loaded_in_memory(self):
        path = self.write('long.json', {'SceneInfo': [scene(n) for n in range(25000)]}, indent=2)
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.assertEqual(hdr.hdr10plus_sections(path)['SceneInfo'][0], 25000)
        self.assertLess(tracemalloc.get_traced_memory()[1], 2 * path.stat().st_size)


if __name__ == '__main__':
    unittest.main()
