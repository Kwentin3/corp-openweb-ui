"""Exercise the actual URL-probe and web-loader source; no network or model calls.

Run: python verify_probe.py SOURCE_ROOT
Only the changed constructor/functions are AST-isolated, avoiding unrelated runtime
dependencies. HTTP sessions and document parsing are explicit mocked boundaries.
"""
from __future__ import annotations

import ast
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


SOURCE_ROOT = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else Path('/app')


def source_functions(relative, names, namespace):
    tree = ast.parse((SOURCE_ROOT / relative).read_text(encoding='utf-8'))
    selected = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            selected.append(node)
        elif isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id in names for target in node.targets
        ):
            selected.append(node)
        elif isinstance(node, ast.ClassDef) and node.name in names:
            # The tested owner is the real constructor, not its unrelated fetch loop.
            node.body = [item for item in node.body if isinstance(item, ast.FunctionDef) and item.name == '__init__']
            node.bases = [ast.Name(id='object', ctx=ast.Load())]
            selected.append(node)
    module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), *selected], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), str(SOURCE_ROOT / relative), 'exec'), namespace)
    return namespace


class ProbeParityTests(unittest.TestCase):
    def owners(self, verify_ssl, user_agent='goal637-test-browser'):
        loader_session, probe_session = Mock(), Mock()
        session_factory = Mock(side_effect=[loader_session, probe_session])
        web = ModuleType('open_webui.retrieval.web.utils')
        web.__dict__.update(USER_AGENT=user_agent, AIOHTTP_CLIENT_ALLOW_REDIRECTS=False,
                            get_ssrf_safe_requests_session=session_factory, validate_url=Mock())
        source_functions('backend/open_webui/retrieval/web/utils.py',
                         {'WEB_LOADER_HEADERS', 'SafeWebBaseLoader'}, web.__dict__)
        loader = web.SafeWebBaseLoader(['https://example.test/report.pdf'], verify_ssl=verify_ssl)
        fallback = Mock()
        fallback.load.return_value = [SimpleNamespace(page_content='%PDF raw fallback bytes')]
        namespace = source_functions('backend/open_webui/retrieval/utils.py',
            {'TEXT_APPLICATION_CONTENT_TYPES', '_is_text_content_type', '_get_content_from_url_sync'},
            {'is_youtube_url': lambda url: False, 'AIOHTTP_CLIENT_ALLOW_REDIRECTS': False,
             'get_loader': Mock(return_value=fallback),
             '_extract_text_from_binary_response': Mock(return_value=('Extracted PDF text', ['parsed document']))})
        return web, loader, probe_session, fallback, namespace

    def test_pdf_probe_uses_browser_headers_and_ssl_before_binary_extraction(self):
        for verify_ssl in (True, False):
            with self.subTest(verify_ssl=verify_ssl):
                web, loader, session, fallback, namespace = self.owners(verify_ssl)
                response = Mock(headers={'Content-Type': 'application/pdf'})

                def request(url, **kwargs):
                    # Reproduce a site refusing the mismatched probe but accepting
                    # the web loader. Such refusal formerly chose HTML/raw bytes.
                    if session.headers != loader.session.headers or session.verify != loader.session.verify:
                        raise PermissionError('probe client differs from browser loader')
                    return response

                session.get.side_effect = request
                with patch.dict(sys.modules, {'open_webui.retrieval.web.utils': web}):
                    result = namespace['_get_content_from_url_sync'](None, 'https://example.test/report.pdf',
                                {'web.loader.ssl_verification': verify_ssl})
                self.assertEqual(result, ('Extracted PDF text', ['parsed document']))
                fallback.load.assert_not_called()
                namespace['_extract_text_from_binary_response'].assert_called_once()
                web.validate_url.assert_called_once_with('https://example.test/report.pdf')
                session.get.assert_called_once_with('https://example.test/report.pdf', stream=True,
                                                     timeout=30, allow_redirects=False)
                response.close.assert_called_once()

    def test_html_still_uses_configured_web_loader(self):
        web, loader, session, fallback, namespace = self.owners(True)
        fallback.load.return_value = [SimpleNamespace(page_content='Readable HTML')]
        response = session.get.return_value
        response.headers = {'Content-Type': 'text/html; charset=utf-8'}
        with patch.dict(sys.modules, {'open_webui.retrieval.web.utils': web}):
            content, documents = namespace['_get_content_from_url_sync'](None, 'https://example.test/page',
                                    {'web.loader.ssl_verification': True})
        self.assertEqual(content, 'Readable HTML')
        self.assertEqual(len(documents), 1)
        namespace['_extract_text_from_binary_response'].assert_not_called()
        response.close.assert_called_once()

    def test_empty_user_agent_preserves_native_loader_fallback(self):
        web, loader, session, fallback, namespace = self.owners(False, user_agent='')
        self.assertEqual(loader.session.headers['User-Agent'], 'DefaultLangchainUserAgent')
        self.assertFalse(loader.session.verify)
        self.assertEqual(loader.session.headers['Accept-Language'], 'en-US,en;q=0.5')


if __name__ == '__main__':
    unittest.main(verbosity=2)
