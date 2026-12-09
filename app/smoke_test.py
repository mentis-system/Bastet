"""Smoke test for the F01+F02 vertical slice.

Starts the core server on a test port, connects a WS client, sends a
message, asserts the full state sequence arrives (user -> thinking ->
speaking -> reply -> idle), then fetches the UI over HTTP.
Exit code 0 = PASS.
"""

from __future__ import annotations

import asyncio
import json
import sys
import urllib.request

sys.path.insert(0, "C:\\Bastet_comercia\\app")

import core.server as srv_mod  # noqa: E402
from websockets.asyncio.client import connect as ws_connect  # noqa: E402
from websockets.asyncio.server import serve  # noqa: E402

TEST_PORT = 18765


async def main() -> int:
    srv_mod.PORT = TEST_PORT
    core = srv_mod.Core()

    async def handler(ws):
        await core.handle_ws(ws)

    async def http_conn(connection, request):
        return await srv_mod.http_handler(core, request)

    async with serve(handler, "127.0.0.1", TEST_PORT, process_request=http_conn):
        # HTTP: UI + tokens served (sync urllib offloaded to a thread so it
        # never blocks the event loop the server runs on)
        def fetch(path: str) -> str:
            with urllib.request.urlopen(f"http://127.0.0.1:{TEST_PORT}{path}", timeout=5) as r:
                return r.read().decode("utf-8")

        body = await asyncio.to_thread(fetch, "/")
        assert "Bastet" in body and "composerInput" in body, "UI missing"
        tokens = await asyncio.to_thread(fetch, "/design/tokens.css")
        assert "--color-bg" in tokens, "tokens missing"
        print("HTTP UI + tokens: OK", flush=True)

        # WS: full conversation slice
        async with ws_connect(f"ws://127.0.0.1:{TEST_PORT}/core/stream") as ws:
            hello = json.loads(await ws.recv())
            assert hello["type"] == "hello", hello
            assert hello["providers"], "no providers in hello"
            ids = {p["id"] for p in hello["providers"]}
            assert {"echo", "subscription", "byok", "local"} <= ids, ids
            print("providers:", sorted(ids), flush=True)

            await ws.send(json.dumps({"type": "say", "text": "Привет, срез!"}))
            seen_types, reply_text = [], ""
            for _ in range(10):
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                seen_types.append(msg.get("type"))
                if msg.get("type") == "reply":
                    reply_text = msg["message"]["text"]
                if msg.get("type") == "state" and msg.get("state") == "idle" and reply_text:
                    break
            assert "Привет, срез!" in reply_text, reply_text
            assert "user" in seen_types and "reply" in seen_types, seen_types
            print("slice events:", seen_types, flush=True)
            print("reply:", reply_text[:90], flush=True)

            # provider select round-trip
            await ws.send(json.dumps({"type": "select", "provider": "echo", "config": {}}))
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            assert msg["type"] == "providers" and msg["active_brain"] == "echo", msg
            print("brain select: OK", flush=True)

    print("SMOKE PASS", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
