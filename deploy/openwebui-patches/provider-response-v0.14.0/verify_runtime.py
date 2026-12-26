"""Fixed-data qualification inside the isolated, pinned OpenWebUI image.

Uses native main/chat payload/filter/reducer and SQLite history owners. Only
provider IO is synthetic; no production configuration, DB or model is used.
Run with a writable private DATA_DIR and --output to retain bounded evidence.
"""
from __future__ import annotations

import argparse
import ast
import asyncio
import copy
from contextlib import asynccontextmanager
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

# Match the application's native module directory even when this test bundle is
# mounted separately. Qualification assets must not shadow mounted adapters.
sys.path.insert(0, '/app/backend')

FUNCTION_ID = 'synthetic_provider_response_barrier'
GENERIC_FUNCTION_ID = 'synthetic_optional_provider_response'
MODEL_ID = 'synthetic-response-model'
SECRET = 'synthetic-isolated-receipt-secret-at-least-32-bytes'

# Selection is controlled by request-local server state and current admin Valves.
# Caller metadata and UserValves are deliberately not inputs to the decision.
FILTER_SOURCE = '''
from pydantic import BaseModel
class Filter:
    class Valves(BaseModel):
        enabled: bool = False
        priority: int = 1000
    def __init__(self):
        self.valves = self.Valves()
        self.toggle = False
    async def request(self, body: dict, __metadata__=None, __request__=None):
        if getattr(__request__.state, "fixture_tool", None):
            __metadata__["tools"] = {"synthetic_artifact": __request__.state.fixture_tool}
        if self.valves.enabled and getattr(__request__.state, "fixture_protected", False) and getattr(__request__.state, "fixture_adapter_enabled", True):
            from employee_budget_provenance import encode_call, decode_call, sign_anonymizer_receipt
            from employee_budget_anonymizer_native import bind_native_anonymizer_producer
            secret = __request__.state.fixture_secret
            token = encode_call(secret, user_id=__request__.state.user.id,
                chat_id=__metadata__["chat_id"], answer_id=__metadata__["message_id"],
                root_chat_id=__metadata__["chat_id"], root_answer_id=__metadata__["message_id"], model=body["model"])
            claims = decode_call(token, secret, user_id=__request__.state.user.id, model=body["model"])
            body["litellm_metadata"] = {"owui_budget_provenance": token}
            __request__.state.fixture_issued.append({"call_id": claims["jti"], "token": token,
                "tool_messages": len([m for m in body.get("messages", []) if m.get("role") == "tool"])})
            bind_native_anonymizer_producer(__request__, __metadata__, claims, secret, __request__.state.user)
            context = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
            __request__.state.fixture_receipt = sign_anonymizer_receipt(secret, context["receipt"])
        return body
    async def provider_response_enabled(self, body: dict, __request__=None,
            __provider_response_streaming__=None, __provider_response_completion__=None):
        enabled = bool(self.valves.enabled and getattr(__request__.state, "fixture_protected", False))
        if enabled and (type(__provider_response_streaming__) is not bool
                or __provider_response_streaming__ and __provider_response_completion__ != 'server-tools-v1'):
            raise ValueError('Synthetic response requires actual mode and native completion')
        return enabled
    async def provider_response(self, body: dict, __body__=None, __request__=None, __metadata__=None,
            __provider_response_streaming__=None):
        __request__.state.fixture_seen.append({"body": dict(body), "round": len([m for m in __body__.get("messages", []) if m.get("role") == "tool"])})
        if body.get("fixture_reject") or "error" in body and (body.get("choices") or body.get("output")):
            raise ValueError("Synthetic protected response rejected")
        if not getattr(__request__.state, "fixture_adapter_enabled", True):
            if getattr(__request__.state, "fixture_mutate", False):
                body["qualified"] = True
            return body
        from employee_budget_anonymizer_native import accept_native_anonymizer_receipt, pure_native_provider_error
        if pure_native_provider_error(body):
            context = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
            context['provider_error'] = body['response']['error'] if body.get('type') == 'response.failed' else body['error']
            context['terminal_accepted'] = False
            return body
        return await accept_native_anonymizer_receipt(body, __metadata__, __request__, required=True,
                                                      streaming=__provider_response_streaming__)
    async def provider_response_complete(self, body: dict, __request__=None, __metadata__=None,
            __provider_response_streaming__=None, __provider_response_pending_effects__=None):
        if __provider_response_streaming__ is not True or type(__provider_response_pending_effects__) is not bool:
            raise ValueError('Synthetic completion context missing')
        if not getattr(__request__.state, 'fixture_adapter_enabled', True):
            return body
        context = __request__.state._corp_anonymizer_native_producers[id(__metadata__)]
        if context.get('provider_error') is not None:
            from fastapi import HTTPException
            raise HTTPException(status_code=502, detail=context['provider_error'])
        if not context.get('terminal_accepted'):
            raise ValueError('Synthetic stream has no admitted native terminal')
        return body
'''
GENERIC_FILTER_SOURCE = FILTER_SOURCE.replace(
    'async def provider_response_enabled(', 'async def fixture_selection_context(')


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else json.dumps(value, sort_keys=True).encode()).hexdigest()


def identifier():
    return str(uuid4())


def chunk(delta, **fields):
    return {'id': 'synthetic-completion', 'object': 'chat.completion.chunk', 'model': MODEL_ID,
            'choices': [{'index': 0, 'delta': delta, 'finish_reason': None}], **fields}


async def lines(objects, closed):
    try:
        for item in objects:
            yield item if isinstance(item, str) else 'data: ' + json.dumps(item) + '\n\n'
    finally:
        closed.append(True)


class NativeProof:
    def __init__(self, output, phases):
        self.output = output
        self.phases = phases
        self.output.mkdir(parents=True, exist_ok=True)
        self.report = {'scope': 'isolated native fixed-data qualification; no browser or production acceptance',
                       'checks': [], 'provider_payloads': [], 'closed_iterators': [], 'backgrounds': []}

    def check(self, name, condition, **details):
        if not condition:
            raise AssertionError(name + ': ' + repr(details))
        self.report['checks'].append({'name': name, **details})
        print('PASS: ' + name, flush=True)

    async def prepare(self):
        from importlib import import_module
        main = import_module('open_webui.main')
        from open_webui.utils import middleware
        from open_webui.models.users import Users
        from open_webui.models.chats import Chats, ChatForm
        from open_webui.models.functions import Functions, FunctionForm, FunctionMeta
        from starlette.requests import Request
        self.main, self.mw, self.Users, self.Chats = main, middleware, Users, Chats
        self.Request = Request
        self.user = await Users.insert_new_user(identifier(), 'Synthetic user', 'fixture@example.invalid', role='admin')
        self.check('native user inserted', self.user is not None)
        self.chat, self.user_message, self.answer = identifier(), identifier(), identifier()
        messages = {
            self.user_message: {'id': self.user_message, 'role': 'user', 'content': 'Make a harmless synthetic artifact.',
                                'parentId': None, 'childrenIds': [self.answer]},
            self.answer: {'id': self.answer, 'role': 'assistant', 'content': '', 'model': MODEL_ID,
                          'parentId': self.user_message, 'childrenIds': [], 'done': False},
        }
        saved = await Chats.insert_new_chat(self.chat, self.user.id,
            ChatForm(chat={'title': 'Synthetic response barrier', 'history': {'messages': messages, 'currentId': self.answer}}))
        self.check('native SQLite chat inserted', saved is not None)
        await Functions.insert_new_function(self.user.id, 'filter', FunctionForm(id=FUNCTION_ID,
            name='Synthetic provider response barrier', content=FILTER_SOURCE, meta=FunctionMeta()))
        await Functions.update_function_by_id(FUNCTION_ID, {'is_active': True, 'is_global': True, 'valves': {'enabled': True}})
        await Functions.insert_new_function(self.user.id, 'filter', FunctionForm(id=GENERIC_FUNCTION_ID,
            name='Synthetic optional generic response Filter', content=GENERIC_FILTER_SOURCE, meta=FunctionMeta()))
        self.model = {'id': MODEL_ID, 'owned_by': 'openai', 'name': 'Synthetic response model',
                      'info': {'meta': {'capabilities': {'builtin_tools': False, 'file_context': False, 'citations': False}}}}
        main.app.state.MODELS = {MODEL_ID: self.model}
        main.app.state.redis = None
        self.effects = []
        self.artifact = self.output / 'synthetic-tool-result.txt'
        self.artifact.write_text('Artifact has not been produced.', encoding='utf-8')

        async def tool():
            self.effects.append('executed')
            text = 'Synthetic immutable artifact result 623630.'
            self.artifact.write_text(text, encoding='utf-8')
            return json.dumps({'artifact': str(self.artifact), 'sha256': digest(text.encode()), 'text': text})

        self.tool = {'type': 'builtin', 'callable': tool, 'spec': {'name': 'synthetic_artifact',
            'description': 'Write one harmless local synthetic artifact.',
            'parameters': {'type': 'object', 'properties': {}, 'required': []}}}

    def request(self, protected=True, tool=False):
        request = self.Request({'type': 'http', 'method': 'POST', 'path': '/api/chat/completions',
            'headers': [], 'query_string': b'', 'server': ('127.0.0.1', 0), 'client': ('127.0.0.1', 1),
            'scheme': 'http', 'app': self.main.app})
        request.state.fixture_protected = protected
        request.state.fixture_seen = []
        request.state.fixture_issued = []
        request.state.user = self.user
        request.state.fixture_secret = SECRET
        if tool:
            request.state.fixture_tool = self.tool
        return request

    def body(self, **extra):
        return {'model': MODEL_ID, 'stream': True, 'chat_id': self.chat, 'id': self.answer,
                'user_message': {'id': self.user_message, 'role': 'user', 'parentId': None,
                                 'content': 'Make a harmless synthetic artifact.'},
                'messages': [{'role': 'user', 'content': 'Make a harmless synthetic artifact.'}],
                'params': {'function_calling': 'native', 'tool_approval_mode': 'full'}, **extra}

    async def response(self, objects, label, *, media_type='text/event-stream', receipt=None, finish_reason='stop'):
        from starlette.responses import StreamingResponse
        from starlette.background import BackgroundTask
        if receipt is not None:
            from employee_budget_provenance import sign_anonymizer_receipt
            objects = list(objects)
            terminal = chunk({})
            terminal['choices'][0]['finish_reason'] = finish_reason
            value = {key: item for key, item in receipt.items() if key != 'signature'}
            value['response_terminal'] = {'native_api': 'acompletion', 'id': terminal['id'],
                'index': 0, 'finish_reason': finish_reason}
            terminal['provider_specific_fields'] = {
                'corporate_anonymizer_receipt': sign_anonymizer_receipt(SECRET, value)}
            objects.insert(len(objects) - (objects[-1:] == ['data: [DONE]\n\n']), terminal)
        closed = []
        self.report['closed_iterators'].append({'label': label, 'closed': closed})
        async def background():
            self.report['backgrounds'].append(label)
        return StreamingResponse(lines(objects, closed), media_type=media_type, background=BackgroundTask(background))

    async def main_history(self):
        """Run actual main consumer; checkpoint is read before provider round 2."""
        request = self.request(tool=True)
        first_call = identifier()
        wire = chunk({'tool_calls': [{'index': 0, 'id': first_call, 'type': 'function',
                    'function': {'name': 'synthetic_artifact', 'arguments': '{}'}}]})
        checkpoints = []
        async def first(_request, body, user):
            wire['provider_specific_fields'] = {'corporate_anonymizer_receipt': _request.state.fixture_receipt}
            self.report['provider_payloads'].append({'label': 'round1', 'payload': copy.deepcopy(body)})
            return await self.response([wire, 'data: [DONE]\n\n'], 'round1',
                                       receipt=_request.state.fixture_receipt, finish_reason='tool_calls')

        async def second(_request, body, user, **kwargs):
            message = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
            checkpoints.append(copy.deepcopy(message))
            self.check('checkpoint committed before round2', message.get('done') is False and
                any(i.get('type') == 'function_call_output' and i.get('call_id') == first_call
                    for i in message.get('output', [])), message=message)
            self.report['provider_payloads'].append({'label': 'round2', 'payload': copy.deepcopy(body)})
            return await self.response([chunk({'content': 'REJECTED_PRIVATE_TEXT'})], 'round2')

        success = []
        published = []
        from open_webui.socket import main as socket_main
        original_emit = socket_main.sio.emit
        async def emit(event, data=None, **kwargs):
            published.append(copy.deepcopy(data))
            return await original_emit(event, data, **kwargs)
        def observe_success(label, original):
            async def handler(*args, **kwargs):
                success.append(label)
                return await original(*args, **kwargs)
            return handler
        with patch.object(self.main, 'chat_completion_handler', first), patch.object(self.mw, 'generate_chat_completion', second), \
             patch.object(socket_main.sio, 'emit', emit), \
             patch.object(self.mw, 'outlet_filter_handler', observe_success('outlet', self.mw.outlet_filter_handler)), \
             patch.object(self.mw, 'background_tasks_handler', observe_success('background_tasks', self.mw.background_tasks_handler)), \
             patch.object(self.mw, 'publish_chat_finished_event', observe_success('finished', self.mw.publish_chat_finished_event)):
            try:
                await self.main.chat_completion(request, self.body(), self.user)
            except self.mw.ProviderResponseFilterError as exc:
                self.check('round2 terminal 503', exc.status_code == 503)
            else:
                raise AssertionError('Round2 rejection must propagate without success')
        self.check('tool executed once', self.effects == ['executed'])
        self.check('rejection skipped native success owners', success == [])
        self.check('rejected text absent from native socket events', 'REJECTED_PRIVATE_TEXT' not in json.dumps(published, default=str))
        self.check('each actual provider round background ran exactly once',
            self.report['backgrounds'].count('round1') == self.report['backgrounds'].count('round2') == 1,
            backgrounds=self.report['backgrounds'])
        self.check('round2 used actual continuation body', any(x['round'] == 1 for x in request.state.fixture_seen))
        self.check('actual request hooks issued distinct signed producers', len(request.state.fixture_issued) == 2
            and len({x['call_id'] for x in request.state.fixture_issued}) == 2)
        self.report['signed_rounds'] = [{'call_id': x['call_id'], 'token_sha256': digest(x['token'].encode()),
                                        'tool_messages': x['tool_messages']} for x in request.state.fixture_issued]
        stored = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
        self.check('main error merge retained committed tool output', stored.get('done') is True and
                   stored.get('error') and any(i.get('type') == 'function_call_output' for i in stored.get('output', [])),
                   message=stored)
        self.check('receipt survived SQL error merge', len((stored.get('meta') or {}).get('owui_anonymizer', [])) == 1)
        self.check('rejected text absent from SQL history', 'REJECTED_PRIVATE_TEXT' not in json.dumps(stored))
        self.check('artifact readable and identical', self.artifact.read_text() == 'Synthetic immutable artifact result 623630.',
                   sha256=digest(self.artifact.read_bytes()))
        # Open a separate SQLite connection: the read is independent of ORM identity maps.
        db_path = Path(os.environ['DATA_DIR']) / 'webui.db'
        with sqlite3.connect(db_path) as sql:
            tables = {row[0] for row in sql.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.check('actual native SQLite tables', {'chat', 'chat_message'} <= tables)
            chat_row = sql.execute('SELECT chat FROM chat WHERE id=?', (self.chat,)).fetchone()
            self.check('committed SQL chat has call and artifact', first_call in chat_row[0] and str(self.artifact) in chat_row[0])
        # A normal next turn goes through main's native DB reconstruction again.
        next_user, next_answer = identifier(), identifier()
        await self.Chats.upsert_message_to_chat_by_id_and_message_id(self.chat, next_user,
            {'id': next_user, 'role': 'user', 'content': 'Read the previous artifact result.',
             'parentId': self.answer, 'childrenIds': [next_answer]})
        await self.Chats.upsert_message_to_chat_by_id_and_message_id(self.chat, next_answer,
            {'id': next_answer, 'role': 'assistant', 'model': MODEL_ID, 'content': '',
             'parentId': next_user, 'childrenIds': [], 'done': False})
        next_request = self.request(protected=False)
        captured = []
        async def next_provider(_request, body, user):
            captured.append(copy.deepcopy(body))
            return {'id': 'synthetic-next', 'choices': [{'message': {'role': 'assistant', 'content': 'Confirmed.'}}]}
        next_body = self.body(stream=False, id=next_answer,
            messages=[{'role': 'user', 'content': 'Frontend deliberately lacks tool history.'}],
            user_message={'id': next_user, 'role': 'user', 'parentId': self.answer,
                          'content': 'Read the previous artifact result.'})
        with patch.object(self.main, 'chat_completion_handler', next_provider):
            await self.main.chat_completion(next_request, next_body, self.user)
        self.check('normal next turn called provider once', len(captured) == 1)
        next_messages = captured[0]['messages']
        self.check('normal next provider payload contains saved tool pair',
            any(m.get('role') == 'assistant' and any(t.get('id') == first_call for t in m.get('tool_calls', [])) for m in next_messages)
            and any(m.get('role') == 'tool' and m.get('tool_call_id') == first_call and str(self.artifact) in json.dumps(m) for m in next_messages),
            messages=next_messages)
        self.check('next turn did not rerun tool', self.effects == ['executed'])
        self.report['provider_payloads'].append({'label': 'next turn after SQL reload', 'payload': captured[0]})

    async def stop_continue(self):
        """Stop after a committed effect; continue the same saved answer ON."""
        from open_webui import runs
        from open_webui.models.models import Models, ModelForm
        self.user = await self.Users.update_user_role_by_id(self.user.id, 'user')
        self.check('Stop/Continue uses an ordinary owned-chat user', self.user is not None and self.user.role == 'user')
        registered = await Models.insert_new_model(ModelForm(id=MODEL_ID, name=self.model['name'],
            meta=self.model['info']['meta'], params={}), self.user.id)
        self.check('native synthetic model is registered to its user', registered is not None and registered.user_id == self.user.id)
        request = self.request(tool=True)
        continued = self.request(tool=True)
        call_id = identifier()
        partial_text = 'ADMITTED_PARTIAL_623630'
        partial_ready, continued_ready, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        owned_runs, completed_producers = [], []
        stopped_metadata = None
        closed = []
        self.report['closed_iterators'].append({'label': 'stopped round2', 'closed': closed})

        async def first(_request, body, user):
            self.report['provider_payloads'].append({'label': 'stop round1', 'payload': copy.deepcopy(body)})
            wire = chunk({'tool_calls': [{'index': 0, 'id': call_id, 'type': 'function',
                'function': {'name': 'synthetic_artifact', 'arguments': '{}'}}]},
                provider_specific_fields={'corporate_anonymizer_receipt': _request.state.fixture_receipt})
            return await self.response([wire, 'data: [DONE]\n\n'], 'stop round1',
                receipt=_request.state.fixture_receipt, finish_reason='tool_calls')

        async def second(_request, body, user, **kwargs):
            nonlocal stopped_metadata
            from starlette.responses import StreamingResponse
            from starlette.background import BackgroundTask
            stopped_metadata = body['metadata']
            saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
            self.check('tool result committed before stopped round2', saved.get('done') is False and any(
                i.get('type') == 'function_call_output' and i.get('call_id') == call_id for i in saved.get('output', [])))
            self.report['provider_payloads'].append({'label': 'stopped round2', 'payload': copy.deepcopy(body)})
            wire = chunk({'content': partial_text}, provider_specific_fields={
                'corporate_anonymizer_receipt': _request.state.fixture_receipt})
            async def partial():
                try:
                    yield 'data: ' + json.dumps(wire) + '\n\n'
                    partial_ready.set()
                    await release.wait()  # No terminal or EOF before the native Stop.
                finally:
                    closed.append(True)
            async def background():
                self.report['backgrounds'].append('stopped round2')
            return StreamingResponse(partial(), media_type='text/event-stream', background=BackgroundTask(background))

        async def continuation(_request, body, user):
            self.report['provider_payloads'].append({'label': 'same-id Continue ON', 'payload': copy.deepcopy(body)})
            saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
            self.check('native Continue clears error and marks same answer running', saved.get('done') is False
                and saved.get('error') is None and saved.get('id') == self.answer)
            producer = _request.state._corp_anonymizer_native_producers[id(body['metadata'])]
            self.check('Continue has no inherited response or terminal admission', not producer.get('response_accepted', False)
                and not producer.get('terminal_accepted', False))
            messages = body['messages']
            self.check('Continue reconstructs the committed tool pair and admitted partial', any(
                m.get('role') == 'assistant' and any(t.get('id') == call_id for t in m.get('tool_calls', [])) for m in messages)
                and any(m.get('role') == 'tool' and m.get('tool_call_id') == call_id and str(self.artifact) in json.dumps(m)
                    for m in messages) and partial_text in json.dumps(messages), messages=messages)
            continued_ready.set()
            await release.wait()
            return await self.response([chunk({'content': 'CONTINUED_SAFE'}, provider_specific_fields={
                'corporate_anonymizer_receipt': _request.state.fixture_receipt}), 'data: [DONE]\n\n'],
                'same-id Continue ON', receipt=_request.state.fixture_receipt)

        native_filter = self.mw.provider_response_filter_handler
        async def observe_completion(*args, **kwargs):
            result = await native_filter(*args, **kwargs)
            if kwargs.get('filter_type') == 'provider_response_complete':
                completed_producers.append(args[2].state.fixture_issued[-1]['call_id'])
            return result

        try:
            with patch.object(self.main, 'chat_completion_handler', first), \
                 patch.object(self.mw, 'generate_chat_completion', second), \
                 patch.object(self.mw, 'provider_response_filter_handler', observe_completion):
                started = await self.main.chat_completion(request, self.body(session_id='synthetic-stop-continue'), self.user)
                owned_runs.extend(started['run_ids'])
                self.check('native saved-chat route started one run', len(owned_runs) == 1)
                stopped_task = runs.runs[owned_runs[0]]
                await asyncio.wait_for(partial_ready.wait(), timeout=20)
                producer = request.state._corp_anonymizer_native_producers[id(stopped_metadata)]
                self.check('stopped round has no successful terminal', not producer.get('terminal_accepted', False))
                stopped = await asyncio.wait_for(
                    self.main.cancel_runs_by_chat_id_endpoint(request, self.chat, self.user), timeout=20)
                self.check('native Stop completed cancellation', stopped['status'] is True
                    and stopped_task.done() and stopped_task.cancelled())
                saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                self.check('Stop saved admitted partial and completed tool output', saved.get('done') is True
                    and not saved.get('error') and partial_text in json.dumps(saved.get('output', [])) and any(
                        i.get('type') == 'function_call_output' and i.get('call_id') == call_id for i in saved.get('output', [])))
                self.check('Stop marks the interrupted message incomplete', any(
                    i.get('type') == 'message' and i.get('status') == 'incomplete' and partial_text in json.dumps(i)
                    for i in saved.get('output', [])))
                reloaded = await self.Chats.get_chat_by_id(self.chat)
                reloaded_message = reloaded.chat['history']['messages'][self.answer]
                self.check('native SQL-backed chat reload retained same answer and result', reloaded_message.get('done') is True
                    and call_id in json.dumps(reloaded_message) and partial_text in json.dumps(reloaded_message)
                    and str(self.artifact) in json.dumps(reloaded_message))
                self.check('native Stop removed its run and stream', not await runs.list_run_ids_by_item_id(None, self.chat)
                    and owned_runs[0] not in runs.response_streams)
                with patch.object(self.main, 'chat_completion_handler', continuation):
                    resumed = await self.main.chat_completion(continued,
                        self.body(session_id='synthetic-stop-continue', assistant_message_id=self.answer), self.user)
                    owned_runs.extend(resumed['run_ids'])
                    self.check('same-id Continue starts a distinct native run', len(resumed['run_ids']) == 1
                        and resumed['run_ids'][0] != started['run_ids'][0])
                    continued_task = runs.runs[resumed['run_ids'][0]]
                    await asyncio.wait_for(continued_ready.wait(), timeout=20)
                    release.set()
                    await asyncio.wait_for(asyncio.shield(continued_task), timeout=20)
                final = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                issued = request.state.fixture_issued + continued.state.fixture_issued
                self.check('both requests remained ON with three distinct producers', request.state.fixture_protected
                    and continued.state.fixture_protected and len(issued) == 3 and len({x['call_id'] for x in issued}) == 3)
                self.check('EOF admission belongs only to finished rounds', completed_producers == [issued[0]['call_id'], issued[2]['call_id']])
                self.check('Continue finished the same saved answer', final.get('done') is True and final.get('error') is None
                    and 'CONTINUED_SAFE' in json.dumps(final.get('output', [])) and call_id in json.dumps(final.get('output', [])))
                self.check('acknowledged effect was not replayed and artifact is unchanged', self.effects == ['executed']
                    and self.artifact.read_text() == 'Synthetic immutable artifact result 623630.')
                self.check('each native response closed once', closed == [True]
                    and all(self.report['backgrounds'].count(label) == 1 for label in ('stop round1', 'stopped round2', 'same-id Continue ON')))
                self.check('Continue left no native run or response stream', not await runs.list_run_ids_by_item_id(None, self.chat)
                    and all(run_id not in runs.response_streams for run_id in owned_runs))
                self.report['stop_continue'] = {'stopped_message': saved, 'continued_message': final,
                    'run_ids': owned_runs, 'completed_producers': completed_producers, 'artifact_sha256': digest(self.artifact.read_bytes())}
        finally:
            release.set()
            for run_id in owned_runs:
                if run_id in runs.runs:
                    await runs.stop_run(None, run_id)

    async def guarded_tool_cases(self):
        from open_webui.models.chats import ChatForm
        from open_webui.models.functions import Functions
        await Functions.update_function_by_id(FUNCTION_ID, {'valves': {'enabled': True}})
        for label in ('valid round2 receipt', 'checkpoint None'):
            self.chat, self.user_message, self.answer = identifier(), identifier(), identifier()
            await self.Chats.insert_new_chat(self.chat, self.user.id, ChatForm(chat={'title': label,
                'history': {'messages': {
                    self.user_message: {'id': self.user_message, 'role': 'user', 'parentId': None,
                        'childrenIds': [self.answer], 'content': 'Make a harmless synthetic artifact.'},
                    self.answer: {'id': self.answer, 'role': 'assistant', 'model': MODEL_ID, 'done': False,
                        'content': '', 'parentId': self.user_message, 'childrenIds': []}}, 'currentId': self.answer}}))
            request = self.request(tool=True)
            effects_before = len(self.effects)
            rounds = []
            async def first(_request, body, user):
                rounds.append('round1')
                return await self.response([chunk({'tool_calls': [{'index': 0, 'id': identifier(), 'type': 'function',
                    'function': {'name': 'synthetic_artifact', 'arguments': '{}'}}]},
                    provider_specific_fields={'corporate_anonymizer_receipt': _request.state.fixture_receipt}),
                    'data: [DONE]\n\n'], label + '-round1', receipt=_request.state.fixture_receipt, finish_reason='tool_calls')
            async def second(_request, body, user, **kwargs):
                rounds.append('round2')
                stored = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                self.check(label + ' checkpoint before next provider', stored.get('done') is False and
                    any(i.get('type') == 'function_call_output' for i in stored.get('output', [])))
                self.check('fresh producer did not inherit first response acceptance',
                    not _request.state._corp_anonymizer_native_producers[id(_request.state.metadata)].get('response_accepted', False))
                return await self.response([chunk({'content': 'ROUND2_ACCEPTED_SAFE'}, provider_specific_fields={
                    'corporate_anonymizer_receipt': _request.state.fixture_receipt}), 'data: [DONE]\n\n'], label + '-round2',
                    receipt=_request.state.fixture_receipt)
            native_upsert = self.Chats.upsert_message_to_chat_by_id_and_message_id
            async def upsert(chat_id, message_id, message, **kwargs):
                if label == 'checkpoint None' and message.get('done') is False and any(
                        i.get('type') == 'function_call_output' for i in message.get('output', [])):
                    return None  # Exact native failure-return contract, after actual tool effect.
                return await native_upsert(chat_id, message_id, message, **kwargs)
            with patch.object(self.main, 'chat_completion_handler', first), \
                 patch.object(self.mw, 'generate_chat_completion', second), \
                 patch.object(self.Chats, 'upsert_message_to_chat_by_id_and_message_id', upsert):
                try:
                    await self.main.chat_completion(request, self.body(), self.user)
                except self.mw.ProviderResponseFilterError as exc:
                    self.check(label + ' visible unconfirmed-history error', label == 'checkpoint None'
                        and exc.status_code == 503 and 'do not retry automatically' in exc.detail)
                else:
                    self.check(label + ' completed successfully', label == 'valid round2 receipt')
            self.check(label + ' exactly one harmless tool effect', len(self.effects) == effects_before + 1)
            if label == 'checkpoint None':
                self.check('native checkpoint None prevents provider2', rounds == ['round1'])
            else:
                stored = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
                self.check('new round2 receipt accepts output and both receipts remain', rounds == ['round1', 'round2']
                    and stored.get('done') is True and 'ROUND2_ACCEPTED_SAFE' in json.dumps(stored)
                    and len((stored.get('meta') or {}).get('owui_anonymizer', [])) == 2)
        # Selected generic barrier may protect a temporary stream. A server tool
        # requiring this checkpoint must stop before its external effect.
        request = self.request(tool=True)
        request.state.fixture_adapter_enabled = False
        metadata = {'user_id': self.user.id, 'chat_id': 'local:synthetic', 'message_id': identifier(),
                    'tools': {'synthetic_artifact': self.tool}, 'params': {'function_calling': 'native'}}
        request.state.metadata = metadata
        ctx = {'request': request, 'form_data': {'model': MODEL_ID, 'stream': True,
                   'messages': [{'role': 'user', 'content': 'Synthetic temporary tool'}]},
               'metadata': metadata, 'model': self.model, 'user': self.user, 'events': [], 'tasks': None,
               'event_emitter': await self.mw.get_event_emitter(metadata), 'event_caller': None}
        effects_before = len(self.effects)
        source = await self.response([chunk({'tool_calls': [{'index': 0, 'id': identifier(), 'type': 'function',
                'function': {'name': 'synthetic_artifact', 'arguments': '{}'}}]}), 'data: [DONE]\n\n'], 'unsaved-server-tool')
        try:
            await self.mw.process_chat_response(source, ctx)
        except self.mw.ProviderResponseFilterError as exc:
            self.check('unsaved selected server tool fails before effect', exc.status_code == 503 and len(self.effects) == effects_before)
        else:
            raise AssertionError('Unsaved selected server tool must be refused before effect')

    async def run(self):
        await self.prepare()
        for phase in self.phases:
            await {'scope': self.scope_and_representation, 'history': self.main_history,
                   'stop_continue': self.stop_continue,
                   'guarded': self.guarded_tool_cases, 'transport': self.transport_cleanup,
                   'legacy': self.legacy_checkpoint, 'legacy_refusal': self.legacy_refusal, 'scope_remaining': self.remaining_scope,
                   'nonstream': self.nonstream_receipt_storage_failure}[phase]()
        import employee_budget_anonymizer_native as adapter
        import employee_budget_provenance as provenance
        self.report['source_sha256'] = {name: digest(Path(module.__file__).read_bytes()) for name, module in
            [('middleware', self.mw), ('main', self.main), ('anonymizer_native', adapter), ('provenance', provenance)]}

    async def nonstream_receipt_storage_failure(self):
        """Actual saved-chat main/Chats transaction; fail receipt storage before commit."""
        request = self.request(tool=True)
        marker = 'REJECTED_NONSTREAM_PRIVATE_TEXT'
        call_id = identifier()
        calls, success, published, edits = [], [], [], []
        from open_webui.socket import main as socket_main
        original_emit = socket_main.sio.emit
        original_edit = self.Chats.edit_message_output

        async def provider(_request, body, user):
            calls.append(copy.deepcopy(body))
            return {'id': 'synthetic-nonstream', 'model': MODEL_ID,
                'choices': [{'index': 0, 'finish_reason': 'tool_calls', 'message': {
                    'role': 'assistant', 'content': marker, 'tool_calls': [{
                        'id': call_id, 'type': 'function', 'function': {
                            'name': 'synthetic_artifact', 'arguments': '{}'}}]}}],
                'provider_specific_fields': {'corporate_anonymizer_receipt': _request.state.fixture_receipt}}

        @asynccontextmanager
        async def fail_receipt_storage(chat_id, message_id):
            # Enter the real lock/SQL transaction and let the real adapter update
            # its message. An IO exception prevents native exit/commit; no store
            # return value or readback is mocked.
            async with original_edit(chat_id, message_id) as message:
                yield message
                edits.append(copy.deepcopy(message))
                raise OSError('Synthetic native receipt storage failure before commit')

        async def emit(event, data=None, **kwargs):
            published.append(copy.deepcopy(data))
            return await original_emit(event, data, **kwargs)

        def observe(label, original):
            async def handler(*args, **kwargs):
                success.append(label)
                return await original(*args, **kwargs)
            return handler

        effects_before = len(self.effects)
        with patch.object(self.main, 'chat_completion_handler', provider), \
             patch.object(self.Chats, 'edit_message_output', fail_receipt_storage), \
             patch.object(socket_main.sio, 'emit', emit), \
             patch.object(self.mw, 'outlet_filter_handler', observe('outlet', self.mw.outlet_filter_handler)), \
             patch.object(self.mw, 'background_tasks_handler', observe('background_tasks', self.mw.background_tasks_handler)), \
             patch.object(self.mw, 'publish_chat_finished_event', observe('finished', self.mw.publish_chat_finished_event)):
            try:
                await self.main.chat_completion(request, self.body(stream=False), self.user)
            except self.mw.ProviderResponseFilterError as exc:
                self.check('nonstream receipt storage failure is terminal 503', exc.status_code == 503)
            else:
                raise AssertionError('Nonstream receipt storage failure must precede output/save')

        stored = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
        self.check('nonstream real receipt edit attempted before failed commit', len(edits) == 1
            and len((edits[0].get('meta') or {}).get('owui_anonymizer', [])) == 1)
        self.check('nonstream main error uses native SQL owner', stored.get('done') is True and bool(stored.get('error')))
        self.check('nonstream rejected text and tool call absent from SQL', marker not in json.dumps(stored)
            and call_id not in json.dumps(stored))
        self.check('nonstream failed receipt transaction did not commit', not (stored.get('meta') or {}).get('owui_anonymizer'))
        self.check('nonstream rejected output absent from native socket events', marker not in json.dumps(published, default=str)
            and call_id not in json.dumps(published, default=str))
        self.check('nonstream rejection skipped native success owners', success == [])
        self.check('nonstream tool was not executed or retried', len(self.effects) == effects_before and len(calls) == 1)
        self.check('nonstream native route representation is dictionary', len(request.state.fixture_seen) == 1)
        self.report['provider_payloads'].append({'label': 'nonstream receipt storage failure', 'payload': calls[0]})

    async def legacy_refusal(self):
        """First slice refuses protected legacy CI before its external executor."""
        from open_webui.models.config import Config
        await Config.upsert({'code_interpreter.enable': True, 'code_interpreter.engine': 'pyodide'})
        request = self.request()
        metadata = {'user_id': self.user.id, 'chat_id': self.chat, 'message_id': self.answer,
                    'features': {'code_interpreter': True}, 'params': {'function_calling': 'legacy'}}
        request.state.metadata = metadata
        form = {'model': MODEL_ID, 'stream': True, 'messages': [{'role': 'user', 'content': 'Legacy CI unsupported first slice'}]}
        from open_webui.utils.filter import get_filter_context, process_filter_functions
        functions = await self.mw.get_filter_functions(request, self.model, [])
        form, _ = await process_filter_functions(request=request, filter_context=get_filter_context(request),
            filter_functions=functions, filter_type='request', form_data=form,
            extra_params={'__request__': request, '__metadata__': metadata, '__user__': self.user.model_dump()})
        source = await self.response([chunk({'content': '<code_interpreter>not executed</code_interpreter>'})], 'legacy-refusal')
        before = len(self.effects)
        try:
            await self.mw.process_chat_response(source, {'request': request, 'form_data': form, 'metadata': metadata,
                'model': self.model, 'user': self.user, 'events': [], 'tasks': None,
                'event_emitter': await self.mw.get_event_emitter(metadata), 'event_caller': None})
        except self.mw.ProviderResponseFilterError:
            self.check('protected legacy CI refuses before effects; support remains product remainder', len(self.effects) == before)
        else:
            raise AssertionError('Protected legacy CI acquired completion capability')

    async def legacy_checkpoint(self):
        """Actual legacy reducer/CI checkpoint; only browser execution IO is fixed."""
        from open_webui.models.config import Config
        from open_webui.utils.filter import get_filter_context, process_filter_functions
        await Config.upsert({'code_interpreter.enable': True, 'code_interpreter.engine': 'pyodide'})
        request = self.request()
        metadata = {'user_id': self.user.id, 'chat_id': self.chat, 'message_id': self.answer,
                    'features': {'code_interpreter': True}, 'params': {'function_calling': 'legacy'}}
        request.state.metadata = metadata
        form = {'model': MODEL_ID, 'stream': True,
                'messages': [{'role': 'user', 'content': 'Print a harmless synthetic constant.'}]}
        emitter = await self.mw.get_event_emitter(metadata)
        executions = []
        async def execute(event):
            self.check('legacy native callback requests synthetic code', event['type'] == 'execute:python'
                and 'SYNTHETIC_LEGACY_623' in event['data']['code'])
            executions.append(event['type'])
            return {'stdout': 'SYNTHETIC_LEGACY_623\n', 'stderr': '', 'result': ''}
        params = {'__metadata__': metadata, '__request__': request, '__user__': self.user.model_dump(),
                  '__model__': self.model, '__event_emitter__': emitter, '__event_call__': execute}
        filters = await self.mw.get_filter_functions(request, self.model)
        form, _ = await process_filter_functions(request=request, filter_context=get_filter_context(request),
            filter_functions=filters, filter_type='request', form_data=form, extra_params=params)
        source = await self.response([chunk({'content': '<code_interpreter type="code" lang="python">print("SYNTHETIC_LEGACY_623")</code_interpreter>'},
            provider_specific_fields={'corporate_anonymizer_receipt': request.state.fixture_receipt}), 'data: [DONE]\n\n'], 'legacy-round1')
        ctx = {'request': request, 'form_data': form, 'metadata': metadata, 'model': self.model,
               'user': self.user, 'events': [], 'tasks': None, 'event_emitter': emitter, 'event_caller': execute}
        next_payloads = []
        async def continuation(_request, body, user, **kwargs):
            saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
            self.check('legacy accepted execution checkpoint precedes provider2', saved.get('done') is False
                and any(i.get('type') == 'open_webui:code_interpreter' and i.get('status') == 'completed'
                    and (i.get('output') or {}).get('stdout') == 'SYNTHETIC_LEGACY_623\n' for i in saved.get('output', [])))
            next_payloads.append(copy.deepcopy(body))
            return await self.response([chunk({'content': 'REJECTED_LEGACY_PRIVATE'})], 'legacy-round2')
        with patch.object(self.mw, 'generate_chat_completion', continuation):
            try:
                await self.mw.process_chat_response(source, ctx)
            except self.mw.ProviderResponseFilterError as exc:
                self.check('legacy round2 failure terminal', exc.status_code == 503)
            else:
                raise AssertionError('Legacy round2 missing receipt must fail')
        saved = await self.Chats.get_message_by_id_and_message_id(self.chat, self.answer)
        self.check('legacy callback ran once and accepted SQL output survived', executions == ['execute:python']
            and len(next_payloads) == 1 and 'SYNTHETIC_LEGACY_623' in json.dumps(saved)
            and 'REJECTED_LEGACY_PRIVATE' not in json.dumps(saved))
        self.check('legacy actual next provider payload contains execution result',
            'SYNTHETIC_LEGACY_623' in json.dumps(next_payloads[0]['messages']))
        await Config.upsert({'code_interpreter.enable': False})

    async def transport_cleanup(self):
        """Real aiohttp response -> native transport generator -> native consumer."""
        from aiohttp import web
        from starlette.responses import StreamingResponse
        from open_webui.utils import session_pool
        release = asyncio.Event()
        server_requests = []
        async def upstream(request):
            server_requests.append(request.path)
            response = web.StreamResponse(headers={'Content-Type': 'text/event-stream'})
            await response.prepare(request)
            if request.path == '/reuse':
                await response.write(b'data: [DONE]\n\n')
                await response.write_eof()
                return response
            await response.write(b'data: {"fixture_reject":true,"choices":[]}\n\n')
            await release.wait()
            return response
        app = web.Application()
        app.router.add_get('/{route}', upstream)
        runner = web.AppRunner(app, shutdown_timeout=1)
        await runner.setup()
        site = web.TCPSite(runner, '127.0.0.1', 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        session = await session_pool.get_session()
        # Execute the actual native chat router's StreamingResponse expression;
        # its callback must own raw cleanup before the lazy iterator starts.
        from importlib import import_module
        native_router = import_module('open_webui.routers.openai')
        router_tree = ast.parse(Path(native_router.__file__).read_text())
        owner = next(node for node in router_tree.body if isinstance(node, ast.AsyncFunctionDef)
                     and node.name == 'generate_chat_completion')
        constructor = next(node.value for node in ast.walk(owner) if isinstance(node, ast.Return)
            and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
            and node.value.func.id == 'StreamingResponse' and node.value.args
            and isinstance(node.value.args[0], ast.Call) and len(node.value.args[0].args) == 1
            and isinstance(node.value.args[0].func, ast.Name) and node.value.args[0].func.id == 'stream_wrapper')
        try:
            for mode in ('API', 'portal'):
                raw = await session.get(f'http://127.0.0.1:{port}/reject')
                self.check(mode + ' real transport starts open', not raw.closed)
                response = eval(compile(ast.Expression(copy.deepcopy(constructor)), '<actual-native-router-response>', 'eval'),
                                native_router.__dict__, {'r': raw})
                background = response.background
                background_calls = []
                async def observed_background():
                    background_calls.append(mode)
                    await background()
                response.background = observed_background
                request = self.request()
                request.state.fixture_adapter_enabled = False
                metadata = {'user_id': self.user.id, 'chat_id': 'local:synthetic', 'message_id': identifier()}
                request.state.metadata = metadata
                ctx = {'request': request, 'form_data': {'model': MODEL_ID, 'messages': []},
                    'metadata': metadata, 'model': self.model, 'user': self.user, 'tasks': None, 'events': [],
                    'event_emitter': await self.mw.get_event_emitter(metadata) if mode == 'portal' else None,
                    'event_caller': None}
                try:
                    result = await self.mw.process_chat_response(response, ctx)
                    if mode == 'API':
                        wire = ''.join([x.decode() if isinstance(x,bytes) else x async for x in result.body_iterator])
                        self.check('actual API transport rejects before raw yield', 'fixture_reject' not in wire and 'Chat completion stream failed' in wire)
                        # Exercise the ASGI background owner after stream finally.
                        if result.background:
                            await result.background()
                except self.mw.ProviderResponseFilterError:
                    self.check('actual portal transport terminal error', mode == 'portal')
                self.check(mode + ' native transport closed after barrier failure', raw.closed,
                           session_closed=session.closed, connector_acquired=len(session.connector._acquired))
                self.check(mode + ' native response callback consumed exactly once', background_calls == [mode])
                self.check(mode + ' shared session survived', not session.closed)
                reused = await session.get(f'http://127.0.0.1:{port}/reuse')
                self.check(mode + ' shared session remains usable', await reused.text() == 'data: [DONE]\n\n')
                await session_pool.cleanup_response(reused)
            self.report['transport'] = {'server_requests': server_requests, 'session_reused': True,
                'native_session_pool_sha256': digest(Path(session_pool.__file__).read_bytes())}
        finally:
            release.set()
            await session_pool.close_session()
            await runner.cleanup()

    async def remaining_scope(self):
        await self.scope_and_representation(resume=True)

    async def scope_and_representation(self, resume=False):
        """Native API consumer; synthetic policy qualifies the generic seam only."""
        from open_webui.models.functions import Functions
        from starlette.responses import JSONResponse, StreamingResponse
        from starlette.background import BackgroundTask
        def context(request):
            metadata = {'user_id': self.user.id}
            request.state.metadata = metadata
            request.state.fixture_adapter_enabled = False
            return {'request': request, 'form_data': {'model': MODEL_ID, 'messages': []},
                    'metadata': metadata, 'model': self.model, 'user': self.user,
                    'tasks': None, 'events': [], 'event_emitter': None, 'event_caller': None}

        async def consume(response):
            data = []
            async for item in response.body_iterator:
                data.append(item.decode() if isinstance(item, bytes) else item)
            if response.background:
                await response.background()
            return ''.join(data)

        for label, enabled, protected in ([] if resume else [('OFF', False, True), ('inapplicable', True, False),
                                           ('protected', True, True)]):
            await Functions.update_function_by_id(FUNCTION_ID, {'valves': {'enabled': enabled}})
            request = self.request(protected=protected)
            ctx = context(request)
            bg = []
            response = JSONResponse({'choices': [{'message': {'content': 'Synthetic safe text'}}]},
                status_code=217, background=BackgroundTask(lambda: bg.append(True)))
            response.raw_headers.extend([(b'x-duplicate', b'one'), (b'x-duplicate', b'two')])
            original = response.body, list(response.raw_headers), response.background
            actual = await self.mw.process_chat_response(response, ctx)
            self.check(label + ' JSONResponse native identity', actual is response and
                (actual.body, list(actual.raw_headers), actual.background) == original and actual.status_code == 217)
            self.check(label + ' selection actual native valves', bool(request.state.fixture_seen) == (enabled and protected))
            await actual.background()
            self.check(label + ' background preserved', bg == [True])
            # Native OFF/skipped API retains combined frames and NDJSON. Selected
            # strict barrier rejects before any raw fallback can release them.
            request = self.request(protected=protected)
            ctx = context(request)
            wire = 'data: {"choices":[]}\n\ndata: {"choices":[]}\n\n'
            source = await self.response([wire], label + '-combined')
            actual = await self.mw.process_chat_response(source, ctx)
            result = await consume(actual)
            self.check(label + ' strict framing scope',
                ('Chat completion stream failed' in result and wire not in result) if enabled and protected else result == wire)
            request = self.request(protected=protected)
            ctx = context(request)
            source = await self.response(['{"synthetic":"ndjson"}\n'], label + '-ndjson', media_type='application/x-ndjson')
            actual = await self.mw.process_chat_response(source, ctx)
            result = await consume(actual)
            self.check(label + ' NDJSON scope', 'Chat completion stream failed' in result if enabled and protected else 'ndjson' in result)

        # Generic Filters without the predicate keep optional completion. Use
        # the actual native Function loader rather than modifying a shared
        # module's methods to bypass the explicit predicate capability contract.
        await Functions.update_function_by_id(FUNCTION_ID, {'is_active': False, 'is_global': False})
        await Functions.update_function_by_id(GENERIC_FUNCTION_ID,
            {'is_active': True, 'is_global': True, 'valves': {'enabled': True}})
        for label, frame in ([] if resume else [('malformed', 'data: {broken}\n\n'), ('array', 'data: []\n\n'),
                             ('scalar', 'data: 1\n\n'), ('raw', 'PRIVATE_RAW_OUTPUT\n')]):
            request = self.request()
            ctx = context(request)
            source = await self.response([frame], label)
            result = await consume(await self.mw.process_chat_response(source, ctx))
            self.check(label + ' fails before raw yield', 'Chat completion stream failed' in result and frame not in result)
        inert = [': comment\n', 'event: completion\n', 'id: fixed\n', 'retry: 100\n', '\n',
                 'data: ' + json.dumps(chunk({'content': 'SAFE_TEXT'})) + '\n\n', 'data: [DONE]\n\n']
        request = self.request()
        result = await consume(await self.mw.process_chat_response(await self.response(inert, 'inert'), context(request)))
        self.check('native inert framing and DONE retained', all(x in result for x in [*inert[:5], inert[-1]])
            and 'SAFE_TEXT' in result and 'Chat completion stream failed' not in result)
        for event in [{'error': {'message': 'Synthetic budget exceeded'}},
                      {'type': 'error', 'error': {'message': 'Synthetic provider failed'}},
                      {'type': 'response.failed', 'sequence_number': 1, 'response': {'id': 'synthetic-response',
                        'object': 'response', 'created_at': 1, 'model': MODEL_ID, 'status': 'failed',
                        'error': {'code': 'provider_error', 'message': 'Synthetic failure'}, 'output': []}}]:
            request = self.request()
            ctx = context(request)
            result = await consume(await self.mw.process_chat_response(await self.response([event], 'pure-error'), ctx))
            decoded = [json.loads(line[5:]) for line in result.splitlines() if line.startswith('data: {')]
            self.check('native API pure error retained ' + event.get('type', 'error'), decoded == [event])
            request = self.request()
            ctx = context(request)
            mixed = {**event, 'error': {'message': 'Synthetic mixed'}, 'choices': [{'delta': {'content': 'PRIVATE_MIXED'}}]}
            result = await consume(await self.mw.process_chat_response(await self.response([mixed], 'mixed-error'), ctx))
            self.check('mixed error cannot release output', 'PRIVATE_MIXED' not in result and 'Chat completion stream failed' in result)
        # In-place JSON mutation still preserves the response and duplicate headers.
        request = self.request()
        ctx = context(request)
        request.state.fixture_mutate = True
        response = JSONResponse({'answer': 'safe'}, status_code=218)
        response.raw_headers.extend([(b'x-duplicate', b'one'), (b'x-duplicate', b'two')])
        actual = await self.mw.process_chat_response(response, ctx)
        self.check('mutated JSON preserves response status and duplicate headers', actual is response
            and actual.status_code == 218 and actual.body == b'{"answer":"safe","qualified":true}'
            and [(k,v) for k,v in actual.raw_headers if k == b'x-duplicate'] == [(b'x-duplicate',b'one'),(b'x-duplicate',b'two')]
            and actual.headers['content-length'] == str(len(actual.body)))
        await Functions.update_function_by_id(GENERIC_FUNCTION_ID, {'is_active': False, 'is_global': False})
        await Functions.update_function_by_id(FUNCTION_ID,
            {'is_active': True, 'is_global': True, 'valves': {'enabled': True}})


async def execute(output, phases):
    proof = NativeProof(output, phases)
    try:
        await proof.run()
        proof.report['success'] = True
    except BaseException as exc:
        proof.report['success'] = False
        proof.report['failure'] = {'type': type(exc).__name__, 'message': str(exc)}
        raise
    finally:
        # Provider payloads contain local callables in server metadata. Retain the
        # actual model body and harmless source context without serializing code.
        raw = json.dumps(proof.report, indent=2, ensure_ascii=False, default=lambda x: '<' + type(x).__name__ + '>')
        (output / 'native-runtime.safe.json').write_text(raw + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--phases', default='history,guarded,transport,scope,legacy_refusal')
    args = parser.parse_args()
    # Keep native module imports separate from the image's /app/backend/data.
    with tempfile.TemporaryDirectory(prefix='response-barrier-native-') as data:
        os.environ['DATA_DIR'] = data
        os.environ['STATIC_DIR'] = data + '/static'
        os.environ['DATABASE_URL'] = 'sqlite:///' + data + '/webui.db'
        os.environ['WEBUI_SECRET_KEY'] = 'synthetic-response-barrier-only'
        os.environ['OFFLINE_MODE'] = 'true'
        os.environ['ENABLE_PIP_INSTALL_FRONTMATTER_REQUIREMENTS'] = 'false'
        os.environ['SCARF_NO_ANALYTICS'] = 'true'
        os.environ['DO_NOT_TRACK'] = 'true'
        asyncio.run(execute(args.output, args.phases.split(',')))
