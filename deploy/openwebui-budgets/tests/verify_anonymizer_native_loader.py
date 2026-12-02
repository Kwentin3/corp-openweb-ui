"""Offline source composition proof against installed OpenWebUI 0.12.2.

The installed SafeWebBaseLoader/factory bodies execute unchanged through AST
selection, with real requests hook dispatch, DOM parser and langchain Document.
This avoids cold importing all RAG/Torch for a loader component check. Network,
configuration and binary decoding are fixture leaves; this is not full-app E2E.
Pass the candidate anonymizer_native.py path; provenance.py must be its peer
from the same candidate source directory, as in the declared deployment input.
"""

from importlib.util import module_from_spec, spec_from_file_location
import ast
import asyncio
from hashlib import sha256
import json
import logging
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from typing import AsyncIterator, Dict, Iterator, Sequence, Union
from unittest.mock import patch

import requests
from requests.adapters import BaseAdapter
from bs4 import BeautifulSoup
from langchain_core.documents import Document


def native_source_owners():
    root = Path("/app/backend/open_webui")
    # Importing document_loaders.__init__ cold-loads unrelated RAG integrations.
    # Select the installed BaseLoader.load body used by this synchronous path.
    base_path = Path(sys.modules["langchain_core"].__file__).parent / "document_loaders/base.py"
    base_raw = base_path.read_bytes()
    owner = next(node for node in ast.parse(base_raw).body if isinstance(node, ast.ClassDef) and node.name == "BaseLoader")
    load = next(node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == "load")
    base_namespace = {}
    import __future__
    exec(compile(ast.Module(body=[load], type_ignores=[]), str(base_path), "exec",
                 flags=__future__.annotations.compiler_flag), base_namespace)
    BaseLoader = type("InstalledNativeLoadOwner", (), {"load": base_namespace["load"]})
    web = ModuleType("open_webui.retrieval.web.utils")
    web.__dict__.update(globals(), BaseLoader=BaseLoader, Document=Document, USER_AGENT="qualification",
        AIOHTTP_CLIENT_ALLOW_REDIRECTS=False, DEFAULT_CONFIG={}, log=logging.getLogger("qualification"),
        get_ssrf_safe_requests_session=lambda: None, validate_url=lambda url: True,
        __name__="open_webui.retrieval.web.utils")
    retrieval = ModuleType("open_webui.retrieval.utils")
    retrieval.__dict__.update(Union=Union, Sequence=Sequence, get_web_loader=None, is_youtube_url=lambda url: False,
        _extract_text_from_binary_response=lambda *args: None)
    selections = [(web, root / "retrieval/web/utils.py", {"extract_metadata", "safe_validate_urls", "SafeWebBaseLoader", "get_web_loader"}),
                  (retrieval, root / "retrieval/utils.py", {"get_loader", "_is_text_content_type", "TEXT_APPLICATION_CONTENT_TYPES"})]
    hashes = {str(base_path): sha256(base_raw).hexdigest()}
    for module, path, names in selections:
        raw = path.read_bytes()
        hashes[str(path.relative_to(root))] = sha256(raw).hexdigest()
        nodes = [node for node in ast.parse(raw).body if getattr(node, "name", None) in names
                 or isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id in names for target in node.targets)]
        found = {getattr(node, "name", None) for node in nodes}
        assert names - {"TEXT_APPLICATION_CONTENT_TYPES"} <= found
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), module.__dict__)
    retrieval.get_web_loader = web.get_web_loader
    return web, retrieval, hashes


def main():
    web, retrieval, hashes = native_source_owners()
    codec_path = Path(sys.argv[1]).with_name("provenance.py")
    assert codec_path.is_file(), "candidate provenance.py peer is required"
    codec_spec = spec_from_file_location("employee_budget_provenance", codec_path)
    codec = module_from_spec(codec_spec)
    codec_spec.loader.exec_module(codec)
    sys.modules["employee_budget_provenance"] = codec
    spec = spec_from_file_location("candidate_anonymizer_native", sys.argv[1])
    issuer = module_from_spec(spec)
    spec.loader.exec_module(issuer)
    source = "https://example.org/start"
    final = "https://example.org/final/page"
    html = '<html><head><base href="../dept/"></head><body>Plain unchanged text <a href="people?name=Example">link</a><a href="javascript:alert(1)">bad</a> https://unlinked.example/prose</body></html>'
    requests_seen, responses = [], []
    content_type = "text/html; charset=utf-8"

    class Transport(BaseAdapter):
        def send(self, request, **kwargs):
            requests_seen.append(request.url)
            response = requests.Response()
            response.status_code = 200
            response.url = final
            response.headers["Content-Type"] = content_type
            response._content = html.encode()
            response._content_consumed = True
            response.request = request
            responses.append(response)
            return response

        def close(self):
            pass

    def session():
        value = requests.Session()
        value.trust_env = False
        value.mount("https://", Transport())
        return value

    config = {"web.loader.engine": "", "web.loader.timeout": "", "web.loader.ssl_verification": True,
              "web.loader.concurrent_requests": 2, "web.search.trust_env": False}
    modules = {"open_webui.env": SimpleNamespace(AIOHTTP_CLIENT_ALLOW_REDIRECTS=False),
               "open_webui.retrieval.utils": retrieval, "open_webui.retrieval.web.utils": web}
    with patch.dict(sys.modules, modules), patch.object(web, "get_ssrf_safe_requests_session", side_effect=session), \
            patch.object(web, "validate_url", return_value=True):
        content, documents, metadata = issuer._native_fetch_documents(None, source, config)
        assert requests_seen == [source, source], requests_seen
        assert content == BeautifulSoup(html, "lxml").get_text()
        assert metadata == {"final_source": final, "links": ["https://example.org/dept/people?name=Example"]}, metadata
        assert documents[0].metadata["links"] == metadata["links"]
        requests_seen.clear()
        content_type = "application/pdf"
        decoder = lambda request, response, url, config: ("BINARY", [SimpleNamespace(page_content="BINARY", metadata={})])
        with patch.object(retrieval, "_extract_text_from_binary_response", side_effect=decoder) as binary:
            content, documents, metadata = issuer._native_fetch_documents(None, source, config)
            assert requests_seen == [source]
            assert binary.call_args.args[1] is responses[-1]
            assert content == "BINARY" and metadata is None
    print(json.dumps({"native_sources": hashes, "native_loader": web.SafeWebBaseLoader.__module__, "same_response_hook": "PASS",
        "relative_and_base_href": "PASS", "redirect_final_url": "PASS", "plain_content_preserved": "PASS",
        "prose_not_a_link": "PASS", "html_native_two_requests": "PASS", "binary_same_probe_response": "PASS"}))


if __name__ == "__main__":
    main()
