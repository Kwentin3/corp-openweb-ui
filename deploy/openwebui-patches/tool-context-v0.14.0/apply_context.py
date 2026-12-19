"""Preserve context and project outbound call IDs on v0.14.0 Responses paths.

This overlay uses the existing connection catalog and provider converter. It adds
no provider client, prompt, tool loop, persistence or history-ordering backport.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

UPSTREAM_COMMIT = 'f8e9e6cef585b4bb83029d717ac4bef47ddb2a28'
ORIGINAL = {'routers/openai.py': '6c5dc0bcbd911a3d898751e3f5f8297a6961be78451cfe91bdfdd0dde86eec3e',
 'utils/middleware.py': 'fc16257360ff5216836c3bfe804f03316a6fa84a54730305a2776ddc1d9be1c1'}
PATCHED = {'routers/openai.py': '1fee00c1ebc220a6a05aa0e3940908c5806cef11e6060dfa0e410b1286e40a37',
 'utils/middleware.py': '8fb6809f2548120eaeabc29d99ab76bf6cd16bc51beab465496b707e9d5f8ff9'}


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise RuntimeError(f'Expected one v0.14.0 context anchor: {old[:110]!r}')
    return source.replace(old, new)


def transform(filename: str, source: str) -> str:
    if filename == 'routers/openai.py':
        source = replace_once(source, "    messages = payload.pop('messages', [])\n", "    payload = dict(payload)  # Keep caller input intact, including on projection refusal.\n    messages = payload.pop('messages', [])\n")
        return replace_once(source, "    responses_payload = {**payload, 'input': input_items}\n", "    # Project only the outgoing Responses representation; persisted provider IDs\n    # may carry opaque signatures required when returning to their original provider.\n    call_ids = {item.get('call_id') for item in input_items\n                if item.get('type') == 'function_call' and isinstance(item.get('call_id'), str)}\n    result_ids = {item.get('call_id') for item in input_items\n                  if item.get('type') == 'function_call_output' and isinstance(item.get('call_id'), str)}\n    original_ids = call_ids | result_ids\n    long_ids = {call_id for call_id in original_ids if len(call_id) > 64}\n    if long_ids:\n        if payload.get('previous_response_id'):\n            raise ValueError('Long Responses call IDs cannot be projected with previous_response_id')\n        if not long_ids <= call_ids & result_ids:\n            raise ValueError('Long Responses call IDs require matching call and output items')\n        projected = {call_id: hashlib.sha256(call_id.encode('utf-8')).hexdigest() for call_id in long_ids}\n        if len({projected.get(call_id, call_id) for call_id in original_ids}) != len(original_ids):\n            raise ValueError('Responses call ID projection would merge distinct IDs')\n        input_items = [\n            {**item, 'call_id': projected[item['call_id']]}\n            if item.get('type') in {'function_call', 'function_call_output'}\n            and item.get('call_id') in projected else item\n            for item in input_items\n        ]\n\n    responses_payload = {**payload, 'input': input_items}\n")
    if filename != 'utils/middleware.py':
        raise ValueError(filename)
    replacements = [('from open_webui.routers.pipelines import (',
      'from open_webui.routers.openai import get_openai_connection\nfrom open_webui.routers.pipelines import ('),
     ('def process_messages_with_output(\n',
      'async def get_output_message_options(model: dict) -> dict:\n'
      '    # Reuse the same native connection owner as the provider sender.\n'
      '    responses = False\n'
      "    if model.get('owned_by') != 'ollama' and model.get('urlIdx') is not None:\n"
      "        _, _, connection = await get_openai_connection(model['urlIdx'])\n"
      "        responses = connection.get('api_type') == 'responses'\n"
      '    return {\n'
      "        'reasoning_format': 'responses' if responses else get_reasoning_format(model),\n"
      "        'flatten_tool_images': not responses,\n"
      '    }\n'
      '\n'
      '\n'
      'def process_messages_with_output(\n'),
     ('    include_file_context: bool = False,\n) -> list[dict]:',
      '    include_file_context: bool = False,\n    flatten_tool_images: bool = True,\n) -> list[dict]:'),
     ('                flatten_tool_images=True,\n            )\n            if output_messages:',
      '                flatten_tool_images=flatten_tool_images,\n            )\n            if output_messages:'),
     ('        reasoning_format=get_reasoning_format(model),\n'
      "        include_file_context=metadata['include_file_context'],",
      "        include_file_context=metadata['include_file_context'],\n"
      '        **await get_output_message_options(model),'),
     ('            process_messages_with_output([assistant_message], '
      'reasoning_format=get_reasoning_format(model))\n',
      '            process_messages_with_output([assistant_message], **await '
      'get_output_message_options(model))\n'),
     ('                *process_messages_with_output([assistant_message], '
      'reasoning_format=get_reasoning_format(model)),\n',
      '                *process_messages_with_output([assistant_message], **await '
      'get_output_message_options(model)),\n'),
     ('                        if ENABLE_RESPONSES_API_STATEFUL and last_response_id:\n',
      '                        message_options = await get_output_message_options(model)\n'
      '                        if ENABLE_RESPONSES_API_STATEFUL and last_response_id:\n'),
     ('                                strip_reasoning_details(strip_tool_images(output, model)),\n'
      '                                raw=True,\n'
      '                                reasoning_format=get_reasoning_format(model),',
      '                                strip_reasoning_details(strip_tool_images(output, model)),\n'
      '                                raw=True,\n'
      '                                **message_options,'),
     ('                                reasoning_format=get_reasoning_format(model),\n'
      '                                flatten_tool_images=True,',
      '                                **message_options,'),
     ("                                if message.get('role') == 'tool' and isinstance(message.get('content'), "
      'list):',
      "                                if message_options['flatten_tool_images'] and message.get('role') == "
      "'tool' and isinstance(message.get('content'), list):"),
     ('                                        reasoning_format=get_reasoning_format(model),\n'
      '                                        flatten_tool_images=True,',
      '                                        **await get_output_message_options(model),'),
     ('request_messages = process_messages_with_output(messages)',
      'request_messages = process_messages_with_output(messages, **message_options)'),
     ('                            reasoning_format=get_reasoning_format(model),\n'
      "                            include_file_context=metadata['include_file_context'],",
      "                            include_file_context=metadata['include_file_context'],\n"
      '                            **await get_output_message_options(model),'),
     ('convert_output_to_messages(initial_output, raw=True, reasoning_format=get_reasoning_format(model))',
      'convert_output_to_messages(initial_output, raw=True, **await get_output_message_options(model))')]
    for old, new in replacements:
        source = replace_once(source, old, new)
    return source
def apply(root: Path, *, check: bool = False) -> str:
    # Preflight every file before writing any: unknown input must never partly apply.
    updates = []
    for filename, original in ORIGINAL.items():
        path = root / filename
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest == PATCHED[filename]:
            continue
        if digest != original:
            raise RuntimeError(f'Unsupported {filename} sha256={digest}')
        updated = transform(filename, data.decode('utf-8')).encode('utf-8')
        if hashlib.sha256(updated).hexdigest() != PATCHED[filename]:
            raise RuntimeError(f'Unexpected {filename} patch result')
        compile(updated, str(path), 'exec')
        updates.append((path, updated))
    if not check:
        for path, data in updates:
            path.write_bytes(data)
    return f'v0.14.0 Responses context {"applicable" if check else "applied"}: {len(updates)} files'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('/app/backend/open_webui'))
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    print(apply(args.root, check=args.check))
