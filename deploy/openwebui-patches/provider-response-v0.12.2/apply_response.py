"""Apply the version-bound generic provider-response seam; no policy lives here."""
import argparse
import hashlib
import json
from pathlib import Path

BASELINE = 'd0c6eb1d111db4f977da98d14f2f0f668b828729f304469cebb9d11d8cf35201'
PREVIOUS_CANDIDATE = '9fc3dcd88fd41205ac89d2da7b2a43861e27a87c49669a98fcdcc969238f3639'
COMPLETION_PREDECESSOR = '2fde282ed365fd0aacd4bf1159f8282377a5435738eb7faa1ba42fadd7153675'
CANDIDATE = '4e5586d7218a85e59dff94c779bea07c33a3f6a3202275abd838f91c9181eee5'
ROUTER_BASELINE = '0039f04db833b705f2e64b9ed168efdcd93bb07b699a96e5ebb898f75960a829'
ROUTER_PREVIOUS_CANDIDATE = '7b6278d472896100bfabae81221842e219058c329d33bc68ff0927586a2ded5d'
ROUTER_CANDIDATE = '3f9b13e30d36156e232e63b2ac35ea2a5450f70e57c1138472d2dc05912ba6c0'
ROUTER_REPLACEMENTS = ((
    "        'usage': response.get('usage', {}),\n    }\n\n\n@router.post('/chat/completions')\nasync def generate_chat_completion(",
    "        'usage': response.get('usage', {}),\n"
    "        **({'provider_specific_fields': response['provider_specific_fields']}\n"
    "           if 'provider_specific_fields' in response else {}),\n"
    "    }\n\n\n@router.post('/chat/completions')\nasync def generate_chat_completion(",
),)
REPLACEMENTS = (('    FilterContext,\n    get_filter_context,\n    get_filter_functions,\n    process_filter_functions,\n)\nfrom open_webui.utils.json_codec import JSONCodec\n', '    FilterContext,\n    get_filter_context,\n    get_filter_functions,\n    get_function_module,\n    process_filter_functions,\n)\nfrom open_webui.utils.json_codec import JSONCodec\n'), ("        log.debug('Error running outlet filters: %s', e)\n\n\nasync def non_streaming_chat_response_handler(response, ctx):\n    request = ctx['request']\n\n", '        log.debug(\'Error running outlet filters: %s\', e)\n\n\n\nclass ProviderResponseFilterError(HTTPException):\n    """An opt-in barrier rejected a provider object before native output."""\n\n\nasync def get_provider_response_filters(response, request, filter_functions, filter_context, extra_params):\n    # Select before format restrictions or checkpoints. Predicates use the same\n    # native admin valves/signature injection as response handlers, per round.\n    barrier_functions = []\n    try:\n        for function in filter_functions:\n            module = await get_function_module(request, function.id, load_from_db=False, function=function)\n            if not callable(getattr(module, \'provider_response\', None)):\n                continue\n            enabled = True\n            if callable(getattr(module, \'provider_response_enabled\', None)):\n                enabled, _ = await process_filter_functions(\n                    request=request, filter_context=filter_context, filter_functions=[function],\n                    filter_type=\'provider_response_enabled\', form_data=extra_params[\'__body__\'],\n                    extra_params=extra_params,\n                )\n                if type(enabled) is not bool:\n                    raise ValueError(\'Provider response selection must return bool\')\n            if enabled:\n                barrier_functions.append(function)\n        return barrier_functions\n    except Exception:\n        await provider_response_filter_handler(response, None, request, [], filter_context, extra_params)\n\n\nasync def provider_response_filter_handler(response, response_data, request, barrier_functions,\n                                           filter_context, filter_extra_params):\n    try:\n        if not isinstance(response_data, dict):\n            raise ValueError(\'Unsupported provider response representation\')\n        response_data, _ = await process_filter_functions(\n            request=request,\n            filter_context=filter_context,\n            filter_functions=barrier_functions,\n            filter_type=\'provider_response\',\n            form_data=response_data,\n            extra_params=filter_extra_params,\n        )\n        if not isinstance(response_data, dict):\n            raise ValueError(\'Provider response filters must return a response object\')\n        return response_data\n    except Exception:\n        # Closing this round\'s iterator does not close the shared session.\n        # Closure through nested wrappers still requires runtime qualification.\n        iterator = getattr(response, \'body_iterator\', None)\n        if hasattr(iterator, \'aclose\'):\n            try:\n                await iterator.aclose()\n            except Exception:\n                log.warning(\'Provider response filter: upstream iterator cleanup failed\')\n        raise ProviderResponseFilterError(\n            status_code=503, detail=\'Provider response rejected by a response filter.\'\n        ) from None\n\n\nasync def non_streaming_chat_response_handler(response, ctx):\n    request = ctx[\'request\']\n\n'), ("    event_emitter = ctx['event_emitter']\n\n    response, response_data = get_response_data(response)\n    if response_data is None:\n        return response\n\n    chat_id = metadata.get('chat_id') or ''\n    save_to_chat = is_saved_chat_id(chat_id)\n    continuing = bool(metadata.get('assistant_message_id'))\n", "    event_emitter = ctx['event_emitter']\n\n    response, response_data = get_response_data(response)\n    filter_functions = (\n        await get_filter_functions(request, ctx['model'], metadata.get('filter_ids', [])) if ENABLE_FUNCTIONS else []\n    )\n    filter_context = get_filter_context(request)\n    filter_extra_params = {\n        '__body__': ctx['form_data'], '__metadata__': metadata,\n        '__response_status__': getattr(response, 'status_code', 200), '__request__': request,\n        '__user__': user.model_dump() if isinstance(user, UserModel) else {},\n        '__model__': ctx['model'], '__event_emitter__': event_emitter,\n        '__event_call__': ctx['event_caller'],\n    }\n    barrier_functions = await get_provider_response_filters(\n        response, request, filter_functions, filter_context, filter_extra_params\n    )\n    if barrier_functions:\n        original_data = JSONCodec.dumps(response_data) if isinstance(response, JSONResponse) else None\n        if isinstance(response, JSONResponse):\n            try:\n                response_data = JSONCodec.loads(response.body)\n            except JSONCodec.JSONDecodeError:\n                response_data = None\n        response_data = await provider_response_filter_handler(\n            response, response_data, request, barrier_functions, filter_context, filter_extra_params,\n        )\n        if isinstance(response, JSONResponse):\n            if JSONCodec.dumps(response_data) != original_data:\n                # Keep the response, status, raw duplicate headers and background.\n                response.body = response.render(response_data)\n                response.headers['content-length'] = str(len(response.body))\n        else:\n            response = response_data\n\n    if response_data is None:\n        return response\n    chat_id = metadata.get('chat_id') or ''\n    save_to_chat = is_saved_chat_id(chat_id)\n    continuing = bool(metadata.get('assistant_message_id'))\n"), ("        # Handle as a background task\n        async def response_handler(response, events):\n            filter_context = FilterContext()\n            tag_scan_positions = {}\n            tag_boundary_positions = {}\n            response_stream_task_id = metadata.get('task_id') or metadata.get('message_id')\n", "        # Handle as a background task\n        async def response_handler(response, events):\n            filter_context = FilterContext()\n            provider_response_barrier_selected = False\n            tag_scan_positions = {}\n            tag_boundary_positions = {}\n            response_stream_task_id = metadata.get('task_id') or metadata.get('message_id')\n"), ('                        )\n\n                async def stream_body_handler(response, form_data):\n                    nonlocal usage\n                    nonlocal finish_reason\n                    nonlocal output\n', '                        )\n\n                async def stream_body_handler(response, form_data):\n                    nonlocal provider_response_barrier_selected\n                    nonlocal usage\n                    nonlocal finish_reason\n                    nonlocal output\n'), ("                        )\n                        await save_current_response_stream(stream_output)\n\n                    filter_extra_params = {'__body__': form_data, **extra_params} if filter_functions else None\n\n                    async for line in response.body_iterator:\n                        line = line.decode('utf-8', 'replace') if isinstance(line, bytes) else line\n", "                        )\n                        await save_current_response_stream(stream_output)\n\n                    filter_extra_params = {\n                        '__body__': form_data,\n                        '__response_status__': response.status_code,\n                        **extra_params,\n                    }\n                    barrier_functions = await get_provider_response_filters(\n                        response, request, filter_functions, filter_context, filter_extra_params\n                    )\n                    provider_response_barrier_selected = bool(barrier_functions)\n                    if barrier_functions and response.headers.get('content-type', '').split(';', 1)[0].lower() != 'text/event-stream':\n                        await provider_response_filter_handler(\n                            response, None, request, barrier_functions, filter_context, filter_extra_params\n                        )\n\n                    async for line in response.body_iterator:\n                        line = line.decode('utf-8', 'replace') if isinstance(line, bytes) else line\n"), ('                        # Skip empty lines\n                        if not data or data.isspace():\n                            continue\n\n                        # "data:" is the prefix for each event\n                        if not data.startswith(\'data:\'):\n', '                        # Skip empty lines\n                        if not data or data.isspace():\n                            continue\n\n                        if barrier_functions:\n                            # Qualify the existing line seam; do not parse/reassemble SSE.\n                            frame = line.rstrip(\'\\r\\n\') if isinstance(line, str) else None\n                            if frame is None or \'\\r\' in frame or \'\\n\' in frame or not frame.startswith(\n                                (\'data:\', \':\', \'event:\', \'id:\', \'retry:\')\n                            ):\n                                await provider_response_filter_handler(\n                                    response, None, request, barrier_functions, filter_context, filter_extra_params\n                                )\n                            if not frame.startswith(\'data:\') or not frame[5:].strip() or frame[5:].strip() == \'[DONE]\':\n                                continue\n\n                        # "data:" is the prefix for each event\n                        if not data.startswith(\'data:\'):\n'), ('                        data = data[5:].strip()\n\n                        try:\n                            data = JSONCodec.loads(data)\n\n                            if filter_functions:\n                                data, _ = await process_filter_functions(\n', '                        data = data[5:].strip()\n\n                        try:\n                            try:\n                                data = JSONCodec.loads(data)\n                            except JSONCodec.JSONDecodeError:\n                                if barrier_functions:\n                                    await provider_response_filter_handler(\n                                        response, None, request, barrier_functions, filter_context, filter_extra_params\n                                    )\n                                raise\n\n                            if barrier_functions:\n                                data = await provider_response_filter_handler(\n                                    response, data, request, barrier_functions, filter_context, filter_extra_params\n                                )\n\n                            if filter_functions:\n                                data, _ = await process_filter_functions(\n'), ("                                            'data': data,\n                                        }\n                                    )\n                        except (asyncio.CancelledError, KeyboardInterrupt):\n                            raise\n                        except Exception as e:\n                            done = 'data: [DONE]' in line\n", "                                            'data': data,\n                                        }\n                                    )\n                        except (asyncio.CancelledError, KeyboardInterrupt, ProviderResponseFilterError):\n                            raise\n                        except Exception as e:\n                            done = 'data: [DONE]' in line\n"), ("                if base_system_prompt is None:\n                    system_message = get_system_message(form_data['messages'])\n                    base_system_prompt = get_content_from_message(system_message) if system_message else None\n\n                async def emit_output():\n                    # Channels publish whole messages; Continue can merge into the preceding item.\n", "                if base_system_prompt is None:\n                    system_message = get_system_message(form_data['messages'])\n                    base_system_prompt = get_content_from_message(system_message) if system_message else None\n\n                async def checkpoint_accepted_tool_output():\n                    if not provider_response_barrier_selected:\n                        return\n                    # Reuse Chats' merge/transaction owner; never finish this turn here.\n                    saved = await Chats.upsert_message_to_chat_by_id_and_message_id(\n                        metadata['chat_id'], metadata['message_id'],\n                        {'done': False, 'output': full_output()},\n                    ) if save_to_chat else None\n                    # The native owner returns None on missing chat or DB failure.\n                    if saved is None:\n                        raise ProviderResponseFilterError(\n                            status_code=503,\n                            detail='Tool progress could not be saved. The tool may have acted; do not retry automatically.',\n                        )\n\n                async def emit_output():\n                    # Channels publish whole messages; Continue can merge into the preceding item.\n"), ("                        for tool_call in response_tool_calls\n                        if tool_call.get('function', {}).get('name') == 'delegate_task'\n                    ]\n                    tool_results = {}\n                    for tool_call in response_tool_calls:\n                        if tool_call.get('function', {}).get('name') != 'delegate_task':\n", "                        for tool_call in response_tool_calls\n                        if tool_call.get('function', {}).get('name') == 'delegate_task'\n                    ]\n                    if provider_response_barrier_selected and not save_to_chat:\n                        raise ProviderResponseFilterError(\n                            status_code=503, detail='Protected server tool execution requires saved chat history.'\n                        )\n                    tool_results = {}\n                    for tool_call in response_tool_calls:\n                        if tool_call.get('function', {}).get('name') != 'delegate_task':\n"), ("                                item['status'] = result_status_by_call_id.get(call_id, 'completed')\n                                item['arguments'] = tc.get('function', {}).get('arguments', '{}')\n                                break\n\n                    # Emit citation sources to the frontend for display\n                    if citations_enabled:\n", "                                item['status'] = result_status_by_call_id.get(call_id, 'completed')\n                                item['arguments'] = tc.get('function', {}).get('arguments', '{}')\n                                break\n\n                    await checkpoint_accepted_tool_output()\n\n                    # Emit citation sources to the frontend for display\n                    if citations_enabled:\n"), ("                                    prior_output.pop()\n                            output = []\n                            output_start = len(prior_output)\n                            response_usage = await stream_body_handler(res, new_form_data)\n                        elif getattr(res, 'status_code', 200) >= 400:\n                            await emit_message_error(get_message_error_content(get_response_error_detail(res)))\n                            break\n                        else:\n                            break\n                    except Exception as e:\n                        error_content = get_message_error_content(e)\n                        log.exception('Tool-call continuation failed: %s', error_content)\n", "                                    prior_output.pop()\n                            output = []\n                            output_start = len(prior_output)\n                            try:\n                                response_usage = await stream_body_handler(res, new_form_data)\n                            except ProviderResponseFilterError:\n                                if res.background:\n                                    try:\n                                        await res.background()\n                                    except Exception:\n                                        log.warning('Provider response filter: continuation cleanup failed')\n                                raise\n                        elif getattr(res, 'status_code', 200) >= 400:\n                            await emit_message_error(get_message_error_content(get_response_error_detail(res)))\n                            break\n                        else:\n                            break\n                    except ProviderResponseFilterError:\n                        raise\n                    except Exception as e:\n                        error_content = get_message_error_content(e)\n                        log.exception('Tool-call continuation failed: %s', error_content)\n"), ("                    retries = 0\n\n                    while output and output[-1].get('type') == 'open_webui:code_interpreter' and retries < MAX_RETRIES:\n                        await event_emitter(\n                            {\n                                'type': 'chat:completion',\n", "                    retries = 0\n\n                    while output and output[-1].get('type') == 'open_webui:code_interpreter' and retries < MAX_RETRIES:\n                        if provider_response_barrier_selected and not save_to_chat:\n                            raise ProviderResponseFilterError(\n                                status_code=503, detail='Protected server tool execution requires saved chat history.'\n                            )\n                        await event_emitter(\n                            {\n                                'type': 'chat:completion',\n"), ("\n                        ci_item['output'] = ci_output\n                        ci_item['status'] = 'completed'\n\n                        output.append(\n                            {\n", "\n                        ci_item['output'] = ci_output\n                        ci_item['status'] = 'completed'\n                        await checkpoint_accepted_tool_output()\n\n                        output.append(\n                            {\n"), ("                            )\n\n                            if isinstance(res, StreamingResponse):\n                                await stream_body_handler(res, new_form_data)\n                            elif getattr(res, 'status_code', 200) >= 400:\n                                await emit_message_error(get_message_error_content(get_response_error_detail(res)))\n                                break\n                            else:\n                                break\n                        except Exception as e:\n                            error_content = get_message_error_content(e)\n                            log.exception('Code interpreter continuation failed: %s', error_content)\n", "                            )\n\n                            if isinstance(res, StreamingResponse):\n                                try:\n                                    await stream_body_handler(res, new_form_data)\n                                except ProviderResponseFilterError:\n                                    if res.background:\n                                        try:\n                                            await res.background()\n                                        except Exception:\n                                            log.warning('Provider response filter: continuation cleanup failed')\n                                    raise\n                            elif getattr(res, 'status_code', 200) >= 400:\n                                await emit_message_error(get_message_error_content(get_response_error_detail(res)))\n                                break\n                            else:\n                                break\n                        except ProviderResponseFilterError:\n                            raise\n                        except Exception as e:\n                            error_content = get_message_error_content(e)\n                            log.exception('Code interpreter continuation failed: %s', error_content)\n"), ("                }\n                await outlet_filter_handler(ctx)\n                await background_tasks_handler(ctx)\n            except asyncio.CancelledError:\n                log.warning('Task was cancelled!')\n\n", "                }\n                await outlet_filter_handler(ctx)\n                await background_tasks_handler(ctx)\n            except ProviderResponseFilterError:\n                try:\n                    await clear_response_stream(request.app.state.redis, response_stream_task_id)\n                except Exception:\n                    log.warning('Provider response filter: response stream cleanup failed')\n                raise\n            except asyncio.CancelledError:\n                log.warning('Task was cancelled!')\n\n"), ('                message = {}\n                outlet_task = None\n                filter_context = FilterContext()\n                outlet_enabled = ENABLE_API_OUTLET_FILTERS and bool(filter_functions)\n                if ENABLE_API_OUTLET_FILTERS and not outlet_enabled:\n                    try:\n', "                message = {}\n                outlet_task = None\n                filter_context = FilterContext()\n                filter_extra_params = {\n                    '__body__': form_data,\n                    '__response_status__': response.status_code,\n                    **extra_params,\n                }\n                barrier_functions = await get_provider_response_filters(\n                    response, request, filter_functions, filter_context, filter_extra_params\n                )\n                if barrier_functions and response.headers.get('content-type', '').split(';', 1)[0].lower() != 'text/event-stream':\n                    await provider_response_filter_handler(\n                        response, None, request, barrier_functions, filter_context, filter_extra_params\n                    )\n                outlet_enabled = ENABLE_API_OUTLET_FILTERS and bool(filter_functions)\n                if ENABLE_API_OUTLET_FILTERS and not outlet_enabled:\n                    try:\n"), ("                        yield wrap_item(JSONCodec.dumps(event))\n\n                async for data in original_generator:\n                    if filter_functions:\n                        line = data.decode('utf-8', 'replace') if isinstance(data, bytes) else data\n                        if isinstance(line, str) and line.startswith('data:'):\n", "                        yield wrap_item(JSONCodec.dumps(event))\n\n                async for data in original_generator:\n                    if barrier_functions:\n                        line = data.decode('utf-8', 'replace') if isinstance(data, bytes) else data\n                        frame = line.rstrip('\\r\\n') if isinstance(line, str) else None\n                        if frame is None or '\\r' in frame or '\\n' in frame or (\n                            frame.strip() and not frame.startswith(('data:', ':', 'event:', 'id:', 'retry:'))\n                        ):\n                            await provider_response_filter_handler(\n                                response, None, request, barrier_functions, filter_context, filter_extra_params\n                            )\n                    if filter_functions:\n                        line = data.decode('utf-8', 'replace') if isinstance(data, bytes) else data\n                        if isinstance(line, str) and line.startswith('data:'):\n"), ('                                except JSONCodec.JSONDecodeError:\n                                    event = None\n\n                                if isinstance(event, dict):\n                                    event, _ = await process_filter_functions(\n                                        request=request,\n', '                                except JSONCodec.JSONDecodeError:\n                                    event = None\n\n                                if barrier_functions:\n                                    event = await provider_response_filter_handler(\n                                        response, event, request, barrier_functions, filter_context, filter_extra_params\n                                    )\n                                if isinstance(event, dict):\n                                    event, _ = await process_filter_functions(\n                                        request=request,\n'), ("        content_type in response.headers['Content-Type']\n        for content_type in ['text/event-stream', 'application/x-ndjson']\n    ):\n        return response\n\n    # Streaming response\n", "        content_type in response.headers['Content-Type']\n        for content_type in ['text/event-stream', 'application/x-ndjson']\n    ):\n        request = ctx['request']\n        functions = await get_filter_functions(request, ctx['model'], ctx['metadata'].get('filter_ids', [])) if ENABLE_FUNCTIONS else []\n        params = {'__body__': ctx['form_data'], '__metadata__': ctx['metadata'],\n                  '__request__': request, '__user__': ctx['user'].model_dump(), '__model__': ctx['model']}\n        barriers = await get_provider_response_filters(response, request, functions, get_filter_context(request), params)\n        if barriers:\n            await provider_response_filter_handler(response, None, request, barriers, get_filter_context(request), params)\n        return response\n\n    # Streaming response\n"))

MAIN_BASELINE = '72b5a4e804ea01930df40e56fa75b904c93601d952f197508ceb70b81feadbf3'
MAIN_CANDIDATE = '551ddf470927a5679c3f4367e49e5a1c97474ceacc3821ec68d3b0a7e87b3851'
REFINEMENTS = (('async def get_provider_response_filters(response, request, filter_functions, filter_context, '
  'extra_params):\n'
  '    # Select before format restrictions or checkpoints. Predicates use the same\n'
  '    # native admin valves/signature injection as response handlers, per round.\n'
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
  '                barrier_functions.append(function)\n'
  '        return barrier_functions\n'
  '    except Exception:\n'
  '        await provider_response_filter_handler(response, None, request, [], filter_context, '
  'extra_params)\n',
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
  "                    if (extra_params.get('__provider_response_completion__') != 'server-tools-v1'\n"
  "                            or not callable(getattr(module, 'provider_response_complete', None))):\n"
  "                        raise ValueError('Protected stream completion is unavailable')\n"
  '                barrier_functions.append(function)\n'
  '        return barrier_functions\n'
  '    except Exception:\n'
  '        await provider_response_filter_handler(response, None, request, [], filter_context, '
  'extra_params)\n'),
 ('async def provider_response_filter_handler(response, response_data, request, barrier_functions,\n'
  '                                           filter_context, filter_extra_params):\n'
  '    try:\n'
  '        if not isinstance(response_data, dict):\n'
  "            raise ValueError('Unsupported provider response representation')\n"
  '        response_data, _ = await process_filter_functions(\n'
  '            request=request,\n'
  '            filter_context=filter_context,\n'
  '            filter_functions=barrier_functions,\n'
  "            filter_type='provider_response',\n"
  '            form_data=response_data,\n'
  '            extra_params=filter_extra_params,\n'
  '        )\n'
  '        if not isinstance(response_data, dict):\n'
  "            raise ValueError('Provider response filters must return a response object')\n"
  '        return response_data\n'
  '    except Exception:\n'
  "        # Closing this round's iterator does not close the shared session.\n"
  '        # Closure through nested wrappers still requires runtime qualification.\n'
  "        iterator = getattr(response, 'body_iterator', None)\n"
  "        if hasattr(iterator, 'aclose'):\n"
  '            try:\n'
  '                await iterator.aclose()\n'
  '            except Exception:\n'
  "                log.warning('Provider response filter: upstream iterator cleanup failed')\n"
  '        raise ProviderResponseFilterError(\n'
  "            status_code=503, detail='Provider response rejected by a response filter.'\n"
  '        ) from None\n',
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
  '        if isinstance(exc, HTTPException):\n'
  '            raise ProviderResponseFilterError(status_code=exc.status_code, detail=exc.detail) from None\n'
  '        raise ProviderResponseFilterError(\n'
  "            status_code=503, detail='Provider response rejected by a response filter.'\n"
  '        ) from None\n'),
 ('                    filter_extra_params = {\n'
  "                        '__body__': form_data,\n"
  "                        '__response_status__': response.status_code,\n"
  '                        **extra_params,\n'
  '                    }',
  '                    filter_extra_params = {\n'
  "                        '__body__': form_data,\n"
  "                        '__response_status__': response.status_code,\n"
  '                        **extra_params,\n'
  "                        '__provider_response_completion__': None if DETECT_CODE_INTERPRETER else "
  "'server-tools-v1',\n"
  '                    }'),
 ('                    # Responses API path: extract function_call items from output\n'
  '                    if not response_tool_calls and output:\n'
  '                        # Collect call_ids that already have results,\n'
  "                        # including those from prior_output so we don't\n"
  '                        # re-process tool calls from a previous turn.\n'
  '                        handled_call_ids = {\n'
  "                            item.get('call_id')\n"
  '                            for item in (prior_output + output)\n'
  "                            if item.get('type') == 'function_call_output'\n"
  '                        }\n'
  '                        responses_api_tool_calls = []\n'
  '                        for item in output:\n'
  "                            call_id = item.get('call_id') or item.get('id') or output_id('fc')\n"
  "                            if item.get('type') == 'function_call' and call_id not in handled_call_ids:\n"
  "                                arguments = item.get('arguments', '{}')\n"
  '                                responses_api_tool_calls.append(\n'
  '                                    {\n'
  "                                        'id': call_id,\n"
  "                                        'index': len(responses_api_tool_calls),\n"
  "                                        'function': {\n"
  "                                            'name': item.get('name', ''),\n"
  "                                            'arguments': (\n"
  '                                                arguments if isinstance(arguments, str) else '
  'JSONCodec.dumps(arguments)\n'
  '                                            ),\n'
  '                                        },\n'
  '                                    }\n'
  '                                )\n'
  '                        if responses_api_tool_calls:\n'
  '                            tool_calls.append(_split_tool_calls(responses_api_tool_calls))\n'
  '\n',
  ''),
 ('                        tool_calls.append(_split_tool_calls(response_tool_calls))\n', ''),
 ('                    await flush_pending_delta_data()\n\n                    if output:\n',
  '                    await flush_pending_delta_data()\n'
  '\n'
  '                    if response_tool_calls:\n'
  '                        tool_calls.append(_split_tool_calls(response_tool_calls))\n'
  '                    # Responses API path: extract function_call items from output\n'
  '                    if not response_tool_calls and output:\n'
  '                        # Collect call_ids that already have results,\n'
  "                        # including those from prior_output so we don't\n"
  '                        # re-process tool calls from a previous turn.\n'
  '                        handled_call_ids = {\n'
  "                            item.get('call_id')\n"
  '                            for item in (prior_output + output)\n'
  "                            if item.get('type') == 'function_call_output'\n"
  '                        }\n'
  '                        responses_api_tool_calls = []\n'
  '                        for item in output:\n'
  "                            call_id = item.get('call_id') or item.get('id') or output_id('fc')\n"
  "                            if item.get('type') == 'function_call' and call_id not in handled_call_ids:\n"
  "                                arguments = item.get('arguments', '{}')\n"
  '                                responses_api_tool_calls.append(\n'
  '                                    {\n'
  "                                        'id': call_id,\n"
  "                                        'index': len(responses_api_tool_calls),\n"
  "                                        'function': {\n"
  "                                            'name': item.get('name', ''),\n"
  "                                            'arguments': (\n"
  '                                                arguments if isinstance(arguments, str) else '
  'JSONCodec.dumps(arguments)\n'
  '                                            ),\n'
  '                                        },\n'
  '                                    }\n'
  '                                )\n'
  '                        if responses_api_tool_calls:\n'
  '                            tool_calls.append(_split_tool_calls(responses_api_tool_calls))\n'
  '\n'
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
  '                    if output:\n'),
 ('                finally:\n'
  '                    if response.background:\n'
  '                        await response.background()\n',
  '                finally:\n'
  '                    background = response.background\n'
  '                    response.background = None\n'
  '                    if background:\n'
  '                        await background()\n'),
 ('                async def save_cancelled_state():\n'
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
  "                    await event_emitter({'type': 'chat:tasks:cancel', 'data': {'output': "
  'cancelled_output}})\n'
  '                    if save_to_chat:\n'
  '                        await Chats.upsert_message_to_chat_by_id_and_message_id(\n'
  "                            metadata['chat_id'],\n"
  "                            metadata['message_id'],\n"
  '                            {\n'
  "                                'done': True,\n"
  "                                'output': cancelled_output,\n"
  '                            },\n'
  '                        )\n'
  '                    await clear_response_stream(request.app.state.redis, response_stream_task_id)\n'
  '\n',
  ''),
 ('            async def emit_message_error(error_content):',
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
  '            async def emit_message_error(error_content):'),
 ('                    await asyncio.shield(save_cancelled_state())',
  '                    saved = await asyncio.shield(save_partial_state())\n'
  '                    if saved is not None:\n'
  "                        await event_emitter({'type': 'chat:tasks:cancel', 'data': {'output': "
  "saved['output']}})\n"
  '                        await clear_response_stream(request.app.state.redis, response_stream_task_id)'),
 ('            except ProviderResponseFilterError:\n'
  '                try:\n'
  '                    await clear_response_stream(request.app.state.redis, response_stream_task_id)\n'
  '                except Exception:\n'
  "                    log.warning('Provider response filter: response stream cleanup failed')\n"
  '                raise\n',
  '            except ProviderResponseFilterError as exc:\n'
  "                if not (ctx.get('response_errors_via_events') is True and save_to_chat and "
  'event_emitter):\n'
  '                    try:\n'
  '                        await clear_response_stream(request.app.state.redis, response_stream_task_id)\n'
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
  '                        await clear_response_stream(request.app.state.redis, response_stream_task_id)\n'
  '                    except Exception:\n'
  "                        log.warning('Committed partial response stream could not be cleared')\n"
  '                else:\n'
  "                    log.error('Admitted partial output was not saved')\n"
  '                return\n'),
 ('                    await Chats.upsert_message_to_chat_by_id_and_message_id(\n'
  "                        metadata['chat_id'],\n"
  "                        metadata['message_id'],\n"
  '                        {\n'
  "                            'done': True,\n"
  "                            'output': current_output,\n"
  "                            **({'usage': usage} if usage else {}),\n"
  '                        },\n'
  '                    )\n',
  '                    saved_chat = await Chats.upsert_message_to_chat_by_id_and_message_id(\n'
  "                        metadata['chat_id'],\n"
  "                        metadata['message_id'],\n"
  '                        {\n'
  "                            'done': True,\n"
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
  "                        raise HTTPException(status_code=503, detail='Final response was not saved')\n"),
 ('            if response.background is not None:\n'
  '                await response.background()\n'
  '\n'
  '        return await response_handler(response, events)',
  '            finally:\n'
  '                background = response.background\n'
  '                response.background = None\n'
  '                if background is not None:\n'
  '                    await background()\n'
  '\n'
  '        return await response_handler(response, events)'),
 ('                            try:\n'
  '                                response_usage = await stream_body_handler(res, new_form_data)\n'
  '                            except ProviderResponseFilterError:\n'
  '                                if res.background:\n'
  '                                    try:\n'
  '                                        await res.background()\n'
  '                                    except Exception:\n'
  "                                        log.warning('Provider response filter: continuation cleanup "
  "failed')\n"
  '                                raise\n',
  '                            response = res\n'
  '                            try:\n'
  '                                response_usage = await stream_body_handler(res, new_form_data)\n'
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
  '                                    await background()\n'),
 ('                                try:\n'
  '                                    await stream_body_handler(res, new_form_data)\n'
  '                                except ProviderResponseFilterError:\n'
  '                                    if res.background:\n'
  '                                        try:\n'
  '                                            await res.background()\n'
  '                                        except Exception:\n'
  "                                            log.warning('Provider response filter: continuation cleanup "
  "failed')\n"
  '                                    raise\n',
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
  '                                        await background()\n'))
REFINEMENTS += (('from starlette.responses import JSONResponse, Response, StreamingResponse\n',
  'from starlette.background import BackgroundTask\n'
  'from starlette.responses import JSONResponse, Response, StreamingResponse\n'),
 ('        if isinstance(exc, HTTPException):\n'
  '            raise ProviderResponseFilterError(status_code=exc.status_code, detail=exc.detail) from None\n',
  "        background = getattr(response, 'background', None)\n"
  '        if background is not None:\n'
  '            response.background = None\n'
  '            try:\n'
  '                await background()\n'
  '            except Exception:\n'
  "                log.warning('Provider response filter: upstream response cleanup failed')\n"
  '        if isinstance(exc, HTTPException):\n'
  '            raise ProviderResponseFilterError(status_code=exc.status_code, detail=exc.detail) from '
  'None\n'),
 ('        # Fallback to the original response\n'
  '        async def stream_wrapper(original_generator, events):\n',
  '        # Fallback to the original response\n'
  '        async def run_response_background():\n'
  '            # The same response callback is owned by both stream finally and\n'
  "            # ASGI's background path, including an unstarted outer iterator.\n"
  '            background = response.background\n'
  '            response.background = None\n'
  '            if background is not None:\n'
  '                await background()\n'
  '\n'
  '        async def stream_wrapper(original_generator, events):\n'),
 ("                yield 'data: [DONE]\\n\\n'\n"
  '\n'
  '        return StreamingResponse(\n'
  '            stream_wrapper(response.body_iterator, events),\n'
  '            headers=dict(response.headers),\n'
  '            background=response.background,\n'
  '        )\n',
  "                yield 'data: [DONE]\\n\\n'\n"
  '            finally:\n'
  '                try:\n'
  "                    if hasattr(original_generator, 'aclose'):\n"
  '                        await original_generator.aclose()\n'
  '                finally:\n'
  '                    await run_response_background()\n'
  '\n'
  '        return StreamingResponse(\n'
  '            stream_wrapper(response.body_iterator, events),\n'
  '            headers=dict(response.headers),\n'
  '            background=BackgroundTask(run_response_background),\n'
  '        )\n'))
ROUTER_REFINEMENTS = (('from pydantic import BaseModel, ConfigDict\n',
  'from pydantic import BaseModel, ConfigDict\nfrom starlette.background import BackgroundTask\n'),
 ('                stream_wrapper(r),\n'
  '                status_code=r.status,\n'
  '                headers=_clean_proxy_headers(r.headers),\n'
  '            )\n',
  '                stream_wrapper(r),\n'
  '                status_code=r.status,\n'
  '                headers=_clean_proxy_headers(r.headers),\n'
  '                background=BackgroundTask(cleanup_response, r),\n'
  '            )\n'))
CLIENT_STREAM_REFINEMENTS = (
    ("extra_params.get('__provider_response_completion__') != 'server-tools-v1'",
     "extra_params.get('__provider_response_completion__') not in ('server-tools-v1', 'client-tools-v1')"),
    ("                    '__response_status__': response.status_code,\n"
     "                    **extra_params,\n"
     "                }\n"
     "                barrier_functions = await get_provider_response_filters(",
     "                    '__response_status__': response.status_code,\n"
     "                    **extra_params,\n"
     "                    # This branch returns caller-owned tools and never executes them.\n"
     "                    # Its EOF finalizer is separate from the server tool loop.\n"
     "                    '__provider_response_completion__': 'client-tools-v1',\n"
     "                }\n"
     "                barrier_functions = await get_provider_response_filters("),
    ("                async for data in original_generator:\n"
     "                    if barrier_functions:",
     "                done_frame = None\n"
     "                async for data in original_generator:\n"
     "                    if barrier_functions:"),
    ("            try:\n"
     "                message = {}\n"
     "                outlet_task = None\n",
     "            upstream_closed_by_filter = False\n"
     "            try:\n"
     "                message = {}\n"
     "                outlet_task = None\n"),
    ("                    if filter_functions:\n"
     "                        line = data.decode('utf-8', 'replace') if isinstance(data, bytes) else data\n",
     "                        if done_frame is not None and frame.strip() and not frame.startswith(':'):\n"
     "                            await provider_response_filter_handler(\n"
     "                                response, None, request, barrier_functions, filter_context, filter_extra_params\n"
     "                            )\n"
     "                        if frame.startswith('data:') and frame[5:].strip() == '[DONE]':\n"
     "                            # Read through EOF before releasing the native transport terminator.\n"
     "                            done_frame = data\n"
     "                            continue\n"
     "                    if filter_functions:\n"
     "                        line = data.decode('utf-8', 'replace') if isinstance(data, bytes) else data\n"),
    ("                if outlet_task is not None:\n"
     "                    await asyncio.shield(outlet_task)\n",
     "                if barrier_functions:\n"
     "                    filter_extra_params['__provider_response_pending_effects__'] = False\n"
     "                    await provider_response_filter_handler(\n"
     "                        response, {}, request, barrier_functions, filter_context,\n"
     "                        filter_extra_params, filter_type='provider_response_complete',\n"
     "                    )\n"
     "                    if done_frame is not None:\n"
     "                        if outlet_enabled and message and outlet_task is None:\n"
     "                            ctx['assistant_message'] = message\n"
     "                            outlet_task = asyncio.create_task(outlet_filter_handler(ctx))\n"
     "                        yield done_frame\n"
     "                if outlet_task is not None:\n"
     "                    await asyncio.shield(outlet_task)\n"),
    ("            except Exception as e:\n"
     "                log.exception('Chat completion stream failed mid-response: %s', e)\n",
     "            except Exception as e:\n"
     "                upstream_closed_by_filter = isinstance(e, ProviderResponseFilterError)\n"
     "                log.exception('Chat completion stream failed mid-response: %s', e)\n"),
    ("                    if hasattr(original_generator, 'aclose'):\n",
     "                    if not upstream_closed_by_filter and hasattr(original_generator, 'aclose'):\n"),
)
REFINEMENTS += CLIENT_STREAM_REFINEMENTS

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
            completion_predecessor = relative == 'utils/middleware.py' and digest == COMPLETION_PREDECESSOR
            previous = ((relative == 'utils/middleware.py' and digest == PREVIOUS_CANDIDATE)
                        or (relative == 'routers/openai.py' and digest == ROUTER_PREVIOUS_CANDIDATE))
            if digest != baseline and not previous and not completion_predecessor:
                raise RuntimeError(f'Unsupported provider-response {relative} sha256={digest}')
            refinements = (REFINEMENTS if relative == 'utils/middleware.py' else
                           ROUTER_REFINEMENTS if relative == 'routers/openai.py' else ())
            steps = (CLIENT_STREAM_REFINEMENTS if completion_predecessor else
                     (() if previous else replacements) + refinements)
            for old, new in steps:
                old, new = old.encode(), new.encode()
                if source.count(old) != 1:
                    raise RuntimeError(f'Expected one exact provider-response seam in {relative}')
                source = source.replace(old, new, 1)
            if hashlib.sha256(source).hexdigest() != candidate:
                raise RuntimeError(f'Unexpected provider-response result in {relative}')
        compile(source, str(path), 'exec')
        prepared[path] = source
    # Validate all package files before writing any; a drifted router cannot leave
    # an otherwise unmodified baseline with only half the package installed.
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
