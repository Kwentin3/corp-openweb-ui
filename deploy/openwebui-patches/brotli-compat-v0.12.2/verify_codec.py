"""Regression for the actual aiohttp HTTP parser at the failing chunk boundary.

Public synthetic corpus only; no sockets, provider calls or application state.
Run with the pinned WebUI runtime: python verify_codec.py
"""
import asyncio
import hashlib
from importlib.metadata import version

import brotli
from aiohttp.client_proto import ResponseHandler
from aiohttp import compression_utils


async def main():
    # Use the unchanged C encoder; only the selected CFFI decoder is under test.
    data = b''.join((hashlib.sha256(str(i).encode()).hexdigest() + 'a' * 900 + f'{i:06d}\n').encode()
                    for i in range(8000))
    compressed = brotli.compress(data, quality=11)
    wire = b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Encoding: br\r\nTransfer-Encoding: chunked\r\n\r\n'
    for index in range(0, len(compressed), 16384):
        chunk = compressed[index:index + 16384]
        wire += f'{len(chunk):x}\r\n'.encode() + chunk + b'\r\n'
    wire += b'0\r\n\r\n'
    assert compression_utils.brotli.__name__ == 'brotlicffi', 'The native selected decoder differs'
    protocol = ResponseHandler(asyncio.get_running_loop())
    protocol.set_response_params(read_until_eof=True, auto_decompress=True, read_bufsize=65536)
    try:
        for index in range(0, len(wire), 65536):
            protocol.data_received(wire[index:index + 65536])
        _, payload = await protocol.read()
        decoded = await payload.read()
        assert decoded == data and len(decoded) == 7768000, 'Decoded HTTP content differs'
        assert version('brotlicffi') == '1.2.1.0', 'The qualified dependency version differs'
    finally:
        protocol.close()
    print('Native Brotli chunk-boundary regression passed (7768000 exact bytes, brotlicffi 1.2.1.0).')


if __name__ == '__main__':
    asyncio.run(main())
