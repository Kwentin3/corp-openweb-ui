"""Affected installer contract using the actual pinned pre-overlay native files."""
import argparse
import ast
import copy
import hashlib
from pathlib import Path
import tempfile


def verify_completion(source, main_source):
    """Execute the changed native AST seams without importing or starting WebUI.

    External Filter/Chats/transport boundaries are finite unit fixtures. These
    cases establish ordering and control flow, not live SQL/Socket acceptance.
    """
    import asyncio
    import json
    import logging
    import time
    from types import SimpleNamespace
    from fastapi import HTTPException
    from starlette.responses import StreamingResponse

    tree = ast.parse(source)
    main_tree = ast.parse(main_source)
    def find(name, root=tree):
        return next(node for node in ast.walk(root)
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name)
    def execute(nodes, namespace):
        module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0),
                                  *copy.deepcopy(nodes)], type_ignores=[])
        exec(compile(ast.fix_missing_locations(module), '<actual-native-response-seam>', 'exec'), namespace)
    def wrapped(nodes, namespace, name='actual'):
        function = ast.AsyncFunctionDef(name=name,
            args=ast.arguments(posonlyargs=[], args=[], kwonlyargs=[], kw_defaults=[], defaults=[]),
            body=copy.deepcopy(nodes), decorator_list=[])
        execute([function], namespace)
        return namespace[name]

    events = []
    class Iterator:
        closed = 0
        async def aclose(self):
            self.closed += 1
    response = SimpleNamespace(body_iterator=Iterator(), background=None)
    async def dispatch(**kwargs):
        pending = kwargs['extra_params'].get('__provider_response_pending_effects__')
        events.append(('assert', pending))
        if reject[0]:
            raise HTTPException(status_code=503, detail='native completion refusal')
        return kwargs['form_data'], {}
    async def flush():
        events.append(('flush',))
    async def emit(value):
        events.append(('emit', value))
    namespace = dict(HTTPException=HTTPException, StreamingResponse=StreamingResponse,
        process_filter_functions=dispatch, log=logging.getLogger('native-completion-unit'),
        json=json, JSONCodec=json, time=time, normalize_usage=lambda value: value,
        flush_pending_delta_data=flush, emit_response_completion_event=emit,
        request=None, filter_context=None, response=response, barrier_functions=[object()],
        filter_extra_params={}, DETECT_CODE_INTERPRETER=False, continuing=False, response_usage={})
    execute([find('ProviderResponseFilterError'), find('provider_response_filter_handler'), find('_split_tool_calls')], namespace)
    reject = [True]
    body = find('stream_body_handler').body
    last_loop = max(index for index, node in enumerate(body) if isinstance(node, ast.AsyncFor))
    eof = wrapped(body[last_loop+1:], namespace, 'actual_eof')
    output = [{'type': 'message', 'id': 'msg_B', 'content': [{'type': 'output_text', 'text': 'admitted text'}]},
              {'type': 'function_call', 'id': 'fc_B', 'call_id': 'B', 'name': 'search_web',
               'arguments': '', 'status': 'in_progress'},
              {'type': 'reasoning', 'id': 'rs_B', 'status': 'in_progress', 'started_at': 1}]
    namespace.update(output=output, prior_output=[], tool_calls=[], response_tool_calls=[])
    try:
        asyncio.run(eof())
    except namespace['ProviderResponseFilterError'] as exc:
        assert exc.detail == 'native completion refusal'
    else:
        raise AssertionError('Silent EOF with an OPEN call reached native completion')
    assert events == [('flush',), ('assert', True)]
    assert output[1]['status'] == 'in_progress' and output[2]['status'] == 'in_progress'
    assert 'ended_at' not in output[2] and response.body_iterator.closed == 1
    assert namespace['tool_calls']
    events.clear(); reject[0] = False
    asyncio.run(eof())
    assert events[:2] == [('flush',), ('assert', True)] and output[2]['status'] == 'completed'
    print('PASS: actual EOF harvest includes OPEN calls before assertion; refusal precedes completed/emits/reasoning')

    # Optional generic Filters stay optional; explicit streaming predicates need completion.
    selected = [SimpleNamespace(provider_response=lambda value: value)]
    async def get_module(*args, **kwargs):
        return selected[0]
    async def select_dispatch(**kwargs):
        return True, {}
    namespace.update(get_function_module=get_module, process_filter_functions=select_dispatch)
    execute([find('get_provider_response_filters')], namespace)
    async def select(completion=None):
        params = {'__body__': {}, '__provider_response_completion__': completion}
        result = await namespace['get_provider_response_filters'](
            StreamingResponse(iter(())), None, [SimpleNamespace(id='native-filter')], None, params)
        return result, params
    result, params = asyncio.run(select())
    assert result and params['__provider_response_streaming__'] is True
    selected[0].provider_response_enabled = lambda value: True
    try:
        asyncio.run(select())
    except namespace['ProviderResponseFilterError']:
        pass
    else:
        raise AssertionError('Explicit predicate without streaming completion accepted')
    print('PASS: actual response type is injected; generic Filter remains optional, incompatible predicate refuses')

    selected[0].provider_response_complete = lambda value: value
    for completion in ('server-tools-v1', 'client-tools-v1'):
        assert asyncio.run(select(completion))[0]
    try:
        asyncio.run(select('caller-claimed-completion'))
    except namespace['ProviderResponseFilterError']:
        pass
    else:
        raise AssertionError('Unknown completion capability accepted')

    # Run the actual generic native wrapper, not an ASGI substitute. External
    # Filter dispatch models admission/refusal; receipt HMAC cases live in the
    # existing CompletionContract tests and HTTP acceptance remains separate.
    async def generic(mode):
        calls, emitted, backgrounds = [], [], []
        frames = ['data: ' + json.dumps({'choices': [{'delta': {'content': 'admitted'}}]}) + '\n\n']
        if mode != 'truncated':
            frames.append('data: ' + json.dumps({'choices': [{'delta': {}, 'finish_reason': 'tool_calls'}]}) + '\n\n')
        frames.append('data: [DONE]\n\n')
        if mode == 'after_done':
            frames.append('data: ' + json.dumps({'choices': [{'delta': {'content': 'late'}}]}) + '\n\n')
        if mode == 'off':
            frames = ['unmodified native OFF line\n']
        if mode == 'pure_error':
            frames = ['data: ' + json.dumps({'error': {'message': 'original provider failure'}}) + '\n\n',
                      'data: [DONE]\n\n']
        class Upstream:
            eof = False
            closed = 0
            def __aiter__(self): return self
            async def __anext__(self):
                if frames:
                    if mode == 'transport' and len(frames) == 1:
                        raise RuntimeError('native transport failure')
                    return frames.pop(0)
                self.eof = True
                raise StopAsyncIteration
            async def aclose(self): self.closed += 1
        upstream = Upstream()
        async def background(): backgrounds.append('closed')
        response = StreamingResponse(upstream, background=background, media_type='text/event-stream')
        async def dispatch(**kwargs):
            kind = kwargs['filter_type']
            params = kwargs['extra_params']
            if kind == 'provider_response_enabled':
                assert params['__provider_response_streaming__'] is True
                assert params['__provider_response_completion__'] == 'client-tools-v1'
                return mode != 'off', {}
            if kind == 'provider_response_complete':
                assert upstream.eof and params['__provider_response_pending_effects__'] is False
                calls.append('complete')
                if mode in ('truncated', 'pure_error'):
                    raise ValueError('terminal receipt missing')
            elif kind == 'provider_response':
                calls.append('admit')
            return kwargs['form_data'], {}
        current = dict(namespace, asyncio=asyncio, response=response, request=None,
            filter_functions=[SimpleNamespace(id='native-filter')], extra_params={}, form_data={},
            FilterContext=SimpleNamespace, ENABLE_API_OUTLET_FILTERS=False,
            process_filter_functions=dispatch)
        execute([find('get_provider_response_filters'), find('provider_response_filter_handler'),
                 find('run_response_background'), find('stream_wrapper')], current)
        wrapper = current['stream_wrapper'](upstream, [])
        if mode == 'cancel':
            emitted.append(await anext(wrapper))
            await wrapper.aclose()
        else:
            async for frame in wrapper:
                if frame == 'data: [DONE]\n\n' and mode not in ('truncated', 'after_done', 'transport'):
                    assert calls[-1] == 'complete'
                emitted.append(frame)
        assert backgrounds == ['closed'] and upstream.closed == 1
        text = ''.join(emitted)
        if mode == 'complete':
            assert calls == ['admit', 'admit', 'complete'] and 'tool_calls' in text
            assert text.endswith('data: [DONE]\n\n') and '"error"' not in text
        elif mode == 'cancel':
            assert calls == ['admit'] and '[DONE]' not in text and '"error"' not in text
        elif mode == 'off':
            assert not calls and text == 'unmodified native OFF line\n'
        else:
            assert '"error"' in text and text.count('[DONE]') == 1
            assert 'late' not in text
            assert ('complete' in calls) == (mode in ('truncated', 'pure_error'))
            if mode == 'pure_error':
                assert 'original provider failure' in text
    for mode in ('complete', 'truncated', 'pure_error', 'after_done', 'transport', 'cancel', 'off'):
        asyncio.run(generic(mode))
    print('PASS: actual generic client stream finalizes before DONE; EOF/error/late-data/disconnect/OFF keep native cleanup')

    # The actual response handler catch returns normally after one partial save;
    # compose it with the native main error finalizer to detect a second write/event.
    handler = find('response_handler')
    owner_try = next(node for node in handler.body if isinstance(node, ast.Try)
                     and any(isinstance(h.type, ast.Name) and h.type.id == 'ProviderResponseFilterError' for h in node.handlers))
    rejection = next(h for h in owner_try.handlers if isinstance(h.type, ast.Name) and h.type.id == 'ProviderResponseFilterError')
    cancelled = next(h for h in owner_try.handlers if isinstance(h.type, ast.Attribute) and h.type.attr == 'CancelledError')
    calls, frames = [], []
    class Chats:
        succeed = True
        @staticmethod
        async def upsert_message_to_chat_by_id_and_message_id(*args):
            calls.append(('save', copy.deepcopy(args[-1])))
            return object() if Chats.succeed else None
    async def emitter(value):
        calls.append(('emit',)); frames.append(copy.deepcopy(value))
    async def emitter_owner(*args, **kwargs):
        assert kwargs == {'update_db': False}
        return emitter
    async def clear(*args):
        calls.append(('clear',))
    async def failed(*args):
        calls.append(('main-failed',))
    namespace.update(asyncio=asyncio, Chats=Chats, save_to_chat=True,
        ctx={'response_errors_via_events': True}, event_emitter=emitter,
        get_event_emitter=emitter_owner, clear_response_stream=clear,
        response_stream_task_id='native-task', metadata={'chat_id': 'chat', 'message_id': 'answer', 'session_id': 'sid'},
        request=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(redis=None))),
        get_message_error_content=lambda value: value.detail, user=None, is_saved_chat_id=lambda value: True,
        publish_chat_failed_event=failed, error_detail=None)
    partial = [{'type': 'function_call', 'call_id': 'A', 'status': 'completed'},
               {'type': 'function_call_output', 'call_id': 'A', 'output': 'admitted A'},
               {'type': 'message', 'status': 'in_progress', 'content': [{'type': 'output_text', 'text': 'admitted text'}]},
               {'type': 'function_call', 'call_id': 'B', 'status': 'completed', 'arguments': ''}]
    namespace['full_output'] = lambda: partial
    execute([find('save_partial_state')], namespace)
    failure = namespace['ProviderResponseFilterError'](status_code=503, detail='native completion refusal')
    namespace['failure'] = failure
    handled = wrapped([ast.Try(body=[ast.Raise(exc=ast.Name(id='failure', ctx=ast.Load()))],
        handlers=[rejection], orelse=[], finalbody=[])], namespace, 'handled_refusal')
    main_process = find('process_chat', main_tree)
    finalizer = next(node for node in ast.walk(main_process) if isinstance(node, ast.Try)
                     and node.finalbody and any(isinstance(n, ast.Name) and n.id == 'error_detail'
                                               for n in ast.walk(node.finalbody[0])))
    finalizer = copy.deepcopy(finalizer)
    finalizer.body = [ast.Return(value=ast.Await(value=ast.Call(func=ast.Name(id='handled_refusal', ctx=ast.Load()), args=[], keywords=[])))]
    through_main = wrapped([ast.Assign(targets=[ast.Name(id='error_detail', ctx=ast.Store())], value=ast.Constant(None)),
                            finalizer], namespace, 'through_main')
    for succeeds in (True, False):
        calls.clear(); frames.clear(); Chats.succeed = succeeds
        asyncio.run(through_main())
        assert [row[0] for row in calls] == (['save', 'emit', 'clear'] if succeeds else ['save', 'emit'])
        assert partial[0]['status'] == 'completed' and partial[3]['status'] == 'incomplete'
        assert frames[0]['data']['output'] == partial and frames[0]['data']['error']
        if not succeeds:
            assert 'could not be saved' in frames[0]['data']['error']['content']
    print('PASS: actual partial catch + main finalizer writes once; quiet None sends unsaved output/error, no retry/clear')
    normal_none = next(node for node in ast.walk(handler) if isinstance(node, ast.If)
                       and isinstance(node.test, ast.BoolOp)
                       and any(isinstance(item, ast.Name) and item.id == 'provider_response_barrier_selected'
                               for item in ast.walk(node.test))
                       and any(isinstance(item, ast.Name) and item.id == 'saved_chat' for item in ast.walk(node.test)))
    namespace.update(saved_chat=None, current_output=partial, provider_response_barrier_selected=False)
    calls.clear(); frames.clear()
    normal_guard = wrapped([normal_none], namespace)
    asyncio.run(normal_guard())
    assert not calls and not frames
    namespace['provider_response_barrier_selected'] = True
    asyncio.run(normal_guard())
    assert [row[0] for row in calls] == ['emit'] and frames[0]['data']['error']
    print('PASS: actual normal-save None guard is selected-barrier only; OFF does not acquire its error path')

    # Execute each real native cleanup owner, including current B on cancellation.
    first = next(node for node in ast.walk(handler) if isinstance(node, ast.Try) and node.finalbody
                 and any(isinstance(item, ast.Assign) and isinstance(item.value, ast.Await)
                         and isinstance(item.value.value, ast.Call)
                         and isinstance(item.value.value.func, ast.Name) and item.value.value.func.id == 'stream_body_handler'
                         for item in node.body))
    continuations = [node for node in ast.walk(handler) if isinstance(node, ast.Try) and node.orelse
                     and any(isinstance(h.type, ast.Name) and h.type.id == 'ProviderResponseFilterError' for h in node.handlers)]
    assert len(continuations) == 2
    async def noop(*args):
        return {}
    for continuation in continuations:
        for mode in ('success', 'denial', 'cancel', 'background_error', 'denial_background_error'):
            backgrounds = []
            async def background_a(): backgrounds.append('A')
            async def background_b():
                backgrounds.append('B')
                if mode in ('background_error', 'denial_background_error'):
                    raise RuntimeError('native cleanup failure')
            a = SimpleNamespace(background=background_a, body_iterator=Iterator())
            b = SimpleNamespace(background=background_b, body_iterator=Iterator())
            async def stream(value, *args):
                if value is b:
                    if mode in ('denial', 'denial_background_error'): raise failure
                    if mode == 'cancel': raise asyncio.CancelledError()
                return {}
            namespace.update(initial_response=a, res=b, stream_body_handler=stream, form_data={}, new_form_data={},
                             prior_output=[], output=[], output_start=0)
            body = [ast.Assign(targets=[ast.Name(id='response', ctx=ast.Store())], value=ast.Name(id='initial_response', ctx=ast.Load())),
                    first, ast.Assign(targets=[ast.Name(id='response', ctx=ast.Store())], value=ast.Name(id='res', ctx=ast.Load())),
                    continuation]
            run = wrapped([ast.Try(body=body, handlers=[cancelled], orelse=[], finalbody=owner_try.finalbody)], namespace)
            try:
                asyncio.run(run())
            except (namespace['ProviderResponseFilterError'], asyncio.CancelledError):
                assert mode in ('denial', 'denial_background_error', 'cancel')
            except RuntimeError as exc:
                assert mode == 'background_error' and str(exc) == 'native cleanup failure'
            assert backgrounds == ['A', 'B']
            if mode == 'cancel': assert b.body_iterator.closed == 1 and a.body_iterator.closed == 0
    print('PASS: actual A/B success, denial and cancellation cleanup owners run each background once and close current B')

from apply_response import (apply, BASELINE, CANDIDATE, ROUTER_BASELINE, ROUTER_CANDIDATE,
                            MAIN_BASELINE, MAIN_CANDIDATE, PREVIOUS_CANDIDATE, REPLACEMENTS,
                            ROUTER_PREVIOUS_CANDIDATE, ROUTER_REPLACEMENTS, REFINEMENTS,
                            COMPLETION_PREDECESSOR, CLIENT_STREAM_REFINEMENTS)


def verify(root):
    originals = {name: (root / name).read_bytes() for name in ('utils/middleware.py', 'routers/openai.py', 'main.py')}
    expected = {'utils/middleware.py': CANDIDATE, 'routers/openai.py': ROUTER_CANDIDATE, 'main.py': MAIN_CANDIDATE}
    assert {name: hashlib.sha256(source).hexdigest() for name, source in originals.items()} == {
        'utils/middleware.py': BASELINE, 'routers/openai.py': ROUTER_BASELINE, 'main.py': MAIN_BASELINE}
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
        print('PASS: exact native baselines, dry run, three pins and idempotence')
        restore()
        previous = originals['utils/middleware.py']
        for old, new in REPLACEMENTS:
            previous = previous.replace(old.encode(), new.encode(), 1)
        assert hashlib.sha256(previous).hexdigest() == PREVIOUS_CANDIDATE
        (target / 'utils/middleware.py').write_bytes(previous)
        previous_router = originals['routers/openai.py']
        for old, new in ROUTER_REPLACEMENTS:
            previous_router = previous_router.replace(old.encode(), new.encode(), 1)
        assert hashlib.sha256(previous_router).hexdigest() == ROUTER_PREVIOUS_CANDIDATE
        (target / 'routers/openai.py').write_bytes(previous_router)
        upgrade = snapshot()
        assert apply(target, check=True) == expected and snapshot() == upgrade
        assert apply(target) == expected and snapshot() == installed
        print('PASS: previous exact middleware/router package upgrades with native cleanup ownership')
        previous = originals['utils/middleware.py']
        for old, new in REPLACEMENTS + REFINEMENTS[:-len(CLIENT_STREAM_REFINEMENTS)]:
            previous = previous.replace(old.encode(), new.encode(), 1)
        assert hashlib.sha256(previous).hexdigest() == COMPLETION_PREDECESSOR
        (target / 'utils/middleware.py').write_bytes(previous)
        upgrade = snapshot()
        assert apply(target, check=True) == expected and snapshot() == upgrade
        assert apply(target) == expected and snapshot() == installed
        print('PASS: exact 2fde completion package upgrades to native client-stream EOF finalization')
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
        print('PASS: middleware/router/main drift fails before changing any package file')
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
        verify_completion(installed['utils/middleware.py'], installed['main.py'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('/app/backend/open_webui'))
    verify(parser.parse_args().root)
