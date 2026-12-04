import tempfile
import unittest
import zipfile
from pathlib import Path

from tools.ci.prepare_game_archive import extract_zip, find_game_root, safe_member_path, validate_url


class PrepareGameArchiveTests(unittest.TestCase):
    def test_requires_a_direct_https_url(self):
        self.assertEqual(validate_url('https://example.com/game.zip'), 'https://example.com/game.zip')
        for url in ('http://example.com/game.zip', 'https:///game.zip', 'https://user:pass@example.com/game.zip'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_url(url)

    def test_rejects_zip_path_traversal_and_windows_absolute_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'extract'
            destination.mkdir()
            for name in ('../outside.txt', r'..\outside.txt', r'C:\outside.txt', '/outside.txt'):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    safe_member_path(name, destination)

    def test_extracts_zip_and_finds_nested_game_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / 'game.zip'
            with zipfile.ZipFile(archive, 'w') as zipped:
                zipped.writestr('release/Terminator 2D NO FATE/GameAssembly.dll', b'assembly')
                zipped.writestr(
                    'release/Terminator 2D NO FATE/Terminator 2D NO FATE_Data/il2cpp_data/Metadata/global-metadata.dat',
                    b'metadata',
                )
            extracted = root / 'extract'
            extract_zip(archive, extracted)
            game = find_game_root(extracted)
            self.assertEqual(game.name, 'Terminator 2D NO FATE')
            self.assertEqual((game / 'GameAssembly.dll').read_bytes(), b'assembly')

    def test_rejects_zip_slip(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / 'bad.zip'
            with zipfile.ZipFile(archive, 'w') as zipped:
                zipped.writestr('../escaped.txt', 'bad')
            with self.assertRaisesRegex(ValueError, 'unsafe path'):
                extract_zip(archive, root / 'extract')
            self.assertFalse((root / 'escaped.txt').exists())

    def test_fails_if_zip_does_not_contain_the_expected_game_layout(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaisesRegex(ValueError, 'Could not identify'):
                find_game_root(root)


if __name__ == '__main__':
    unittest.main()
