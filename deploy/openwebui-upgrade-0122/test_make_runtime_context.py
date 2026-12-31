"""Exercise the real runtime packager with synthetic reviewed frontend bytes.

These tests qualify the packaged inputs, not a Docker build or a deployed UI.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PROVIDER_BUNDLE = REPO / 'deploy/openwebui-patches/provider-context-v0.12.2'
STATUS_MANIFEST = REPO / 'deploy/openwebui-patches/status-position-v0.12.2/manifest.json'
PDF_PROBE_BUNDLE = REPO / 'deploy/openwebui-patches/web-pdf-probe-v0.12.2'
FILE_HANDOFF_BUNDLE = REPO / 'deploy/openwebui-patches/web-file-handoff-v0.12.2'
LINK_METADATA_BUNDLE = REPO / 'deploy/openwebui-patches/web-link-metadata-v0.12.2'
CODEC_BUNDLE = REPO / 'deploy/openwebui-patches/brotli-compat-v0.12.2'
OBSERVER_FILES = {
    'provider_context_capture.py', 'capture_control.py', 'apply_capture.py', 'verify_capture.py',
}


class RuntimeContextPackaging(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='runtime-context-fixture-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.frontend = self.root / 'reviewed-frontend'
        self.build = self.frontend / 'build'
        self.build.mkdir(parents=True)
        self.output = self.root / 'packaged-runtime'
        self.identity = 'a' * 64
        self.files = {
            'index.html': b'<html><body>Synthetic reviewed frontend</body></html>\n',
            '_app/version.json': json.dumps({'version': self.identity}).encode('utf-8'),
            '_app/immutable/app.js': 'export const title = "\u0421\u0447\u0451\u0442";\n'.encode('utf-8'),
        }
        for name, data in self.files.items():
            path = self.build / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.manifest = {
            name: {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
            for name, data in self.files.items()
        }
        self.manifest_path = self.frontend / 'frontend-files.json'
        self.manifest_path.write_text(json.dumps(self.manifest), encoding='utf-8')
        self.receipt = {
            'upstream_version': '0.12.2',
            'upstream_commit': '6a18585ff4c2e5f6805f682222cfbc46dc669ef8',
            'build_identity': self.identity,
            'native_build_command': 'npm run build',
            'source_archive_sha256': 'b' * 64,
            'input_receipt_sha256': 'c' * 64,
            'frontend_sources_sha256': 'd' * 64,
            'status_patch_manifest_sha256': hashlib.sha256(STATUS_MANIFEST.read_bytes()).hexdigest(),
            'artifact_sha256': 'e' * 64,
            'build_files': len(self.files),
            'build_uncompressed_bytes': sum(map(len, self.files.values())),
            'build_files_manifest_sha256': hashlib.sha256(self.manifest_path.read_bytes()).hexdigest(),
            'native_build_success': True,
            'sourcemap': False,
            'build_directory': str(self.build),
            'private_operator_note': 'PRIVATE-FIXTURE-EXCLUDED',
        }
        self.save_receipt()
        (self.frontend / 'private.env').write_text('PRIVATE-FIXTURE-EXCLUDED', encoding='utf-8')

    def save_receipt(self):
        (self.frontend / 'frontend-artifact-receipt.json').write_text(
            json.dumps(self.receipt), encoding='utf-8')

    def package(self):
        return subprocess.run(
            [sys.executable, '-X', 'utf8', str(HERE / 'make_runtime_context.py'),
             '--frontend', str(self.frontend), '--output', str(self.output)],
            capture_output=True, text=True, encoding='utf-8', timeout=30, check=False,
        )

    def test_complete_observer_and_existing_runtime_inputs_are_packaged_exactly(self):
        result = self.package()
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads(result.stdout)
        self.assertEqual(summary['build_identity'], self.identity)
        self.assertEqual(summary['frontend_files'], len(self.files))
        for name, expected in self.files.items():
            self.assertEqual((self.output / 'build' / name).read_bytes(), expected)
        for name in OBSERVER_FILES:
            with self.subTest(observer_file=name):
                self.assertEqual((self.output / 'provider-context' / name).read_bytes(),
                                 (PROVIDER_BUNDLE / name).read_bytes())
        self.assertTrue(all(path.suffix in {'.py', '.json'}
                            for path in (self.output / 'provider-context').iterdir()))
        for destination, source in (
            ('tool-context/apply_context.py', 'tool-context-v0.12.2/apply_context.py'),
            ('media-upload/apply_media.py', 'media-upload-v0.12.2/apply_media.py'),
            ('provider-response/apply_response.py', 'provider-response-v0.12.2/apply_response.py'),
            ('provider-response/verify_installer.py', 'provider-response-v0.12.2/verify_installer.py'),
            ('provider-response/manifest.json', 'provider-response-v0.12.2/manifest.json'),
        ):
            self.assertEqual((self.output / destination).read_bytes(),
                             (REPO / 'deploy/openwebui-patches' / source).read_bytes())
        self.assertEqual((self.output / 'runtime.Dockerfile').read_bytes(),
                         (HERE / 'runtime.Dockerfile').read_bytes())
        self.assertEqual((self.output / 'frontend-files.json').read_bytes(), self.manifest_path.read_bytes())
        receipt = json.loads((self.output / 'frontend-receipt.json').read_text(encoding='utf-8'))
        self.assertEqual(receipt['build_files_manifest_sha256'],
                         hashlib.sha256((self.output / 'frontend-files.json').read_bytes()).hexdigest())
        self.assertEqual(receipt['status_patch_manifest_sha256'],
                         hashlib.sha256((self.output / 'status-position-manifest.json').read_bytes()).hexdigest())
        self.assertEqual((self.output / 'status-position-manifest.json').read_bytes(), STATUS_MANIFEST.read_bytes())
        self.assertNotIn('build_directory', receipt)
        self.assertNotIn('private_operator_note', receipt)
        self.assertFalse((self.output / 'private.env').exists())
        self.assertFalse((self.output / 'provider-context/capture.json').exists())
        for path in PDF_PROBE_BUNDLE.iterdir():
            if path.is_file() and path.suffix in {'.py', '.json', '.patch', '.sha256'}:
                self.assertEqual((self.output / 'web-pdf-probe' / path.name).read_bytes(),
                                 path.read_bytes())
        for path in FILE_HANDOFF_BUNDLE.iterdir():
            if path.is_file() and path.suffix in {'.py', '.json', '.patch', '.sha256'}:
                self.assertEqual((self.output / 'web-file-handoff' / path.name).read_bytes(),
                                 path.read_bytes())
        for path in CODEC_BUNDLE.iterdir():
            if path.is_file() and path.suffix in {'.py', '.json', '.sha256', '.whl', '.txt'}:
                self.assertEqual((self.output / 'brotli-compat' / path.name).read_bytes(),
                                 path.read_bytes())
        for path in LINK_METADATA_BUNDLE.iterdir():
            if path.is_file() and path.suffix in {'.py', '.json', '.patch', '.sha256'}:
                self.assertEqual((self.output / 'web-link-metadata' / path.name).read_bytes(), path.read_bytes())

    def test_committed_rollback_inputs_supply_the_response_package(self):
        # The active builder exports 0.14.0; the retained 0.12.2 rollback
        # packager must still work from its own committed public inputs.
        archive = self.root / 'git-inputs.tar'
        subprocess.run(['git', '-C', str(REPO), 'archive', '--format=tar', '--output', str(archive),
                        'HEAD', 'deploy/openwebui-upgrade-0122',
                        'deploy/openwebui-patches/tool-context-v0.12.2',
                        'deploy/openwebui-patches/media-upload-v0.12.2',
                        'deploy/openwebui-patches/provider-context-v0.12.2',
                        'deploy/openwebui-patches/provider-response-v0.12.2',
                        'deploy/openwebui-patches/status-position-v0.12.2',
                        'deploy/openwebui-patches/web-pdf-probe-v0.12.2',
                        'deploy/openwebui-patches/web-file-handoff-v0.12.2',
                        'deploy/openwebui-patches/web-link-metadata-v0.12.2',
                        'deploy/openwebui-patches/brotli-compat-v0.12.2'], check=True, timeout=30)
        exported = self.root / 'committed-source'
        exported.mkdir()
        with tarfile.open(archive) as bundle:
            bundle.extractall(exported, filter='data')
        result = subprocess.run([sys.executable, '-X', 'utf8',
            str(exported / 'deploy/openwebui-upgrade-0122/make_runtime_context.py'),
            '--frontend', str(self.frontend), '--output', str(self.output)],
            capture_output=True, text=True, encoding='utf-8', timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in ('apply_response.py', 'verify_installer.py', 'manifest.json'):
            self.assertEqual((self.output / 'provider-response' / name).read_bytes(),
                (exported / 'deploy/openwebui-patches/provider-response-v0.12.2' / name).read_bytes())
        # Public diffs are source review artifacts; the runtime packager ships
        # the actual installer replacement code and its manifest, not *.patch.
        main_diff = exported / 'deploy/openwebui-patches/provider-response-v0.12.2/main.patch'
        manifest = json.loads((self.output / 'provider-response/manifest.json').read_text(encoding='utf-8'))
        main = next(item for item in manifest['files'] if item['path'] == 'backend/open_webui/main.py')
        self.assertEqual(main['patch_sha256'], hashlib.sha256(main_diff.read_bytes()).hexdigest())
        metadata = self.output / 'web-link-metadata'
        self.assertEqual((metadata / 'metadata.patch').read_bytes(),
            (exported / 'deploy/openwebui-patches/web-link-metadata-v0.12.2/metadata.patch').read_bytes())

    def test_failed_frontend_binding_leaves_no_runtime_context(self):
        for failure in ('changed_body', 'changed_manifest', 'extra_file', 'missing_file',
                        'wrong_upstream', 'wrong_status_patch', 'failed_native_build'):
            with self.subTest(failure=failure):
                original_manifest = self.manifest_path.read_bytes()
                original_receipt = dict(self.receipt)
                if failure == 'changed_body':
                    (self.build / 'index.html').write_bytes(b'Unreviewed frontend bytes')
                elif failure == 'changed_manifest':
                    self.manifest_path.write_text('{}', encoding='utf-8')
                elif failure == 'extra_file':
                    (self.build / 'unreviewed.js').write_bytes(b'Unreviewed extra file')
                elif failure == 'missing_file':
                    (self.build / 'index.html').unlink()
                elif failure == 'wrong_upstream':
                    self.receipt['upstream_commit'] = 'f' * 40
                    self.save_receipt()
                elif failure == 'wrong_status_patch':
                    self.receipt['status_patch_manifest_sha256'] = 'f' * 64
                    self.save_receipt()
                else:
                    self.receipt['native_build_success'] = False
                    self.save_receipt()
                result = self.package()
                self.assertNotEqual(result.returncode, 0, failure)
                self.assertIn('AssertionError', result.stderr, failure)
                self.assertFalse(self.output.exists(), failure)
                for name, data in self.files.items():
                    (self.build / name).write_bytes(data)
                (self.build / 'unreviewed.js').unlink(missing_ok=True)
                self.manifest_path.write_bytes(original_manifest)
                self.receipt = original_receipt
                self.save_receipt()


if __name__ == '__main__':
    unittest.main()
