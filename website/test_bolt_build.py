"""Exercise the deployment adapter against a local HTTP build archive."""
import functools
import hashlib
import http.server
import json
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

ADAPTER = Path(__file__).with_name('bolt-build.mjs')


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


class BuildTransferChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source, self.project = self.root / 'source', self.root / 'project'
        self.source.mkdir()
        self.project.mkdir()
        (self.source / 'index.html').write_text('<html><script src="/NodeAI-rework/app.js"></script></html>')
        (self.source / 'app.js').write_text('const base="/NodeAI-rework/"; const source="https://github.com/Ekanshthegreat/NodeAI-rework/blob/main/README.md";')
        (self.source / 'site image.svg').write_text('<svg/>')
        self.manifest = {'version': 1, 'revision': '1' * 40, 'base': '/NodeAI-rework/', 'files': []}
        for path in [self.source / 'index.html', self.source / 'app.js', self.source / 'site image.svg']:
            data = path.read_bytes()
            self.manifest['files'].append({'path': path.name, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
        self.save_manifest()
        handler = functools.partial(QuietHandler, directory=str(self.source))
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.url = f'http://127.0.0.1:{self.server.server_port}/'

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def save_manifest(self):
        (self.source / 'site-files.json').write_text(json.dumps(self.manifest))

    def run_build(self):
        return subprocess.run(['node', str(ADAPTER), self.url], cwd=self.project,
                              text=True, capture_output=True, timeout=20)

    def test_valid_build_rewrites_local_paths_and_keeps_source_links(self):
        result = self.run_build()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('src="/app.js"', (self.project / 'dist/index.html').read_text())
        script = (self.project / 'dist/app.js').read_text()
        self.assertIn('base="/"', script)
        self.assertTrue((self.project / 'dist/site image.svg').exists())
        self.assertIn('github.com/Ekanshthegreat/NodeAI-rework/blob', script)
        provenance = json.loads((self.project / 'dist/deployment.json').read_text())
        self.assertEqual(provenance['revision'], '1' * 40)

    def test_corrupted_download_preserves_the_previous_build(self):
        previous = self.project / 'dist'
        previous.mkdir()
        (previous / 'index.html').write_text('previous successful build')
        (self.source / 'app.js').write_text('corrupted or partially published asset')
        result = self.run_build()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('verification failed', result.stderr)
        self.assertEqual((previous / 'index.html').read_text(), 'previous successful build')
        self.assertEqual(list(self.project.glob('.nodeai-build-*')), [])

    def test_traversal_is_rejected_before_writing(self):
        self.manifest['files'][0]['path'] = '../outside.html'
        self.save_manifest()
        result = self.run_build()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Invalid build file entry', result.stderr)
        self.assertFalse((self.root / 'outside.html').exists())
        self.assertFalse((self.project / 'dist').exists())
