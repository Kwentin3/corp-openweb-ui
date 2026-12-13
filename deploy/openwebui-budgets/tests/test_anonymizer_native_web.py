"""Projection and actor binding at the native retrieval boundary.

The actual patched loader/helper bodies are exercised by
verify_anonymizer_native_loader.py; these checks cover the small adapter.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch


HERE = Path(__file__).parents[1]


def candidate(name, path):
    spec = spec_from_file_location(name, path)
    result = module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


class NativeWebBoundTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.issuer = candidate("candidate_anonymizer_native", HERE / "anonymizer_native.py")
        self.user = SimpleNamespace(id="employee-1")
        self.request = object()
        self.config = ModuleType("open_webui.models.config")
        self.config.Config = SimpleNamespace(get=AsyncMock(return_value=0))
        self.retrieval = ModuleType("open_webui.retrieval.utils")
        self.retrieval.get_content_from_url = AsyncMock()
        self.modules = patch.dict(sys.modules, {
            self.config.__name__: self.config, self.retrieval.__name__: self.retrieval,
            "employee_budget_provenance": candidate("employee_budget_provenance", HERE / "provenance.py"),
        })
        self.modules.start()
        self.addCleanup(self.modules.stop)

    async def fetch(self, documents, content="Native complete content"):
        self.retrieval.get_content_from_url.return_value = (content, documents)
        result = await self.issuer.native_fetch_with_links(self.request, "https://example.org/start", self.user)
        self.retrieval.get_content_from_url.assert_awaited_once_with(
            self.request, "https://example.org/start", user=self.user)
        return result

    async def test_same_actor_and_source_specific_native_file_ids_survive_projection(self):
        docs = [SimpleNamespace(metadata={"source": "https://example.org/one.pdf", "file_id": "file-1"}),
                SimpleNamespace(metadata={"source": "https://example.org/two.pdf", "file_id": "file-2"})]
        result = await self.fetch(docs)
        self.assertEqual(result["sources"], [doc.metadata for doc in docs])
        self.assertEqual(result["content"], "Native complete content")
        self.assertEqual(result["links"], [])

    async def test_native_dom_links_are_validated_without_scanning_prose(self):
        result = await self.fetch([SimpleNamespace(metadata={"final_source": "https://example.org/final",
            "links": ["https://example.org/report.pdf", "javascript:alert(1)", "https://a:b@example.org/",
                      "https://example.org/report.pdf"]})], content="https://not-a-link.example/")
        self.assertEqual(result["links"], ["https://example.org/report.pdf"])
        self.assertEqual(result["final_source"], "https://example.org/final")

    async def test_overflow_keeps_content_pdf_and_later_source_specific_files(self):
        links = ["https://example.org/report.pdf"] + ["https://example.org/" + str(n) for n in range(600)]
        documents = [SimpleNamespace(metadata={"links": links, "source": "https://example.org/one.pdf", "file_id": "file-1"}),
                     SimpleNamespace(metadata={"source": "https://example.org/two.pdf", "file_id": "file-2"})]
        result = await self.fetch(documents)
        self.assertEqual(result["links"], links[:512])
        self.assertTrue(result["links_truncated"])
        self.assertNotIn("link_discovery_error", result)
        self.assertEqual(result["content"], "Native complete content")
        self.assertEqual(result["sources"], [{"source": doc.metadata["source"], "file_id": doc.metadata["file_id"]}
                                            for doc in documents])

    async def test_exactly_512_distinct_links_is_complete(self):
        links = ["https://example.org/" + str(n) for n in range(512)]
        result = await self.fetch([SimpleNamespace(metadata={"links": links + links[:2]})])
        self.assertEqual(result["links"], links)
        self.assertNotIn("links_truncated", result)

    async def test_truncation_changes_only_returned_content_and_missing_user_cannot_load(self):
        self.config.Config.get.return_value = 6
        result = await self.fetch([SimpleNamespace(metadata={"source": "https://example.org/a.pdf", "file_id": "file-1"})])
        self.assertEqual(result["content"], "Native\n\n[Content truncated...]")
        self.assertEqual(result["sources"][0]["file_id"], "file-1")
        self.retrieval.get_content_from_url.reset_mock()
        with self.assertRaisesRegex(ValueError, "anonymizer_fetch_user"):
            await self.issuer.native_fetch_with_links(self.request, "https://example.org/a.pdf", None)
        self.retrieval.get_content_from_url.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
