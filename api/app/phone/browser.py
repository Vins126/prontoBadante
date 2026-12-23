"""The simulated call of the demo: a page of the site instead of a phone (#112).

The page sends and receives the same pieces as Asterisk, one for each WebSocket message (one byte of
kind, then the content), and this passes them on. The conversation cannot tell the difference.
Only for the demo: there is no real number behind it and whoever opens the page can call.
"""

import asyncio
import json
import secrets
from collections.abc import Sequence
from functools import partial

from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed
from websockets.typing import Origin

from app.phone.line import AUDIO_PORT, Line

PAGES_PORT = 8090
_HANGUP, _ID = 0x00, 0x01
_LONGEST = 3200  # 0.2 seconds of sound


async def browser_call(line: Line, audio_port: int, page: ServerConnection) -> None:
    call_id = "0" + "".join(secrets.choice("0123456789") for _ in range(11)) + "f" * 20
    reader, writer = await asyncio.open_connection("127.0.0.1", audio_port)

    def send(kind: int, content: bytes = b"") -> None:
        writer.write(bytes([kind]) + len(content).to_bytes(2) + content)

    async def from_page() -> None:
        async for piece in page:
            # Never an id: the page cannot choose the number the call seems to come from.
            if isinstance(piece, str) or not 1 < len(piece) <= _LONGEST + 1:
                continue
            if piece[:1] in (b"\x03", b"\x10"):
                send(piece[0], piece[1:])
                await writer.drain()

    send(_ID, bytes.fromhex(call_id))
    listening = asyncio.create_task(from_page())
    try:
        while True:
            head = await reader.readexactly(3)
            content = await reader.readexactly(int.from_bytes(head[1:]))
            if head[0] == _HANGUP:
                person = line.goes_to_person(call_id)
                await page.send(json.dumps({"next": "person" if person else "end"}))
                return
            await page.send(head[:1] + content)
    except (asyncio.IncompleteReadError, ConnectionError, ConnectionClosed):
        pass  # one of the two hung up
    finally:
        listening.cancel()
        await asyncio.gather(listening, return_exceptions=True)
        writer.close()


async def serve_pages(line: Line, host: str, origins: Sequence[str]) -> None:
    """Only for pages of our site: any other one is refused by the browser's `Origin`."""
    async with serve(
        partial(browser_call, line, AUDIO_PORT),
        host,
        PAGES_PORT,
        origins=[Origin(origin) for origin in origins],
        max_size=_LONGEST + 1,
        compression=None,
    ) as server:
        await server.serve_forever()
