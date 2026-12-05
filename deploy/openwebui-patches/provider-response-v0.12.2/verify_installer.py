"""Affected installer contract using the actual pinned pre-overlay native files."""
import argparse
import ast
import copy
import hashlib
from pathlib import Path
import tempfile

from apply_response import apply, BASELINE, CANDIDATE, ROUTER_BASELINE, ROUTER_CANDIDATE


def verify(root):
    originals = {name: (root / name).read_bytes() for name in ('utils/middleware.py', 'routers/openai.py')}
    expected = {'utils/middleware.py': CANDIDATE, 'routers/openai.py': ROUTER_CANDIDATE}
    assert {name: hashlib.sha256(source).hexdigest() for name, source in originals.items()} == {
        'utils/middleware.py': BASELINE, 'routers/openai.py': ROUTER_BASELINE}
    with tempfile.TemporaryDirectory(prefix='provider-response-installer-') as temp:
        target = Path(temp)
        def restore():
            for name, source in originals.items():
                path = target / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(source)
        def snapshot():
            return {name: (target / name).read_bytes() for name in originals}
        restore()
        assert apply(target, check=True) == expected and snapshot() == originals
        assert apply(target) == expected
        installed = snapshot()
        assert {name: hashlib.sha256(source).hexdigest() for name, source in installed.items()} == expected
        assert apply(target) == expected and apply(target, check=True) == expected and snapshot() == installed
        print('PASS: exact native baseline, dry run, both pins and idempotence')
        for name in originals:
            restore()
            (target / name).write_bytes(originals[name] + b'\n# drift\n')
            drifted = snapshot()
            for check in (True, False):
                try:
                    apply(target, check=check)
                except RuntimeError:
                    pass
                else:
                    raise AssertionError('Source drift accepted: ' + name)
                assert snapshot() == drifted
        print('PASS: either-file drift fails before changing the other file')
        # Execute only the actual native converter function, before/after, on
        # representative native-shaped data; no substitute transport/converter.
        def converter(source):
            tree = ast.parse(source)
            node = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == 'convert_responses_result')
            namespace = {}
            exec(compile(ast.Module(body=[node], type_ignores=[]), '<native-converter>', 'exec'), namespace)
            return namespace[node.name]
        before, after = (converter(source) for source in (originals['routers/openai.py'], installed['routers/openai.py']))
        value = {'id': 'resp_installer', 'model': 'native-selector', 'status': 'completed',
                 'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': 'Native text'}]},
                            {'type': 'function_call', 'call_id': 'call_installer', 'name': 'native_tool', 'arguments': '{}'}],
                 'usage': {'input_tokens': 2, 'output_tokens': 3, 'total_tokens': 5}}
        for fields in (None, {'existing_extension': {'value': 1}}):
            payload = copy.deepcopy(value)
            if fields is not None:
                payload['provider_specific_fields'] = fields
            old, new = before(payload), after(payload)
            if fields is not None:
                assert new.pop('provider_specific_fields') is fields
            else:
                assert 'provider_specific_fields' not in new
            assert old == new
        print('PASS: actual native converter preserves only the present extension; text/tools/usage unchanged')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('/app/backend/open_webui'))
    verify(parser.parse_args().root)
