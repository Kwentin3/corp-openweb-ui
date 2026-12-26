"""Apply the existing opt-in provider response contract to exact OpenWebUI 0.14.0."""
import argparse
import hashlib
import json
from pathlib import Path

BASELINE = '8fb6809f2548120eaeabc29d99ab76bf6cd16bc51beab465496b707e9d5f8ff9'
CANDIDATE = '100a74540e6baf619fd0d5995330559e458dbe8b4fda36a4169c1eb0d2401abe'
ROUTER_BASELINE = 'b2e82e57dd6282c20f7ec069e511f6cadd14971c5653ffd4a143ba7b9e018ac3'
ROUTER_CANDIDATE = '53d21367542f6d5e7e9f2c14226f1a2af29b155c54f59ac8dda41b97324d8c24'
MAIN_BASELINE = '5154780c835fab27e0e1ad9f1ee78fd661246dda73d5778d3e190e7f590728c0'
MAIN_CANDIDATE = 'ba228647c9d9ce4947849e17acc2e3da1c9bb3505479d6923fa0af11b4ec092a'

REPLACEMENTS = (['    get_filter_functions,\n', '    get_filter_functions,\n    get_function_module,\n'],
 ['from starlette.responses import JSONResponse, Response, StreamingResponse\n',
  'from starlette.background import BackgroundTask\n'
  'from starlette.responses import JSONResponse, Response, StreamingResponse\n'],
 ['async def non_streaming_chat_response_handler(response, ctx):',
  'class ProviderResponseFilterError(HTTPException):\n'
  '    """An opt-in barrier rejected a provider object before native output."""\n'
  '\n'
  'async def get_provider_response_filters(response, request, filter_functions, filter_context, '
  'extra_params):\n'
  '    # Select before format restrictions or checkpoints. Predicates use the same\n'
  '    # native admin valves/signature injection as response handlers, per round.\n'
  "    extra_params['__provider_response_streaming__'] = isinstance(response, StreamingResponse)\n"
  '    barrier_functions = []\n'
  '    try:\n'
  '        for function in filter_functions:\n'
  '            module = await get_function_module(request, function.id, load_from_db=False, '
  'function=function)\n'
  "            if not callable(getattr(module, 'provider_response', None)):\n"
  '                continue\n'
  '            enabled = True\n'
  "            if callable(getattr(module, 'provider_response_enabled', None)):\n"
  '                enabled, _ = await process_filter_functions(\n'
  '                    request=request, filter_context=filter_context, filter_functions=[function],\n'
  "                    filter_type='provider_response_enabled', form_data=extra_params['__body__'],\n"
  '                    extra_params=extra_params,\n'
  '                )\n'
  '                if type(enabled) is not bool:\n'
  "                    raise ValueError('Provider response selection must return bool')\n"
  '            if enabled:\n'
  "                if (callable(getattr(module, 'provider_response_enabled', None))\n"
  "                        and extra_params['__provider_response_streaming__'] is True):\n"
  "                    if (extra_params.get('__provider_response_completion__') not in ('server-tools-v1', "
  "'client-tools-v1')\n"
  "                            or not callable(getattr(module, 'provider_response_complete', None))):\n"
  "                        raise ValueError('Protected stream completion is unavailable')\n"
  '                barrier_functions.append(function)\n'
  '        return barrier_functions\n'
  '    except Exception:\n'
  '        await provider_response_filter_handler(response, None, request, [], filter_context, '
  'extra_params)\n'
  '\n'
  'async def provider_response_filter_handler(response, response_data, request, barrier_functions,\n'
  '                                           filter_context, filter_extra_params, '
  "filter_type='provider_response'):\n"
  '    try:\n'
  '        if not isinstance(response_data, dict):\n'
  "            raise ValueError('Unsupported provider response representation')\n"
  '        response_data, _ = await process_filter_functions(\n'
  '            request=request,\n'
  '            filter_context=filter_context,\n'
  '            filter_functions=barrier_functions,\n'
  '            filter_type=filter_type,\n'
  '            form_data=response_data,\n'
  '            extra_params=filter_extra_params,\n'
  '        )\n'
  '        if not isinstance(response_data, dict):\n'
  "            raise ValueError('Provider response filters must return a response object')\n"
  '        return response_data\n'
  '    except Exception as exc:\n'
  "        # Closing this round's iterator does not close the shared session.\n"
  '        # Closure through nested wrappers still requires runtime qualification.\n'
  "        iterator = getattr(response, 'body_iterator', None)\n"
  "        if hasattr(iterator, 'aclose'):\n"
  '            try:\n'
  '                await iterator.aclose()\n'
  '            except Exception:\n'
  "                log.warning('Provider response filter: upstream iterator cleanup failed')\n"
  "        background = getattr(response, 'background', None)\n"
  '        if background is not None:\n'
  '            response.background = None\n'
  '            try:\n'
  '                await background()\n'
  '            except Exception:\n'
  "                log.warning('Provider response filter: upstream response cleanup failed')\n"
  '        if isinstance(exc, HTTPException):\n'
  '            raise ProviderResponseFilterError(status_code=exc.status_code, detail=exc.detail) from None\n'
  '        raise ProviderResponseFilterError(\n'
  "            status_code=503, detail='Provider response rejected by a response filter.'\n"
  '        ) from None\n'
  '\n'
  '\n'
  'async def non_streaming_chat_response_handler(response, ctx):'],
 ['    response, response_data = get_response_data(response)\n',
  '    response, response_data = get_response_data(response)\n'
  '    filter_functions = (\n'
  "        await get_filter_functions(request, ctx['model'], metadata.get('filter_ids', [])) if "
  'ENABLE_FUNCTIONS else []\n'
  '    )\n'
  '    filter_context = get_filter_context(request)\n'
  '    filter_extra_params = {\n'
  "        '__body__': ctx['form_data'], '__metadata__': metadata,\n"
  "        '__response_status__': getattr(response, 'status_code', 200), '__request__': request,\n"
  "        '__user__': user.model_dump() if isinstance(user, UserModel) else {},\n"
  "        '__model__': ctx['model'], '__event_emitter__': event_emitter,\n"
  "        '__event_call__': ctx['event_caller'],\n"
  '    }\n'
  '    barrier_functions = await get_provider_response_filters(\n'
  '        response, request, filter_functions, filter_context, filter_extra_params\n'
  '    )\n'
  '    if barrier_functions:\n'
  '        original_data = JSONCodec.dumps(response_data) if isinstance(response, JSONResponse) else None\n'
  '        if isinstance(response, JSONResponse):\n'
  '            try:\n'
  '                response_data = JSONCodec.loads(response.body)\n'
  '            except JSONCodec.JSONDecodeError:\n'
  '                response_data = None\n'
  '        response_data = await provider_response_filter_handler(\n'
  '            response, response_data, request, barrier_functions, filter_context, filter_extra_params,\n'
  '        )\n'
  '        if isinstance(response, JSONResponse):\n'
  '            if JSONCodec.dumps(response_data) != original_data:\n'
  '                # Keep the response, status, raw duplicate headers and background.\n'
  '                response.body = response.render(response_data)\n'
  "                response.headers['content-length'] = str(len(response.body))\n"
  '        else:\n'
  '            response = response_data\n'
  '\n'],
 ['        async def response_handler(response, events):\n            filter_context = FilterContext()',
  '        async def response_handler(response, events):\n'
  '            filter_context = FilterContext()\n'
  '            provider_response_barrier_selected = False'],
 ['            async def emit_message_error(error_content):',
  '            async def save_partial_state(error_content=None):\n'
  '                partial_output = full_output()\n'
  '                result_call_ids = {\n'
  "                    item.get('call_id')\n"
  '                    for item in partial_output\n'
  "                    if item.get('type') == 'function_call_output' and item.get('call_id')\n"
  '                }\n'
  '                for item in partial_output:\n'
  '                    # A tool call is stamped completed when its arguments finish, before the tool runs\n'
  '                    is_running_tool_call = (\n'
  "                        item.get('type') == 'function_call'\n"
  "                        and item.get('status') == 'completed'\n"
  "                        and (item.get('call_id') or item.get('id')) not in result_call_ids\n"
  '                    )\n'
  "                    if item.get('status') == 'in_progress' or is_running_tool_call:\n"
  "                        item['status'] = 'incomplete'\n"
  '\n'
  "                saved = {'done': True, 'output': partial_output}\n"
  '                if error_content is not None:\n'
  "                    saved['error'] = {'content': error_content}\n"
  '                if save_to_chat:\n'
  '                    saved_chat = await Chats.upsert_message_to_chat_by_id_and_message_id(\n'
  "                        metadata['chat_id'], metadata['message_id'], saved,\n"
  '                    )\n'
  '                    if saved_chat is None:\n'
  '                        return None\n'
  '                return saved\n'
  '\n'
  '            async def emit_message_error(error_content):'],
 ['                async def stream_body_handler(response, current_form_data):',
  '                async def stream_body_handler(response, current_form_data):\n'
  '                    nonlocal provider_response_barrier_selected'],
 ["                    filter_extra_params = {'__body__': current_form_data, **extra_params} if "
  'filter_functions else None\n'
  '\n',
  '                    filter_extra_params = {\n'
  "                        '__body__': current_form_data,\n"
  "                        '__response_status__': response.status_code,\n"
  '                        **extra_params,\n'
  "                        '__provider_response_completion__': None if DETECT_CODE_INTERPRETER else "
  "'server-tools-v1',\n"
  '                    }\n'
  '                    barrier_functions = await get_provider_response_filters(\n'
  '                        response, request, filter_functions, filter_context, filter_extra_params\n'
  '                    )\n'
  '                    provider_response_barrier_selected = bool(barrier_functions)\n'
  "                    if barrier_functions and response.headers.get('content-type', '').split(';', "
  "1)[0].lower() != 'text/event-stream':\n"
  '                        await provider_response_filter_handler(\n'
  '                            response, None, request, barrier_functions, filter_context, '
  'filter_extra_params\n'
  '                        )\n'
  '\n'],
 ['                        # Skip empty lines\n'
  '                        if not data or data.isspace():\n'
  '                            continue\n'
  '\n'
  '                        # "data:" is the prefix for each event\n'
  "                        if not data.startswith('data:'):\n",
  '                        # Skip empty lines\n'
  '                        if not data or data.isspace():\n'
  '                            continue\n'
  '\n'
  '                        if barrier_functions:\n'
  '                            # Qualify the existing line seam; do not parse/reassemble SSE.\n'
  "                            frame = line.rstrip('\\r\\n') if isinstance(line, str) else None\n"
  "                            if frame is None or '\\r' in frame or '\\n' in frame or not "
  'frame.startswith(\n'
  "                                ('data:', ':', 'event:', 'id:', 'retry:')\n"
  '                            ):\n'
  '                                await provider_response_filter_handler(\n'
  '                                    response, None, request, barrier_functions, filter_context, '
  'filter_extra_params\n'
  '                                )\n'
  "                            if not frame.startswith('data:') or not frame[5:].strip() or "
  "frame[5:].strip() == '[DONE]':\n"
  '                                continue\n'
  '\n'
  '                        # "data:" is the prefix for each event\n'
  "                        if not data.startswith('data:'):\n"],
 ['                        data = data[5:].strip()\n'
  '\n'
  '                        try:\n'
  '                            data = JSONCodec.loads(data)\n'
  '\n'
  '                            if filter_functions:\n'
  '                                data, _ = await process_filter_functions(\n',
  '                        data = data[5:].strip()\n'
  '\n'
  '                        try:\n'
  '                            try:\n'
  '                                data = JSONCodec.loads(data)\n'
  '                            except JSONCodec.JSONDecodeError:\n'
  '                                if barrier_functions:\n'
  '                                    await provider_response_filter_handler(\n'
  '                                        response, None, request, barrier_functions, filter_context, '
  'filter_extra_params\n'
  '                                    )\n'
  '                                raise\n'
  '\n'
  '                            if barrier_functions:\n'
  '                                data = await provider_response_filter_handler(\n'
  '                                    response, data, request, barrier_functions, filter_context, '
  'filter_extra_params\n'
  '                                )\n'
  '\n'
  '                            if filter_functions:\n'
  '                                data, _ = await process_filter_functions(\n'],
 ['except (asyncio.CancelledError, KeyboardInterrupt):',
  'except (asyncio.CancelledError, KeyboardInterrupt, ProviderResponseFilterError):'],
 ['                    await save_response_output(output_start - 1 if is_message_continuation() else '
  'output_start)',
  '                    if barrier_functions:\n'
  "                        filter_extra_params['__provider_response_pending_effects__'] = (\n"
  '                            bool(tool_calls)\n'
  '                            or bool(DETECT_CODE_INTERPRETER and output\n'
  "                                    and output[-1].get('type') == 'open_webui:code_interpreter')\n"
  '                        )\n'
  '                        await provider_response_filter_handler(\n'
  '                            response, {}, request, barrier_functions, filter_context,\n'
  "                            filter_extra_params, filter_type='provider_response_complete',\n"
  '                        )\n'
  '\n'
  '                    await save_response_output(output_start - 1 if is_message_continuation() else '
  'output_start)'],
 ['                async def emit_output():',
  '                async def checkpoint_accepted_tool_output():\n'
  '                    if not provider_response_barrier_selected:\n'
  '                        return\n'
  "                    # Reuse Chats' merge/transaction owner; never finish this turn here.\n"
  '                    saved = await Chats.upsert_message_to_chat_by_id_and_message_id(\n'
  "                        metadata['chat_id'], metadata['message_id'],\n"
  "                        {'done': False, 'output': full_output()},\n"
  '                    ) if save_to_chat else None\n'
  '                    # The native owner returns None on missing chat or DB failure.\n'
  '                    if saved is None:\n'
  '                        raise ProviderResponseFilterError(\n'
  '                            status_code=503,\n'
  "                            detail='Tool progress could not be saved. The tool may have acted; do not "
  "retry automatically.',\n"
  '                        )\n'
  '\n'
  '                async def emit_output():'],
 ['                    tool_results = {}\n',
  '                    if provider_response_barrier_selected and not save_to_chat:\n'
  '                        raise ProviderResponseFilterError(\n'
  "                            status_code=503, detail='Protected server tool execution requires saved chat "
  "history.'\n"
  '                        )\n'
  '                    tool_results = {}\n'],
 ["                    if any(call.get('status') == 'pending' for call in response_tool_calls):",
  '                    await checkpoint_accepted_tool_output()\n'
  '\n'
  "                    if any(call.get('status') == 'pending' for call in response_tool_calls):"],
 ["                    while output and output[-1].get('type') == 'open_webui:code_interpreter' and retries "
  '< MAX_RETRIES:\n',
  "                    while output and output[-1].get('type') == 'open_webui:code_interpreter' and retries "
  '< MAX_RETRIES:\n'
  '                        if provider_response_barrier_selected and not save_to_chat:\n'
  '                            raise ProviderResponseFilterError(\n'
  "                                status_code=503, detail='Protected server tool execution requires saved "
  "chat history.'\n"
  '                            )\n'],
 ['\n'
  "                        ci_item['output'] = ci_output\n"
  "                        ci_item['status'] = 'completed'\n"
  '\n'
  '                        output.append(\n'
  '                            {\n',
  '\n'
  "                        ci_item['output'] = ci_output\n"
  "                        ci_item['status'] = 'completed'\n"
  '                        await checkpoint_accepted_tool_output()\n'
  '\n'
  '                        output.append(\n'
  '                            {\n'],
 ['                    if output:\n'
  '                        # Clean up the last message item\n'
  "                        if output[-1].get('type') == 'message' and not continuing:\n"
  "                            parts = output[-1].get('content', [])\n"
  "                            if parts and parts[-1].get('type') == 'output_text':\n"
  "                                parts[-1]['text'] = parts[-1]['text'].strip()\n"
  '\n'
  "                                if not parts[-1]['text']:\n"
  '                                    output.pop()\n'
  '                                    stream_size = 0\n'
  '\n'
  '                                    if not output:\n'
  '                                        output.append(\n'
  '                                            {\n'
  "                                                'type': 'message',\n"
  "                                                'id': output_id('msg'),\n"
  "                                                'status': 'in_progress',\n"
  "                                                'role': 'assistant',\n"
  "                                                'content': [{'type': 'output_text', 'text': ''}],\n"
  '                                            }\n'
  '                                        )\n'
  '\n'
  "                        if output[-1].get('type') == 'reasoning':\n"
  '                            reasoning_item = output[-1]\n'
  "                            if reasoning_item.get('ended_at') is None:\n"
  "                                reasoning_item['ended_at'] = time.time()\n"
  "                                if reasoning_item.get('started_at') is not None:\n"
  "                                    reasoning_item['duration'] = int(\n"
  "                                        reasoning_item['ended_at'] - reasoning_item['started_at']\n"
  '                                    )\n'
  "                                reasoning_item['status'] = 'completed'\n",
  ''],
 ['                    if response_tool_calls:\n'
  '                        for tc in response_tool_calls:\n'
  "                            call_id = tc.get('id', '')\n"
  "                            arguments = tc.get('function', {}).get('arguments', '{}')\n"
  '                            for output_index, item in enumerate(output):\n'
  "                                if item.get('type') == 'function_call' and item.get('call_id') == "
  'call_id:\n'
  "                                    item['arguments'] = arguments\n"
  "                                    item['status'] = 'completed'\n"
  '                                    await emit_response_completion_event(\n'
  '                                        {\n'
  "                                            'type': 'response.function_call_arguments.done',\n"
  "                                            'item_id': item.get('id'),\n"
  "                                            'output_index': output_index,\n"
  "                                            'arguments': arguments,\n"
  '                                        }\n'
  '                                    )\n'
  '                                    await emit_response_completion_event(\n'
  '                                        {\n'
  "                                            'type': 'response.output_item.done',\n"
  "                                            'output_index': output_index,\n"
  "                                            'item': item.copy(),\n"
  '                                        }\n'
  '                                    )\n'
  '                                    break\n'
  '                        calls = split_tool_calls(response_tool_calls) if not incomplete else '
  'response_tool_calls\n'
  '                        if incomplete:\n'
  '                            for call in calls:\n'
  "                                call['execution_error'] = INCOMPLETE_CALL_ERROR\n"
  '                        tool_calls.append(calls)\n',
  '                    if response_tool_calls:\n'
  '                        calls = split_tool_calls(response_tool_calls) if not incomplete else '
  'response_tool_calls\n'
  '                        if incomplete:\n'
  '                            for call in calls:\n'
  "                                call['execution_error'] = INCOMPLETE_CALL_ERROR\n"
  '                        tool_calls.append(calls)\n'],
 ['                    await save_response_output(output_start - 1 if is_message_continuation() else '
  'output_start)',
  '                    if output:\n'
  '                        # Clean up the last message item\n'
  "                        if output[-1].get('type') == 'message' and not continuing:\n"
  "                            parts = output[-1].get('content', [])\n"
  "                            if parts and parts[-1].get('type') == 'output_text':\n"
  "                                parts[-1]['text'] = parts[-1]['text'].strip()\n"
  '\n'
  "                                if not parts[-1]['text']:\n"
  '                                    output.pop()\n'
  '                                    stream_size = 0\n'
  '\n'
  '                                    if not output:\n'
  '                                        output.append(\n'
  '                                            {\n'
  "                                                'type': 'message',\n"
  "                                                'id': output_id('msg'),\n"
  "                                                'status': 'in_progress',\n"
  "                                                'role': 'assistant',\n"
  "                                                'content': [{'type': 'output_text', 'text': ''}],\n"
  '                                            }\n'
  '                                        )\n'
  '\n'
  "                        if output[-1].get('type') == 'reasoning':\n"
  '                            reasoning_item = output[-1]\n'
  "                            if reasoning_item.get('ended_at') is None:\n"
  "                                reasoning_item['ended_at'] = time.time()\n"
  "                                if reasoning_item.get('started_at') is not None:\n"
  "                                    reasoning_item['duration'] = int(\n"
  "                                        reasoning_item['ended_at'] - reasoning_item['started_at']\n"
  '                                    )\n'
  "                                reasoning_item['status'] = 'completed'\n"
  '\n'
  '                    if response_tool_calls:\n'
  '                        for tc in response_tool_calls:\n'
  "                            call_id = tc.get('id', '')\n"
  "                            arguments = tc.get('function', {}).get('arguments', '{}')\n"
  '                            for output_index, item in enumerate(output):\n'
  "                                if item.get('type') == 'function_call' and item.get('call_id') == "
  'call_id:\n'
  "                                    item['arguments'] = arguments\n"
  "                                    item['status'] = 'completed'\n"
  '                                    await emit_response_completion_event(\n'
  '                                        {\n'
  "                                            'type': 'response.function_call_arguments.done',\n"
  "                                            'item_id': item.get('id'),\n"
  "                                            'output_index': output_index,\n"
  "                                            'arguments': arguments,\n"
  '                                        }\n'
  '                                    )\n'
  '                                    await emit_response_completion_event(\n'
  '                                        {\n'
  "                                            'type': 'response.output_item.done',\n"
  "                                            'output_index': output_index,\n"
  "                                            'item': item.copy(),\n"
  '                                        }\n'
  '                                    )\n'
  '                                    break\n'
  '\n'
  '                    await save_response_output(output_start - 1 if is_message_continuation() else '
  'output_start)'],
 ['            except Exception:\n                if save_to_chat:',
  '            except ProviderResponseFilterError as exc:\n'
  "                if not (ctx.get('response_errors_via_events') is True and save_to_chat and "
  'event_emitter):\n'
  '                    try:\n'
  '                        await clear_response_stream(request.app.state.redis, response_stream_run_id)\n'
  '                    except Exception:\n'
  "                        log.warning('Provider response filter: response stream cleanup failed')\n"
  '                    raise\n'
  '                error_content = get_message_error_content(exc)\n'
  '                saved = await asyncio.shield(save_partial_state(error_content))\n'
  '                try:\n'
  '                    emit_only = await get_event_emitter(metadata, update_db=False)\n'
  '                    if emit_only:\n'
  "                        await emit_only({'type': 'chat:completion', 'data': saved if saved is not None "
  'else {\n'
  "                            'done': True, 'output': full_output(), 'error': {'content':\n"
  "                                'Response could not be saved; its unsaved output may be lost. ' + "
  'str(error_content)},\n'
  '                        }})\n'
  '                except Exception:\n'
  "                    log.exception('Failed to emit partial response error')\n"
  '                if saved is not None:\n'
  '                    try:\n'
  '                        await clear_response_stream(request.app.state.redis, response_stream_run_id)\n'
  '                    except Exception:\n'
  "                        log.warning('Committed partial response stream could not be cleared')\n"
  '                else:\n'
  "                    log.error('Admitted partial output was not saved')\n"
  '                return\n'
  '\n'
  '            except Exception:\n'
  '                if save_to_chat:'],
 ['                    except Exception as e:\n'
  '                        error_content = get_message_error_content(e)\n'
  "                        log.exception('Tool-call continuation failed: %s', error_content)",
  '                    except ProviderResponseFilterError:\n'
  '                        raise\n'
  '                    except Exception as e:\n'
  '                        error_content = get_message_error_content(e)\n'
  "                        log.exception('Tool-call continuation failed: %s', error_content)"],
 ['                async def save_cancelled_state():\n'
  '                    cancelled_output = full_output()\n'
  '                    result_call_ids = {\n'
  "                        item.get('call_id')\n"
  '                        for item in cancelled_output\n'
  "                        if item.get('type') == 'function_call_output' and item.get('call_id')\n"
  '                    }\n'
  '                    for item in cancelled_output:\n'
  '                        # A tool call is stamped completed when its arguments finish, before the tool '
  'runs\n'
  '                        is_running_tool_call = (\n'
  "                            item.get('type') == 'function_call'\n"
  "                            and item.get('status') == 'completed'\n"
  "                            and (item.get('call_id') or item.get('id')) not in result_call_ids\n"
  '                        )\n'
  "                        if item.get('status') == 'in_progress' or is_running_tool_call:\n"
  "                            item['status'] = 'incomplete'\n"
  '\n'
  "                    await event_emitter({'type': 'chat:runs:cancel', 'data': {'output': "
  'cancelled_output}})\n'
  '                    if save_to_chat:\n'
  '                        await Chats.upsert_message_to_chat_by_id_and_message_id(\n'
  "                            metadata['chat_id'],\n"
  "                            metadata['message_id'],\n"
  '                            {\n'
  "                                'done': True,\n"
  "                                'output': cancelled_output,\n"
  "                                **({'usage': {**usage, 'incomplete': True}} if usage else {}),\n"
  '                            },\n'
  '                        )\n'
  '                    await clear_response_stream(request.app.state.redis, response_stream_run_id)\n',
  '                async def save_cancelled_state():\n'
  '                    cancelled_output = full_output()\n'
  '                    result_call_ids = {\n'
  "                        item.get('call_id')\n"
  '                        for item in cancelled_output\n'
  "                        if item.get('type') == 'function_call_output' and item.get('call_id')\n"
  '                    }\n'
  '                    for item in cancelled_output:\n'
  '                        # A tool call is stamped completed when its arguments finish, before the tool '
  'runs\n'
  '                        is_running_tool_call = (\n'
  "                            item.get('type') == 'function_call'\n"
  "                            and item.get('status') == 'completed'\n"
  "                            and (item.get('call_id') or item.get('id')) not in result_call_ids\n"
  '                        )\n'
  "                        if item.get('status') == 'in_progress' or is_running_tool_call:\n"
  "                            item['status'] = 'incomplete'\n"
  '\n'
  '                    saved_chat = True\n'
  '                    if save_to_chat:\n'
  '                        saved_chat = await Chats.upsert_message_to_chat_by_id_and_message_id(\n'
  "                            metadata['chat_id'],\n"
  "                            metadata['message_id'],\n"
  '                            {\n'
  "                                'done': True,\n"
  "                                'output': cancelled_output,\n"
  "                                **({'usage': {**usage, 'incomplete': True}} if usage else {}),\n"
  '                            },\n'
  '                        )\n'
  '                    if saved_chat is not None:\n'
  "                        await event_emitter({'type': 'chat:runs:cancel', 'data': {'output': "
  'cancelled_output}})\n'
  '                        await clear_response_stream(request.app.state.redis, response_stream_run_id)\n'],
 ['            if response.background is not None:\n'
  '                await response.background()\n'
  '\n'
  '        return await response_handler(response, events)',
  '            finally:\n'
  '                background = response.background\n'
  '                response.background = None\n'
  '                if background is not None:\n'
  '                    await background()\n'
  '\n'
  '        return await response_handler(response, events)'],
 ["                    log_model_usage(request, user, form_data['model'], current_usage)\n"
  '                    if response.background:\n'
  '                        await response.background()',
  "                    log_model_usage(request, user, form_data['model'], current_usage)\n"
  '                    background = response.background\n'
  '                    response.background = None\n'
  '                    if background:\n'
  '                        await background()'],
 ['                            try:\n'
  '                                current_usage = await stream_body_handler(res, new_form_data)\n'
  '                            finally:\n'
  "                                log_model_usage(request, user, form_data['model'], current_usage)",
  '                            response = res\n'
  '                            try:\n'
  '                                current_usage = await stream_body_handler(res, new_form_data)\n'
  '                            except ProviderResponseFilterError:\n'
  '                                background = res.background\n'
  '                                res.background = None\n'
  '                                if background:\n'
  '                                    try:\n'
  '                                        await background()\n'
  '                                    except Exception:\n'
  "                                        log.warning('Provider response filter: continuation cleanup "
  "failed')\n"
  '                                raise\n'
  '                            else:\n'
  '                                background = res.background\n'
  '                                res.background = None\n'
  '                                if background:\n'
  '                                    await background()\n'
  '                            finally:\n'
  "                                log_model_usage(request, user, form_data['model'], current_usage)"],
 ['                                try:\n'
  '                                    await stream_body_handler(res, new_form_data)\n'
  '                                finally:\n'
  "                                    log_model_usage(request, user, form_data['model'], current_usage)",
  '                                response = res\n'
  '                                try:\n'
  '                                    await stream_body_handler(res, new_form_data)\n'
  '                                except ProviderResponseFilterError:\n'
  '                                    background = res.background\n'
  '                                    res.background = None\n'
  '                                    if background:\n'
  '                                        try:\n'
  '                                            await background()\n'
  '                                        except Exception:\n'
  "                                            log.warning('Provider response filter: continuation cleanup "
  "failed')\n"
  '                                    raise\n'
  '                                else:\n'
  '                                    background = res.background\n'
  '                                    res.background = None\n'
  '                                    if background:\n'
  '                                        await background()\n'
  '                                finally:\n'
  "                                    log_model_usage(request, user, form_data['model'], current_usage)"],
 ['                    await Chats.upsert_message_to_chat_by_id_and_message_id(\n'
  "                        metadata['chat_id'],\n"
  "                        metadata['message_id'],\n"
  '                        {\n'
  "                            'done': True,\n"
  "                            'meta': {'response_ended_at': time.time()},\n"
  "                            'output': current_output,\n"
  "                            **({'usage': usage} if usage else {}),\n"
  '                        },\n'
  '                    )\n',
  '                    saved_chat = await Chats.upsert_message_to_chat_by_id_and_message_id(\n'
  "                        metadata['chat_id'],\n"
  "                        metadata['message_id'],\n"
  '                        {\n'
  "                            'done': True,\n"
  "                            'meta': {'response_ended_at': time.time()},\n"
  "                            'output': current_output,\n"
  "                            **({'usage': usage} if usage else {}),\n"
  '                        },\n'
  '                    )\n'
  '                    if provider_response_barrier_selected and saved_chat is None:\n'
  "                        if ctx.get('response_errors_via_events') is True:\n"
  '                            try:\n'
  '                                emit_only = await get_event_emitter(metadata, update_db=False)\n'
  '                                if emit_only:\n'
  "                                    await emit_only({'type': 'chat:completion', 'data': {\n"
  "                                        'done': True, 'output': current_output,\n"
  "                                        'error': {'content': 'Response could not be saved; its unsaved "
  "output may be lost.'},\n"
  '                                    }})\n'
  '                            except Exception:\n'
  "                                log.exception('Failed to emit unsaved final response error')\n"
  '                            return\n'
  "                        raise HTTPException(status_code=503, detail='Final response was not saved')\n"],
 ['                filter_context = FilterContext()\n',
  '                filter_context = FilterContext()\n'
  '                filter_extra_params = {\n'
  "                    '__body__': form_data,\n"
  "                    '__response_status__': response.status_code,\n"
  '                    **extra_params,\n'
  '                    # This branch returns caller-owned tools and never executes them.\n'
  '                    # Its EOF finalizer is separate from the server tool loop.\n'
  "                    '__provider_response_completion__': 'client-tools-v1',\n"
  '                }\n'
  '                barrier_functions = await get_provider_response_filters(\n'
  '                    response, request, filter_functions, filter_context, filter_extra_params\n'
  '                )\n'
  "                if barrier_functions and response.headers.get('content-type', '').split(';', "
  "1)[0].lower() != 'text/event-stream':\n"
  '                    await provider_response_filter_handler(\n'
  '                        response, None, request, barrier_functions, filter_context, filter_extra_params\n'
  '                    )\n'],
 ['                async for data in original_generator:\n'
  '                    if filter_functions or audit_enabled:',
  '                done_frame = None\n'
  '                async for data in original_generator:\n'
  '                    if barrier_functions:\n'
  "                        line = data.decode('utf-8', 'replace') if isinstance(data, bytes) else data\n"
  "                        frame = line.rstrip('\\r\\n') if isinstance(line, str) else None\n"
  "                        if frame is None or '\\r' in frame or '\\n' in frame or (\n"
  "                            frame.strip() and not frame.startswith(('data:', ':', 'event:', 'id:', "
  "'retry:'))\n"
  '                        ):\n'
  '                            await provider_response_filter_handler(\n'
  '                                response, None, request, barrier_functions, filter_context, '
  'filter_extra_params\n'
  '                            )\n'
  "                        if done_frame is not None and frame.strip() and not frame.startswith(':'):\n"
  '                            await provider_response_filter_handler(\n'
  '                                response, None, request, barrier_functions, filter_context, '
  'filter_extra_params\n'
  '                            )\n'
  "                        if frame.startswith('data:') and frame[5:].strip() == '[DONE]':\n"
  '                            # Read through EOF before releasing the native transport terminator.\n'
  '                            done_frame = data\n'
  '                            continue\n'
  '                    if filter_functions or audit_enabled:'],
 ['                if outlet_task is not None:\n                    await asyncio.shield(outlet_task)',
  '                if barrier_functions:\n'
  "                    filter_extra_params['__provider_response_pending_effects__'] = False\n"
  '                    await provider_response_filter_handler(\n'
  '                        response, {}, request, barrier_functions, filter_context,\n'
  "                        filter_extra_params, filter_type='provider_response_complete',\n"
  '                    )\n'
  '                    if done_frame is not None:\n'
  '                        if outlet_enabled and message and outlet_task is None:\n'
  "                            ctx['assistant_message'] = message\n"
  '                            outlet_task = asyncio.create_task(outlet_filter_handler(ctx))\n'
  '                        yield done_frame\n'
  '                if outlet_task is not None:\n'
  '                    await asyncio.shield(outlet_task)'],
 ['            current_usage = None\n            try:\n                message = {}',
  '            current_usage = None\n'
  '            upstream_closed_by_filter = False\n'
  '            try:\n'
  '                message = {}'],
 ['            except Exception as e:\n'
  "                log.exception('Chat completion stream failed mid-response: %s', e)",
  '            except Exception as e:\n'
  '                upstream_closed_by_filter = isinstance(e, ProviderResponseFilterError)\n'
  "                log.exception('Chat completion stream failed mid-response: %s', e)"],
 ['        # Fallback to the original response\n'
  '        async def stream_wrapper(original_generator, events):',
  '        # Fallback to the original response\n'
  '        async def run_response_background():\n'
  '            # The same response callback is owned by both stream finally and\n'
  "            # ASGI's background path, including an unstarted outer iterator.\n"
  '            background = response.background\n'
  '            response.background = None\n'
  '            if background is not None:\n'
  '                await background()\n'
  '\n'
  '        async def stream_wrapper(original_generator, events):'],
 ['            finally:\n'
  "                log_model_usage(request, user, form_data['model'], current_usage)\n"
  '\n'
  '        return StreamingResponse(',
  '            finally:\n'
  "                log_model_usage(request, user, form_data['model'], current_usage)\n"
  '                try:\n'
  "                    if not upstream_closed_by_filter and hasattr(original_generator, 'aclose'):\n"
  '                        await original_generator.aclose()\n'
  '                finally:\n'
  '                    await run_response_background()\n'
  '\n'
  '        return StreamingResponse('],
 ['            background=response.background,\n        )\n\n\nasync def process_chat_response',
  '            background=BackgroundTask(run_response_background),\n'
  '        )\n'
  '\n'
  '\n'
  'async def process_chat_response'],
 ["        content_type in response.headers['Content-Type']\n"
  "        for content_type in ['text/event-stream', 'application/x-ndjson']\n"
  '    ):\n'
  '        return response\n'
  '\n'
  '    # Streaming response\n',
  "        content_type in response.headers['Content-Type']\n"
  "        for content_type in ['text/event-stream', 'application/x-ndjson']\n"
  '    ):\n'
  "        request = ctx['request']\n"
  "        functions = await get_filter_functions(request, ctx['model'], ctx['metadata'].get('filter_ids', "
  '[])) if ENABLE_FUNCTIONS else []\n'
  "        params = {'__body__': ctx['form_data'], '__metadata__': ctx['metadata'],\n"
  "                  '__request__': request, '__user__': ctx['user'].model_dump(), '__model__': "
  "ctx['model']}\n"
  '        barriers = await get_provider_response_filters(response, request, functions, '
  'get_filter_context(request), params)\n'
  '        if barriers:\n'
  '            await provider_response_filter_handler(response, None, request, barriers, '
  'get_filter_context(request), params)\n'
  '        return response\n'
  '\n'
  '    # Streaming response\n'],
 ('                        except Exception as e:\n'
  '                            error_content = get_message_error_content(e)\n'
  "                            log.exception('Code interpreter continuation failed: %s', error_content)",
  '                        except ProviderResponseFilterError:\n'
  '                            raise\n'
  '                        except Exception as e:\n'
  '                            error_content = get_message_error_content(e)\n'
  "                            log.exception('Code interpreter continuation failed: %s', error_content)"),
 ('                                if isinstance(event, dict):\n'
  '                                    if audit_enabled:',
  '                                if barrier_functions:\n'
  '                                    event = await provider_response_filter_handler(\n'
  '                                        response, event, request, barrier_functions, filter_context, '
  'filter_extra_params\n'
  '                                    )\n'
  '                                if isinstance(event, dict):\n'
  '                                    if audit_enabled:'))

ROUTER_REPLACEMENTS = (('from pydantic import BaseModel, ConfigDict\n',
  'from pydantic import BaseModel, ConfigDict\nfrom starlette.background import BackgroundTask\n'),
 ("        'usage': convert_responses_usage_to_chat_completions(response.get('usage')) or None,\n    }",
  "        'usage': convert_responses_usage_to_chat_completions(response.get('usage')) or None,\n"
  "        **({'provider_specific_fields': response['provider_specific_fields']}\n"
  "           if 'provider_specific_fields' in response else {}),\n"
  '    }'),
 ('                stream_wrapper(r, relay),\n'
  '                status_code=r.status,\n'
  '                headers=_clean_proxy_headers(r.headers),\n'
  '            )',
  '                stream_wrapper(r, relay),\n'
  '                status_code=r.status,\n'
  '                headers=_clean_proxy_headers(r.headers),\n'
  '                background=BackgroundTask(cleanup_response, r, relay),\n'
  '            )'))

MAIN_REPLACEMENTS = (('    async def process_chat(request, form_data, user, metadata, model, tasks=None):',
  '    async def process_chat(request, form_data, user, metadata, model, tasks=None,\n'
  '                           *, response_errors_via_events=False):'),
 ('                return await process_chat_response(response, ctx)',
  "                ctx['response_errors_via_events'] = response_errors_via_events\n"
  '                return await process_chat_response(response, ctx)'),
 ('                or None,\n            )\n            if is_internal:',
  '                or None,\n'
  "                response_errors_via_events=not is_internal and not metadata.get('automation_id'),\n"
  '            )\n'
  '            if is_internal:'))

def apply(root, *, check=False):
    prepared = {}
    for relative, baseline, candidate, replacements in (
        ('utils/middleware.py', BASELINE, CANDIDATE, REPLACEMENTS),
        ('routers/openai.py', ROUTER_BASELINE, ROUTER_CANDIDATE, ROUTER_REPLACEMENTS),
        ('main.py', MAIN_BASELINE, MAIN_CANDIDATE, MAIN_REPLACEMENTS),
    ):
        path = Path(root) / relative
        source = path.read_bytes()
        digest = hashlib.sha256(source).hexdigest()
        if digest != candidate:
            if digest != baseline:
                raise RuntimeError(f'Unsupported provider-response {relative} sha256={digest}')
            for old, new in replacements:
                old, new = old.encode(), new.encode()
                if source.count(old) != 1:
                    raise RuntimeError(f'Expected one exact provider-response seam in {relative}')
                source = source.replace(old, new, 1)
            if hashlib.sha256(source).hexdigest() != candidate:
                raise RuntimeError(f'Unexpected provider-response result in {relative}')
        compile(source, str(path), 'exec')
        prepared[path] = source
    # Validate every file before any write.
    if not check:
        for path, source in prepared.items():
            if path.read_bytes() != source:
                path.write_bytes(source)
    return {'utils/middleware.py': CANDIDATE, 'routers/openai.py': ROUTER_CANDIDATE, 'main.py': MAIN_CANDIDATE}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('/app/backend/open_webui'))
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    print(json.dumps(apply(args.root, check=args.check), sort_keys=True))
