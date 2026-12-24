"""VpnUltra no Home Assistant: roda o mesmo cliente do Linux (cliente.py) com as opções da tela de configuração.

Diferenças do serviço do Linux:
- sem código e sem cadastro, só avisa e espera (não gasta as tentativas do servidor);
- cadastro recusado espera 15 min: o servidor bloqueia o endereço após 5 códigos errados em 1 hora;
- ao parar o aplicativo, tira o túnel, que fica na rede do Home Assistant e não some com o contêiner.
"""
import json
import os
import signal
import sys
import time

import cliente

AQUI = os.path.dirname(os.path.abspath(__file__))
ESPERA_ERRO = 30
ESPERA_RECUSA = 15 * 60


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def cadastrado():
    return bool((cliente.ler("no.token") or "").strip())


def servidor(opcoes, embutido):
    """Endereço e pin: os da tela de configuração ou os do pacote da TI (no repositório público vêm vazios)."""
    url = (opcoes.get("servidor") or "").strip()
    pin = (opcoes.get("pin") or "").replace(":", "").strip()
    if not url and not pin:
        return embutido if embutido.get("servidores") else None
    if not url or not pin:
        return None
    return {"servidores": [url if "://" in url else "https://" + url], "pin": pin}


def volta(srv, codigo, anterior):
    """Uma conversa com o servidor. Devolve (segundos até a próxima, situação); só registra o que mudou."""
    ja = cadastrado()
    if not ja and not codigo:
        espera, msg = 60, ("falta o código de convite: gere um no painel da TI (VpnUltra > Convites), cole na aba "
                           "Configuração e reinicie o aplicativo")
    else:
        try:
            espera = cliente.uma_volta(srv, "home-assistant", codigo)
            st = json.loads(cliente.ler("status.json") or "{}")
            msg = st.get("etapa", "")
            if msg == "conectado":
                msg += f": este Home Assistant é {st.get('nome')}, IP {st.get('ip')}"
        except ConnectionError as e:            # rede ou servidor fora do ar
            espera, msg = ESPERA_ERRO, f"erro: {e}"
        except Exception as e:  # noqa: BLE001  (o serviço nunca morre: registra e tenta de novo)
            espera, msg = ESPERA_ERRO, f"erro: {e}"
            if not cadastrado():
                espera = ESPERA_RECUSA
                msg += " (nova tentativa em 15 min; se trocar o código, reinicie o aplicativo)"
    if msg != anterior:
        cliente.log(msg)
    return espera, msg


def parar(*_):
    sys.exit(0)


def principal():
    signal.signal(signal.SIGTERM, parar)
    opcoes = ler_json(os.path.join(cliente.VAR, "options.json"))
    codigo = (opcoes.get("codigo") or "").strip()
    cliente.log(f"VpnUltra {cliente.VERSAO} iniciando no Home Assistant")
    config = servidor(opcoes, ler_json(os.path.join(AQUI, "servidor.json")))
    if not config:
        cliente.log("falta o endereço do servidor ou o pin: preencha os dois na aba Configuração e reinicie o aplicativo")
        while True:
            time.sleep(3600)
    srv = cliente.Servidor(config)
    situacao = None
    try:
        while True:
            espera, situacao = volta(srv, codigo, situacao)
            time.sleep(espera)
    finally:
        cliente.tirar_tunel()


if __name__ == "__main__":
    principal()
