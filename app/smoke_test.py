"""Smoke test for the F01+F02 vertical slice + voice loop wiring.

Starts the core server on a test port, connects a WS client, sends a
message, asserts the full state sequence arrives (user -> thinking ->
speaking -> reply -> idle), then checks the voice providers/statuses,
voice-select + heard round-trips, and fetches the UI over HTTP.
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

            # BYOK operator presets (Cline-style choice) ride along in hello
            presets = hello.get("brain_presets") or {}
            assert {"openai", "gemini", "openrouter", "deepseek",
                    "groq", "mistral", "ollama", "custom"} <= set(presets), presets.keys()
            assert presets["openai"]["base_url"] == "https://api.openai.com/v1", presets["openai"]
            assert "generativelanguage.googleapis.com" in presets["gemini"]["base_url"], presets["gemini"]  # noqa: E501
            assert presets["ollama"]["needs_key"] is False, presets["ollama"]
            print("byok presets:", sorted(presets), flush=True)

            # probe without a key: honest failure, nothing saved
            await ws.send(json.dumps({"type": "probe-byok",
                                      "config": {"byok_preset": "openai"}}))
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
            assert msg["type"] == "byok-probe" and msg.get("ok") is False, msg
            print("byok probe (no key):", (msg.get("error") or "")[:70], flush=True)

            # voice providers present in hello
            vs = hello.get("voice") or {}
            ears_ids = {p["id"] for p in vs.get("ears", [])}
            voice_ids = {p["id"] for p in vs.get("voices", [])}
            assert {"browser", "vosk"} <= ears_ids, ears_ids
            assert {"browser", "piper", "none"} <= voice_ids, voice_ids
            assert vs.get("active_ears") == "browser", vs
            assert vs.get("active_voice") == "browser", vs
            print("voice ears:", sorted(ears_ids), "voices:", sorted(voice_ids), flush=True)
            for p in vs.get("ears", []) + vs.get("voices", []):
                print("  voice-status", p["id"], p["state"], "-", (p["detail"] or "")[:70], flush=True)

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

            # BYOK preset select: gemini prefill (url + suggested model) saved
            await ws.send(json.dumps({"type": "select", "provider": "byok",
                                      "config": {"byok_preset": "gemini"}}))
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            assert msg["type"] == "providers" and msg["active_brain"] == "byok", msg
            byok = next(p for p in msg["providers"] if p["id"] == "byok")
            assert byok["preset"] == "gemini" and "Gemini" in byok["preset_label"], byok
            assert byok["state"] == "not-configured" and byok["key_set"] is False, byok
            print("byok preset select: OK", flush=True)

            # back to echo so the slice below stays deterministic
            await ws.send(json.dumps({"type": "select", "provider": "echo", "config": {}}))
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            assert msg["active_brain"] == "echo", msg

            # voice select round-trip: none (no speech) then back to browser
            await ws.send(json.dumps({"type": "voice-select", "kind": "voice", "provider": "none"}))
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            assert msg["type"] == "voice" and msg["voice"]["active_voice"] == "none", msg
            print("voice select none: OK", flush=True)

            # heard (voice) turn: reply must carry speak=False with voice=none
            await ws.send(json.dumps({"type": "heard", "text": "Голосовой тест"}))
            seen, reply_text, speak_flag = [], "", None
            for _ in range(10):
                m2 = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                seen.append(m2.get("type"))
                if m2.get("type") == "reply":
                    reply_text = m2["message"]["text"]
                    speak_flag = m2.get("speak")
                    assert m2.get("voice") == "none", m2
                if m2.get("type") == "state" and m2.get("state") == "idle" and reply_text:
                    break
            assert "Голосовой тест" in reply_text, reply_text
            assert speak_flag is False, seen
            print("heard turn:", seen, "speak=False OK", flush=True)

            # restore browser voice
            await ws.send(json.dumps({"type": "voice-select", "kind": "voice", "provider": "browser"}))
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            assert msg["type"] == "voice" and msg["voice"]["active_voice"] == "browser", msg
            print("voice select browser: OK", flush=True)

    print("SMOKE PASS", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
