"""Exercise the real media Event lifecycle without importing WebUI or media engines."""
from __future__ import annotations

import ast
import asyncio
from pathlib import Path
import unittest


class MediaLifecycleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / 'stage2_media_intake.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        event_class = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'Event')
        method = next(node for node in event_class.body if isinstance(node, ast.AsyncFunctionDef) and node.name == 'event')
        self.started = []
        self.namespace = {'asyncio': asyncio, '_sweeper': None,
                          'start_video_intake_reconciler': lambda: self.started.append('start')}
        module = ast.Module(body=[ast.ImportFrom(module='__future__',
            names=[ast.alias(name='annotations')], level=0), method], type_ignores=[])
        exec(compile(ast.fix_missing_locations(module), str(path), 'exec'), self.namespace)

    async def dispatch(self, name, subject='media'):
        await self.namespace['event'](None, {'subject': {'type': 'function', 'id': subject}},
                                      __event_name__=name, __id__='media')

    async def test_legacy_and_canonical_enable_keep_the_same_reconciler(self):
        for name in ('function.enable_started', 'function.enabling', 'system.startup.completed'):
            with self.subTest(name=name):
                before = len(self.started)
                await self.dispatch(name)
                self.assertEqual(len(self.started), before + 1)

    async def test_legacy_and_canonical_disable_await_owned_sweeper(self):
        for name in ('function.disable_started', 'function.disabling', 'system.shutdown.started'):
            with self.subTest(name=name):
                task = asyncio.create_task(asyncio.Event().wait())
                await asyncio.sleep(0)
                self.namespace['_sweeper'] = task
                await self.dispatch(name)
                self.assertTrue(task.cancelled())
                self.assertIsNone(self.namespace['_sweeper'])

    async def test_another_function_cannot_start_or_stop_media(self):
        for name in ('function.enable_started', 'function.enabling',
                     'function.disable_started', 'function.disabling'):
            await self.dispatch(name, subject='other')
        self.assertEqual(self.started, [])
        self.assertIsNone(self.namespace['_sweeper'])


if __name__ == '__main__':
    unittest.main()
