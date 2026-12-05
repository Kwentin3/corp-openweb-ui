"""Changed DOM bound in the native OpenWebUI dependency set, without RAG import.

BeautifulSoup/lxml already belong to OpenWebUI; they are intentionally not
required by the LiteLLM-only auth/context qualification image.
"""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest


HERE = Path(__file__).parents[1]


def candidate(name, path):
    spec = spec_from_file_location(name, path)
    result = module_from_spec(spec)
    spec.loader.exec_module(result)
    sys.modules[name] = result
    return result


class NativeWebBoundTests(unittest.TestCase):
    def test_dom_link_overflow_is_explicit_at_the_first_excess_destination(self):
        candidate("employee_budget_provenance", HERE / "provenance.py")
        issuer = candidate("candidate_anonymizer_native", HERE / "anonymizer_native.py")
        response = SimpleNamespace(status_code=200, headers={"Content-Type": "text/html"},
            apparent_encoding="utf-8", url="https://example.org/", text="".join(
                '<a href="/' + str(n) + '">label</a>' for n in range(600)))
        metadata = issuer._native_response_links(response)
        self.assertEqual(len(metadata["links"]), 513)
        self.assertIn("link_discovery_error", metadata)


if __name__ == "__main__":
    unittest.main()
