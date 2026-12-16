"""Offline execution of exact native retrieval/helper and loader bodies.

Usage: python verify_anonymizer_native_loader.py SOURCE_ROOT CANDIDATE_NATIVE.py
SOURCE_ROOT contains the pinned backend after the approved PDF/File overlays
and the proposed metadata diff. No RAG/Torch cold import, HTTP server, provider,
DB or persistent File writes. Real requests dispatch/BeautifulSoup/lxml execute;
network, Config, upload and Files are fixture boundaries. This is not UI E2E.
"""
from __future__ import annotations

import ast
import asyncio
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
import logging
import os
from pathlib import Path
import re
import sys
from types import ModuleType, SimpleNamespace
import urllib.parse
from unittest.mock import AsyncMock, patch

from bs4 import BeautifulSoup
import requests
from requests.adapters import BaseAdapter


def selected(path, names, namespace):
    nodes = [node for node in ast.parse(path.read_bytes()).body if getattr(node, "name", None) in names
        or isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id in names for target in node.targets)]
    import __future__
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec",
                 flags=__future__.annotations.compiler_flag), namespace)


async def main():
    root, candidate_path = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    web_path, retrieval_path = root / "backend/open_webui/retrieval/web/utils.py", root / "backend/open_webui/retrieval/utils.py"
    version = json.loads((root / "package.json").read_text(encoding="utf-8"))["version"]
    assert version in {"0.12.2", "0.14.0"}, "Unqualified native OpenWebUI version"
    # Require the exact reviewed proposal and existing actor/File overlay.
    proposal = candidate_path.parents[1] / f"openwebui-patches/web-link-metadata-v{version}"
    manifest = json.loads((proposal / "manifest.json").read_text())
    assert sha256((proposal / manifest["patch"]).read_bytes()).hexdigest() == manifest["patch_sha256"]
    assert sha256(web_path.read_bytes()).hexdigest() == manifest["candidate_sha256"]
    handoff = json.loads((candidate_path.parents[1] / f"openwebui-patches/web-file-handoff-v{version}/manifest.json").read_text())
    assert sha256(retrieval_path.read_bytes()).hexdigest() == handoff["files"]["backend/open_webui/retrieval/utils.py"]["candidate_sha256"]
    source, final, pdf = "https://example.org/start", "https://example.org/final/page", "https://example.org/dept/report.pdf"
    html = '<html lang="ru"><head><title>Native title</title><base href="../dept/"></head><body>Native text <a href="report.pdf">PDF</a><a href="javascript:alert(1)">bad</a> https://unlinked.example/prose</body></html>'
    seen = []

    class Transport(BaseAdapter):
        def send(self, prepared, **kwargs):
            seen.append((prepared.url, kwargs, dict(prepared.headers)))
            response = requests.Response()
            response.status_code = 200
            response.url = final if prepared.url == source else pdf
            response.headers["Content-Type"] = "text/html; charset=utf-8" if prepared.url == source else "application/pdf"
            response.raw = io.BytesIO(html.encode() if prepared.url == source else b"%PDF-1.7\nsource bytes\x00\xff")
            response.request = prepared
            return response

        def close(self):
            pass

    def session():
        value = requests.Session()
        value.trust_env = False
        value.mount("https://", Transport())
        return value

    class BaseLoader:
        def load(self):
            return list(self.lazy_load())

    config = {"web.loader.engine": "safe_web", "web.loader.timeout": 17,
        "web.loader.ssl_verification": False, "web.loader.concurrent_requests": 2,
        "web.search.trust_env": False, "rag.file.max_size": 1}
    web = ModuleType("open_webui.retrieval.web.utils")
    web.__dict__.update(asyncio=asyncio, urllib=urllib, log=logging.getLogger("native-probe"),
        BaseLoader=BaseLoader, Document=SimpleNamespace, AIOHTTP_CLIENT_ALLOW_REDIRECTS=False,
        get_ssrf_safe_requests_session=session, validate_url=lambda url: True)
    web.USER_AGENT = "Native browser"
    selected(web_path, {"extract_metadata", "safe_validate_urls", "SafeWebBaseLoader", "get_web_loader", "WEB_LOADER_HEADERS"}, web.__dict__)
    actor = SimpleNamespace(id="employee-1")
    uploaded_bytes = []

    class UploadFile:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    async def upload(request, *, file, user, **kwargs):
        assert user is actor and kwargs["process"] is True and kwargs["process_in_background"] is False
        uploaded_bytes.append(file.file.read())
        return {"id": "native-file-1"}

    files = SimpleNamespace(get_file_by_id_and_user_id=AsyncMock(return_value=SimpleNamespace(
        id="native-file-1", filename="report.pdf", data={"status": "completed", "content": "Native OCR text"})))
    retrieval = ModuleType("open_webui.retrieval.utils")
    retrieval.__dict__.update(asyncio=asyncio, os=os, re=re, Config=SimpleNamespace(get_many=AsyncMock(return_value=config)),
        AIOHTTP_CLIENT_ALLOW_REDIRECTS=False, get_web_loader=web.get_web_loader, Files=files, Document=SimpleNamespace)
    selected(retrieval_path, {"get_loader", "is_youtube_url", "get_content_from_url", "_get_content_from_url",
        "_download_binary_response", "_extract_text_from_binary_response", "_is_text_content_type", "TEXT_APPLICATION_CONTENT_TYPES"}, retrieval.__dict__)
    spec = spec_from_file_location("candidate_native", candidate_path)
    issuer = module_from_spec(spec)
    spec.loader.exec_module(issuer)
    config_module = ModuleType("open_webui.models.config")
    config_module.Config = SimpleNamespace(get=AsyncMock(return_value=0))
    codec_spec = spec_from_file_location("employee_budget_provenance", candidate_path.with_name("provenance.py"))
    codec = module_from_spec(codec_spec)
    codec_spec.loader.exec_module(codec)
    modules = {web.__name__: web, retrieval.__name__: retrieval, config_module.__name__: config_module,
        "employee_budget_provenance": codec, "fastapi": SimpleNamespace(UploadFile=UploadFile),
        "starlette.datastructures": SimpleNamespace(Headers=dict),
        "open_webui.routers.files": SimpleNamespace(upload_file_handler=upload)}
    with patch.dict(sys.modules, modules):
        result = await issuer.native_fetch_with_links(None, source, actor)
        assert result["content"] == BeautifulSoup(html, "lxml").get_text()
        assert result["links"] == [pdf] and result["final_source"] == final, result
        assert [item[0] for item in seen] == [source, source], seen
        assert all(item[1]["verify"] is False for item in seen)
        assert [item[1]["timeout"] for item in seen] == [30, 17]
        assert all(item[2]["User-Agent"] == web.WEB_LOADER_HEADERS["User-Agent"] for item in seen)
        seen.clear()
        html = ('<html><head><base href="../dept/"></head><body>Complete native text '
                + ''.join(f'<a href="navigation/{n}">Navigation</a>' for n in range(1626))
                + '<a href="report.pdf">Late PDF</a></body></html>')
        result = await issuer.native_fetch_with_links(None, source, actor)
        assert result["content"] == BeautifulSoup(html, "lxml").get_text()
        assert len(result["links"]) == 1627 and result["links"][1626] == pdf
        assert "links_truncated" not in result
        assert [item[0] for item in seen] == [source, source], seen
        seen.clear()
        result = await issuer.native_fetch_with_links(None, result["links"][1626], actor)
        assert result == {"content": "Native OCR text", "links": [], "sources": [{"source": pdf, "file_id": "native-file-1"}]}, result
        assert [item[0] for item in seen] == [pdf]
        assert uploaded_bytes == [b"%PDF-1.7\nsource bytes\x00\xff"]
        files.get_file_by_id_and_user_id.assert_awaited_once_with("native-file-1", actor.id)
    print(json.dumps({"native_webui_version": version, "native_web_sha256": sha256(web_path.read_bytes()).hexdigest(),
        "native_retrieval_sha256": sha256(retrieval_path.read_bytes()).hexdigest(),
        "same_response_dom_final_base_links": "PASS", "native_html_two_requests_no_metadata_refetch": "PASS",
        "native_1627_links_keep_complete_text_and_unknown_late_pdf": "PASS",
        "native_pdf_one_request_actor_file_original_bytes_completed_text": "PASS", "headers_ssl_timeouts": "PASS"}))


if __name__ == "__main__":
    asyncio.run(main())
