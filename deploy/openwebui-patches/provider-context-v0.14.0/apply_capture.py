"""Observe final serialized requests in exact OpenWebUI 0.14.0 routers."""
import argparse
import hashlib
from pathlib import Path

UPSTREAM_COMMIT = 'f8e9e6cef585b4bb83029d717ac4bef47ddb2a28'
SUPPORTED = {'1fee00c1ebc220a6a05aa0e3940908c5806cef11e6060dfa0e410b1286e40a37': 'b2e82e57dd6282c20f7ec069e511f6cadd14971c5653ffd4a143ba7b9e018ac3',
 '6c5dc0bcbd911a3d898751e3f5f8297a6961be78451cfe91bdfdd0dde86eec3e': '04dd268a8212234db2fc6c6f72033572df69f312aad870e74b12b13f99a8a3e3'}
IMPORT = b'from open_webui.utils.json_codec import JSONCodec\n'
SERIALIZE = b'    payload = JSONCodec.dumps(payload)\n'
HOOK = (
    b'    await capture_provider_context(\n'
    b'        metadata, payload, request_url,\n'
    b"        selected_model=form_data.get('model'), user_id=user.id,\n"
    b'    )\n'
)


def apply(root, *, check=False):
    path = Path(root) / 'routers/openai.py'
    source = path.read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    if digest in SUPPORTED.values():
        return digest
    if digest not in SUPPORTED:
        raise RuntimeError(f'Unsupported provider router sha256={digest}')
    if source.count(IMPORT) != 1 or source.count(SERIALIZE) != 1:
        raise RuntimeError('Expected one exact native serialization point')
    updated = source.replace(
        IMPORT,
        IMPORT + b'from open_webui.utils.provider_context_capture import capture_provider_context\n',
    ).replace(SERIALIZE, SERIALIZE + HOOK)
    result = hashlib.sha256(updated).hexdigest()
    if result != SUPPORTED[digest]:
        raise RuntimeError('Unexpected provider observer result')
    compile(updated, str(path), 'exec')
    if not check:
        path.write_bytes(updated)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('/app/backend/open_webui'))
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    print(apply(args.root, check=args.check))
