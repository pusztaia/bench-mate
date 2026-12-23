import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import server


def test_save_and_list_generated_profiles():
    with tempfile.TemporaryDirectory() as tmp:
        generated_dir = Path(tmp) / 'generated'

        assert server.list_generated_profiles(generated_dir) == []

        result = server.save_generated_profile(generated_dir, 'nordic-clarity.json', {'label': 'Nordic Clarity', 'phases': []})
        assert result == {'ok': True, 'file': 'nordic-clarity.json'}
        saved = json.loads((generated_dir / 'nordic-clarity.json').read_text(encoding='utf-8'))
        assert saved['label'] == 'Nordic Clarity'

        rows = server.list_generated_profiles(generated_dir)
        assert len(rows) == 1
        assert rows[0]['file'] == 'nordic-clarity.json'
        assert rows[0]['label'] == 'Nordic Clarity'
        assert rows[0]['size'] > 0

        # missing extension is appended
        result2 = server.save_generated_profile(generated_dir, 'turbo-shot', {'label': 'Turbo Shot'})
        assert result2['file'] == 'turbo-shot.json'
        assert len(server.list_generated_profiles(generated_dir)) == 2

        # path components in the requested filename are stripped, never escape generated_dir
        result3 = server.save_generated_profile(generated_dir, '../../etc/passwd.json', {'label': 'x'})
        assert result3['file'] == 'passwd.json'
        assert (generated_dir / 'passwd.json').exists()
        assert not (Path(tmp) / 'etc').exists()


def test_save_generated_profile_validation():
    with tempfile.TemporaryDirectory() as tmp:
        generated_dir = Path(tmp) / 'generated'
        try:
            server.save_generated_profile(generated_dir, '', {'label': 'x'})
            raise AssertionError('expected ValueError for empty filename')
        except ValueError:
            pass
        try:
            server.save_generated_profile(generated_dir, 'foo.json', 'not-a-dict')
            raise AssertionError('expected ValueError for non-dict profile')
        except ValueError:
            pass


def test_rename_generated_profile():
    with tempfile.TemporaryDirectory() as tmp:
        generated_dir = Path(tmp) / 'generated'
        server.save_generated_profile(generated_dir, 'old-name.json', {'label': 'x'})

        result = server.rename_generated_profile(generated_dir, 'old-name.json', 'new-name')
        assert result == {'ok': True, 'file': 'new-name.json'}
        assert not (generated_dir / 'old-name.json').exists()
        assert (generated_dir / 'new-name.json').exists()

        try:
            server.rename_generated_profile(generated_dir, 'does-not-exist.json', 'whatever.json')
            raise AssertionError('expected FileNotFoundError for missing source')
        except FileNotFoundError:
            pass

        server.save_generated_profile(generated_dir, 'other.json', {'label': 'y'})
        try:
            server.rename_generated_profile(generated_dir, 'other.json', 'new-name.json')
            raise AssertionError('expected ValueError when target already exists')
        except ValueError:
            pass

        try:
            server.rename_generated_profile(generated_dir, '', 'new-name.json')
            raise AssertionError('expected ValueError for empty source')
        except ValueError:
            pass


def test_delete_generated_profile():
    with tempfile.TemporaryDirectory() as tmp:
        generated_dir = Path(tmp) / 'generated'
        server.save_generated_profile(generated_dir, 'to-delete.json', {'label': 'x'})
        assert (generated_dir / 'to-delete.json').exists()

        result = server.delete_generated_profile(generated_dir, 'to-delete.json')
        assert result == {'ok': True, 'file': 'to-delete.json'}
        assert not (generated_dir / 'to-delete.json').exists()

        try:
            server.delete_generated_profile(generated_dir, 'to-delete.json')
            raise AssertionError('expected FileNotFoundError for already-deleted file')
        except FileNotFoundError:
            pass

        try:
            server.delete_generated_profile(generated_dir, '')
            raise AssertionError('expected ValueError for empty filename')
        except ValueError:
            pass


test_save_and_list_generated_profiles()
test_save_generated_profile_validation()
test_rename_generated_profile()
test_delete_generated_profile()
print('Generated profile save/list/rename/delete test passed.')
