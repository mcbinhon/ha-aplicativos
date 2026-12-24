"""Gemini Live com Gemini e Home Assistant simulados. Rodar: python -m pytest testes
Para ver a página no navegador: python testes/test_gemini_live.py  (http://localhost:8099)"""
import asyncio
import base64
import json
import os
import sys

import aiohttp
from aiohttp import web

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gemini_live"))
import servidor as S  # noqa: E402

TOOLS = [{"name": n, "description": n, "inputSchema": {"type": "object", "properties": {
    "name": {"type": "string"}, "area": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": "cômodo"},
    "domain": {"type": "array", "items": {"type": "string", "enum": ["light"]}}}, "required": ["name"], "additionalProperties": False}}
    for n in ("intent__HassTurnOn", "homeassistant__GetLiveContext", "homeassistant__restart", "automation__create", "config__set")]


def falso(reg):
    async def models(r):
        reg["chave"] = r.headers.get("x-goog-api-key")
        if reg["chave"] == "ruim":
            return web.json_response({}, status=400)
        g = ["bidiGenerateContent"]
        return web.json_response({"models": [{"name": "models/" + n, "supportedGenerationMethods": m} for n, m in (
            ("gemini-live-1", g), ("gemini-3.8-live", g), ("gemini-4-live", g), ("gemini-4-live-translate", g), ("gemini-4-pro", ["generateContent"]))]})

    async def mcp(r):
        j = await r.json()
        reg["aut"] = r.headers.get("Authorization")
        if j["method"] == "tools/list":
            return web.json_response({"jsonrpc": "2.0", "id": 1, "result": {"tools": TOOLS}})
        reg.setdefault("chamadas", []).append(j["params"])
        return web.json_response({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": "ligado"}]}})

    async def live(r):
        w = web.WebSocketResponse()
        await w.prepare(r)
        setup = (await w.receive_json())["setup"]
        reg.setdefault("setups", []).append(setup)
        if setup["model"].endswith("4-live"):                 # o mais novo recusa: tem de cair no próximo
            await w.close(code=1008, message=b"sem acesso")
            return w
        await w.send_bytes(json.dumps({"setupComplete": {}}).encode())
        if setup["sessionResumption"].get("handle"):
            await w.send_json({"serverContent": {"outputTranscription": {"text": "voltei"}, "turnComplete": True}})
            async for _ in w:
                pass
            return w
        n = 0
        async for m in w:
            j = json.loads(m.data)
            if "realtimeInput" in j:
                n += 1
                if n == 1:
                    reg["audio"] = j["realtimeInput"]["audio"]
                    await w.send_json({"serverContent": {"inputTranscription": {"text": "acende a luz"}}})
                    await w.send_json({"toolCall": {"functionCalls": [
                        {"id": "1", "name": "intent__HassTurnOn", "args": {"name": "Sala"}},
                        {"id": "2", "name": "homeassistant__restart", "args": {}}]}})
            if "toolResponse" in j:
                f = j["toolResponse"]["functionResponses"][0]
                reg.setdefault("respostas", {})[f["id"]] = f["response"]
                if f["id"] == "2":
                    tom = b"".join(int(6000 * ((i // 40) % 2)).to_bytes(2, "little") for i in range(24000))
                    await w.send_json({"serverContent": {"modelTurn": {"parts": [{"inlineData": {"data": base64.b64encode(tom).decode()}}]}}})
                    await w.send_json({"serverContent": {"outputTranscription": {"text": "Pronto, acendi."}}})
                    await w.send_json({"serverContent": {"interrupted": True}})
                    await w.send_json({"serverContent": {"turnComplete": True}})
                    if reg.get("troca", True):
                        await w.send_json({"sessionResumptionUpdate": {"resumable": True, "newHandle": "H1"}})
                        await asyncio.sleep(reg.get("espera", 0))
                        await w.send_json({"goAway": {"timeLeft": "5s"}})
        return w

    app = web.Application()
    app.router.add_get("/v1beta/models", models)
    app.router.add_post("/mcp", mcp)
    app.router.add_get(S.ROTA_LIVE, live)
    return app


async def sobe(app, porta=0):
    r = web.AppRunner(app)
    await r.setup()
    s = web.TCPSite(r, "127.0.0.1", porta)
    await s.start()
    return r, f"http://127.0.0.1:{s._server.sockets[0].getsockname()[1]}"


def roda(tmp_path, reg, corpo, chave="K", so_de=""):
    async def tudo():
        r1, u1 = await sobe(falso(reg))
        arq = tmp_path / "o.json"
        arq.write_text(json.dumps({"chave_gemini": chave, "voz": "Kore", "modelo": "", "instrucoes": "Casa X"}))
        S.GEMINI, S.MCP, S.OPCOES, S.SO_DE = u1, u1 + "/mcp", str(arq), so_de
        os.environ["SUPERVISOR_TOKEN"] = "TK"
        r2, u2 = await sobe(S.criar())
        async with aiohttp.ClientSession() as h:
            try:
                return await asyncio.wait_for(corpo(h, u2), 20)
            finally:
                await r2.cleanup()
                await r1.cleanup()
    return asyncio.run(tudo())


def test_conversa_completa(tmp_path, capsys, monkeypatch):
    reg = {}
    monkeypatch.setattr(S, "MINIMO_S", 0)

    async def corpo(h, u):
        vistos, som = [], 0
        async with h.ws_connect(u + "/ws") as w:
            async for m in w:
                if m.type == aiohttp.WSMsgType.BINARY:
                    som += len(m.data)
                    continue
                j = json.loads(m.data)
                vistos.append(j)
                if j["t"] == "pronto":
                    await w.send_bytes(b"\1\0" * 1600)
                if j.get("texto") == "voltei":
                    break
        return vistos, som
    vistos, som = roda(tmp_path, reg, corpo)
    assert vistos[0] == {"t": "pronto", "modelo": "gemini-3.8-live", "ferramentas": 2}
    assert [v["t"] for v in vistos] == ["pronto", "ouvi", "acao", "acao", "falei", "corta", "vez", "falei"]
    assert som == 48000 and reg["chave"] == "K" and reg["aut"] == "Bearer TK"
    assert base64.b64decode(reg["audio"]["data"]) == b"\1\0" * 1600
    assert reg["chamadas"] == [{"name": "intent__HassTurnOn", "arguments": {"name": "Sala"}}]   # restart barrado
    assert reg["respostas"] == {"1": {"resultado": "ligado"}, "2": {"erro": "Ferramenta não permitida."}}
    s = reg["setups"][1]
    decl = s["tools"][0]["functionDeclarations"]
    assert [d["name"] for d in decl] == ["intent__HassTurnOn", "homeassistant__GetLiveContext"]
    assert decl[0]["parameters"] == {"type": "OBJECT", "required": ["name"], "properties": {
        "name": {"type": "STRING"}, "area": {"type": "STRING", "description": "cômodo"},
        "domain": {"type": "ARRAY", "items": {"type": "STRING", "enum": ["light"]}}}}
    assert "Casa X" in s["systemInstruction"]["parts"][0]["text"]
    assert reg["setups"][-1]["sessionResumption"] == {"handle": "H1"}
    assert "Bearer" not in capsys.readouterr().out


async def _primeira(h, u):
    async with h.ws_connect(u + "/ws") as w:
        return await w.receive_json()


def test_sem_chave_e_chave_errada(tmp_path):
    assert "Falta a chave" in roda(tmp_path, {}, _primeira, chave="")["texto"]
    assert "recusou a chave" in roda(tmp_path, {}, _primeira, chave="ruim")["texto"]


def test_so_pelo_home_assistant(tmp_path):
    async def corpo(h, u):
        return [(await h.get(u + c)).status for c in ("/", "/ws", "/web/mic.js")]
    assert roda(tmp_path, {}, corpo, so_de="172.30.32.2") == [403, 403, 403]
    assert roda(tmp_path, {}, corpo)[0] == 200


def test_ordem_dos_modelos():
    assert S.ordenar_modelos(["gemini-live-1", "gemini-live-duplex-1", "gemini-3.8-live", "gemini-4-live-preview", "gemini-4-live",
                              "gemini-2.5-flash-native-audio-latest", "gemini-4-live-translate"]) == [
        "gemini-4-live", "gemini-4-live-preview", "gemini-3.8-live", "gemini-2.5-flash-native-audio-latest", "gemini-live-1"]


if __name__ == "__main__":
    import pathlib
    import tempfile

    async def demo():
        _, u = await sobe(falso({"troca": False}))
        arq = pathlib.Path(tempfile.mkdtemp()) / "o.json"
        arq.write_text(json.dumps({"chave_gemini": "K"}))
        S.GEMINI, S.MCP, S.OPCOES, S.SO_DE = u, u + "/mcp", str(arq), ""
        await sobe(S.criar(), 8099)
        await asyncio.Event().wait()
    asyncio.run(demo())
