"""Run actual handoff source against HTTP, native Files and upload boundaries.

Usage: python verify_handoff.py SOURCE_ROOT
No network, provider, persistent DB or storage writes. Temporary downloads are real.
"""
from __future__ import annotations

import ast
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

SOURCE_ROOT = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else Path('/app')
URL = 'https://example.test/source.pdf'
RAW = b'%PDF-1.7\noriginal binary document\x00\xff'
USER = SimpleNamespace(id='employee-1', role='user')
CONTENT = 'Extracted document content'


def functions(relative, names, namespace):
    tree = ast.parse((SOURCE_ROOT / relative).read_text(encoding='utf-8'))
    selected = [node for node in tree.body if
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names or
        isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id in names for target in node.targets)]
    module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), *selected], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), str(SOURCE_ROOT / relative), 'exec'), namespace)
    return namespace


def module(name, **attributes):
    result = ModuleType(name)
    result.__dict__.update(attributes)
    return result


class UploadFile:
    def __init__(self, *, file, filename, headers):
        self.file, self.filename, self.headers = file, filename, headers
        self.content_type = headers.get('content-type')


class NativeHandoffTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.addCleanup(patch.stopall)
        patch('tempfile.tempdir', self.temporary.name).start()
        self.response = Mock(headers={'Content-Type': 'application/pdf'})
        self.response.iter_content.return_value = iter([RAW])
        self.response.closed = False
        self.response.close.side_effect = lambda: setattr(self.response, 'closed', True)
        self.session = Mock()
        self.session.get.return_value = self.response
        self.web = module('open_webui.retrieval.web.utils',
            WEB_LOADER_HEADERS={'User-Agent': 'native-browser'}, validate_url=Mock(),
            get_ssrf_safe_requests_session=Mock(return_value=self.session))
        self.files = SimpleNamespace(get_file_by_id_and_user_id=AsyncMock(return_value=SimpleNamespace(
            id='native-file-1', filename='source.pdf', data={'status': 'completed', 'content': CONTENT})))
        self.upload = AsyncMock(side_effect=self.native_upload)
        self.native_calls = []
        self.modules = {
            self.web.__name__: self.web,
            'fastapi': module('fastapi', UploadFile=UploadFile),
            'starlette.datastructures': module('starlette.datastructures', Headers=dict),
            'open_webui.routers.files': module('open_webui.routers.files', upload_file_handler=self.upload),
        }
        patch.dict(sys.modules, self.modules).start()
        self.loader = Mock()
        self.loader.load.return_value = [SimpleNamespace(page_content='Legacy text', metadata={})]
        self.config = {'rag.file.max_size': 20, 'web.loader.ssl_verification': True}
        self.namespace = functions('backend/open_webui/retrieval/utils.py', {
            '_download_binary_response', '_extract_text_from_binary_response', 'TEXT_APPLICATION_CONTENT_TYPES',
            '_is_text_content_type', '_get_content_from_url', 'get_content_from_url'},
            {'asyncio': asyncio, 'os': os, 'Files': self.files, 'Document': SimpleNamespace,
             'ERROR_MESSAGES': SimpleNamespace(FILE_TOO_LARGE=lambda **kwargs: 'File too large'),
             'is_youtube_url': lambda url: False, 'AIOHTTP_CLIENT_ALLOW_REDIRECTS': False,
             'get_loader': Mock(return_value=self.loader), 'build_loader_from_config': Mock(return_value=self.loader)})

    async def native_upload(self, request, *, file, metadata, process, process_in_background, user):
        self.assertTrue(self.response.closed, 'response must close before native processing')
        self.assertIs(user, USER)
        self.assertTrue(process)
        self.assertFalse(process_in_background)
        self.native_calls.append((file.file.read(), file.filename, file.content_type, metadata))
        return {'id': 'native-file-1', 'data': {'status': 'pending'}}

    async def fetch(self, user=USER, url=URL):
        return await self.namespace['get_content_from_url'](None, url, config=self.config, user=user)

    def assert_clean(self):
        self.assertEqual(list(Path(self.temporary.name).iterdir()), [])
        self.assertTrue(self.response.closed)

    async def test_binary_uses_native_actor_file_bytes_completed_content_and_url(self):
        for mime, url in [('application/pdf', URL), ('application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'https://example.test/source.docx')]:
            with self.subTest(mime=mime):
                self.response.headers = {'Content-Type': mime}
                self.response.iter_content.return_value = iter([RAW])
                content, docs = await self.fetch(url=url)
                self.assertEqual(content, CONTENT)
                self.assertEqual(docs[0].metadata['file_id'], 'native-file-1')
                self.assertEqual(docs[0].metadata['source'], url)
                self.assertEqual(docs[0].metadata['url'], url)
                self.assertEqual(self.native_calls[-1], (RAW, url.rsplit('/', 1)[-1], mime, {'source_url': url}))
                self.files.get_file_by_id_and_user_id.assert_awaited_with('native-file-1', USER.id)
                self.assert_clean()
        self.loader.load.assert_not_called()

    async def test_failed_pending_missing_and_empty_files_do_not_return_context(self):
        for file in [None, SimpleNamespace(data={'status': 'failed', 'content': 'partial'}),
                     SimpleNamespace(data={'status': 'pending', 'content': 'partial'}),
                     SimpleNamespace(data={'status': 'completed', 'content': '  '})]:
            with self.subTest(file=file):
                self.response.iter_content.return_value = iter([RAW])
                self.files.get_file_by_id_and_user_id.return_value = file
                with self.assertRaisesRegex(ValueError, 'did not complete'):
                    await self.fetch()
                self.assert_clean()

    async def test_upload_error_closes_response_and_removes_temporary_download(self):
        self.upload.side_effect = ValueError('native processing rejected')
        with self.assertRaisesRegex(ValueError, 'native processing rejected'):
            await self.fetch()
        self.assert_clean()

    async def test_bounded_stream_rejects_before_native_storage(self):
        self.config['rag.file.max_size'] = 1
        self.response.iter_content.return_value = iter([b'x' * (1024 * 1024), b'x'])
        with self.assertRaisesRegex(ValueError, 'File too large'):
            await self.fetch()
        self.upload.assert_not_awaited()
        self.assert_clean()

    async def test_html_retains_native_probe_settings_and_web_loader(self):
        for verify_ssl in [True, False]:
            self.config['web.loader.ssl_verification'] = verify_ssl
            self.response.headers = {'Content-Type': 'text/html; charset=utf-8'}
            content, docs = await self.fetch()
            self.assertEqual(content, 'Legacy text')
            self.assertEqual(self.session.headers, self.web.WEB_LOADER_HEADERS)
            self.assertIs(self.session.verify, verify_ssl)
            self.session.get.assert_called_with(URL, stream=True, timeout=30, allow_redirects=False)
            self.upload.assert_not_awaited()
            self.assert_clean()

    async def test_other_callers_without_actor_retain_legacy_binary_loader(self):
        content, docs = await self.fetch(user=None)
        self.assertEqual(content, 'Legacy text')
        self.assertEqual(docs[0].metadata['source'], URL)
        self.upload.assert_not_awaited()
        self.assert_clean()

    async def test_media_retains_existing_loader_without_native_upload_or_events(self):
        for mime in ['audio/mpeg', 'video/mp4', 'image/png']:
            with self.subTest(mime=mime):
                self.response.headers = {'Content-Type': mime}
                self.response.iter_content.return_value = iter([RAW])
                content, docs = await self.fetch()
                self.assertEqual(content, 'Legacy text')
                self.assertEqual(docs[0].metadata['source'], URL)
                self.upload.assert_not_awaited()
                self.assert_clean()

    async def test_failed_probe_and_text_or_missing_mime_cannot_return_raw_pdf(self):
        raw_pdf = ' \n\t%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<</Type/Catalog>>\nendobj\n'
        self.loader.load.return_value = [SimpleNamespace(page_content=raw_pdf, metadata={})]
        for mime in [None, 'text/html', '']:
            with self.subTest(mime=mime):
                self.session.get.side_effect = PermissionError('probe denied') if mime is None else None
                self.response.headers = {'Content-Type': mime or ''}
                with self.assertRaisesRegex(ValueError, '^Web loader returned raw PDF content; document extraction required$') as error:
                    await self.fetch()
                self.assertNotIn('%PDF-', str(error.exception))
                self.assertNotIn('1 0 obj', str(error.exception))
                self.upload.assert_not_awaited()
                self.assertEqual(list(Path(self.temporary.name).iterdir()), [])

    async def test_cancelled_download_drains_worker_and_cleans_before_return(self):
        started, release = threading.Event(), threading.Event()

        def chunks(size):
            started.set()
            if not release.wait(2):
                raise TimeoutError('test download was not released')
            yield RAW

        self.response.iter_content.side_effect = chunks
        task = asyncio.create_task(self.fetch())
        self.assertTrue(await asyncio.to_thread(started.wait, 2))
        task.cancel()
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.upload.assert_not_awaited()
        self.assert_clean()

    async def test_cancelled_probe_closes_returned_response(self):
        started, release = threading.Event(), threading.Event()

        def probe(*args, **kwargs):
            started.set()
            if not release.wait(2):
                raise TimeoutError('test probe was not released')
            return self.response

        self.session.get.side_effect = probe
        task = asyncio.create_task(self.fetch())
        self.assertTrue(await asyncio.to_thread(started.wait, 2))
        task.cancel()
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.upload.assert_not_awaited()
        self.assert_clean()

    async def test_cancellation_does_not_close_native_upload_stream_while_owned(self):
        started, release = asyncio.Event(), asyncio.Event()

        async def native_upload(request, *, file, **kwargs):
            started.set()
            await release.wait()
            self.assertFalse(file.file.closed)
            self.assertEqual(file.file.read(), RAW)
            return {'id': 'native-file-1'}

        self.upload.side_effect = native_upload
        task = asyncio.create_task(self.fetch())
        await asyncio.wait_for(started.wait(), timeout=2)
        task.cancel()
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assert_clean()


class BuiltinBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_trusted_user_and_native_content_cap(self):
        helper = AsyncMock(return_value=(CONTENT, []))
        namespace = functions('backend/open_webui/tools/builtin.py', {'fetch_url'}, {
            'get_content_from_url': helper, 'UserModel': lambda **user: SimpleNamespace(**user),
            'Config': SimpleNamespace(get=AsyncMock(return_value=9)), 'JSONCodec': json,
            'log': Mock()})
        request = object()
        content = await namespace['fetch_url'](URL, __request__=request, __user__={'id': USER.id, 'role': USER.role})
        self.assertEqual(content, CONTENT[:9] + '\n\n[Content truncated...]')
        args, kwargs = helper.await_args
        self.assertEqual(args, (request, URL))
        self.assertEqual(kwargs['user'].id, USER.id)
        helper.reset_mock()
        result = json.loads(await namespace['fetch_url'](URL, __request__=request))
        self.assertIn('error', result)
        helper.assert_not_awaited()


if __name__ == '__main__':
    unittest.main(verbosity=2)
