#!/usr/bin/env python3
"""VpnUltra para Linux: cliente que roda como root (serviço systemd vpnultra).

Mesmo protocolo do cliente Windows (agente/vpn-cliente.ps1, modo avulso):
  POST /api/vpn/registrar {chave, nome, plataforma, versao, codigo}  -> token + estado (pendente até a TI aprovar)
  POST /api/vpn/estado    (Bearer token) {versao, locais, porta} a cada ~10 s -> peers que a TI ligou no painel
A chave privada nunca sai desta máquina; o servidor só conhece a pública.
Só usa a biblioteca padrão do Python 3 e os comandos wg (wireguard-tools) e ip (iproute2).
"""
import hashlib
import http.client
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.parse

VERSAO = "0.3"
NOME_IF = "vpnultra"
PORTA = int(os.environ.get("VPNULTRA_PORTA") or 51820)     # o app do Home Assistant usa outra
ETC = os.environ.get("VPNULTRA_ETC", "/etc/vpnultra")
VAR = os.environ.get("VPNULTRA_VAR", "/var/lib/vpnultra")


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def gravar(nome, texto, modo=0o600):
    os.makedirs(VAR, mode=0o700, exist_ok=True)
    tmp = os.path.join(VAR, nome + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, modo)
    with os.fdopen(fd, "w") as f:
        f.write(texto)
    os.replace(tmp, os.path.join(VAR, nome))


def ler(nome):
    try:
        with open(os.path.join(VAR, nome)) as f:
            return f.read()
    except OSError:
        return None


def rodar(*args, entrada=None, checar=True):
    r = subprocess.run(args, input=entrada, capture_output=True, text=True)
    if checar and r.returncode:
        raise RuntimeError(f"{args[0]} {args[1] if len(args) > 1 else ''}: {(r.stderr or r.stdout).strip()[:200]}")
    return r.stdout.strip()


# ------------------------------------------------------------------ servidor
class Servidor:
    def __init__(self, config):
        self.urls = [u.rstrip("/") for u in config.get("servidores") or []]
        self.pin = (config.get("pin") or "").lower()
        self.i = 0
        if not self.urls:
            raise SystemExit("config.json sem servidores")

    def _conexao(self, url):
        u = urllib.parse.urlsplit(url)
        if u.scheme == "http":
            return http.client.HTTPConnection(u.hostname, u.port or 80, timeout=20)
        # HTTPS do IP fixo: certificado próprio, conferido pelo pin (SHA-256 do certificado), não por uma CA
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        c = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=20, context=ctx)
        c.connect()
        der = c.sock.getpeercert(binary_form=True)
        if not self.pin or hashlib.sha256(der).hexdigest() != self.pin:
            c.close()
            raise ConnectionError("certificado do servidor não confere com o pin (possível interceptação)")
        return c

    def post(self, rota, corpo, token=None):
        """Tenta o servidor atual; se a rede falhar, passa para o próximo (loja -> IP fixo)."""
        erro = None
        for _ in range(len(self.urls)):
            url = self.urls[self.i]
            try:
                c = self._conexao(url)
                cab = {"Content-Type": "application/json"}
                if token:
                    cab["Authorization"] = "Bearer " + token
                c.request("POST", rota, json.dumps(corpo), cab)
                r = c.getresponse()
                dados = r.read()
                c.close()
                try:
                    j = json.loads(dados or b"{}")
                except ValueError:
                    j = {"erro": f"resposta inválida ({r.status})"}
                return r.status, j
            except (OSError, http.client.HTTPException, ConnectionError) as e:
                erro = e
                self.i = (self.i + 1) % len(self.urls)
        raise ConnectionError(f"sem contato com o servidor: {erro}")


# ------------------------------------------------------------------ WireGuard
def chaves():
    priv = (ler("privada.key") or "").strip()
    if not priv:
        priv = rodar("wg", "genkey")
        gravar("privada.key", priv + "\n")
    return priv, rodar("wg", "pubkey", entrada=priv + "\n")


def montar(r, privada, porta=PORTA):
    """Arquivo para `wg setconf/syncconf` (sem Address: o IP vai pelo comando ip)."""
    t = f"[Interface]\nPrivateKey = {privada}\nListenPort = {porta}\n"
    t += (f"\n[Peer]\nPublicKey = {r['hub']['chave']}\nAllowedIPs = {r['hub']['ip']}/32\n"
          f"Endpoint = {r['hub']['endpoint']}\nPersistentKeepalive = 25\n")
    for p in r.get("peers") or []:
        if not p.get("chave"):
            continue
        t += f"\n[Peer]\nPublicKey = {p['chave']}\nAllowedIPs = {p['ip']}/32\n"
        if p.get("endpoint"):
            t += f"Endpoint = {p['endpoint']}\nPersistentKeepalive = 25\n"
    return t


def tunel_existe():
    return subprocess.run(["ip", "link", "show", NOME_IF], capture_output=True).returncode == 0


def tirar_tunel():
    if tunel_existe():
        rodar("ip", "link", "del", NOME_IF, checar=False)
        log("túnel removido")
    for f in ("sync.conf",):
        try:
            os.remove(os.path.join(VAR, f))
        except OSError:
            pass


def aplicar(r, privada):
    if not (r.get("hub") or {}).get("chave") or not r["hub"].get("endpoint"):
        raise RuntimeError("o servidor ainda não conhece o hub")
    conf = montar(r, privada)
    endereco = f"{r['ip']}/{r['mascara']}"
    novo = not tunel_existe()
    if novo:
        try:
            rodar("ip", "link", "add", NOME_IF, "type", "wireguard")
        except RuntimeError as e:
            raise RuntimeError(f"o kernel não tem WireGuard (precisa do Linux 5.6+ ou do módulo wireguard): {e}")
    if novo or ler("endereco") != endereco:
        rodar("ip", "-4", "addr", "flush", "dev", NOME_IF, checar=False)
        rodar("ip", "addr", "add", endereco, "dev", NOME_IF)
        gravar("endereco", endereco)
    if novo or ler("sync.conf") != conf:
        gravar("sync.conf", conf)
        rodar("wg", "syncconf" if not novo else "setconf", NOME_IF, os.path.join(VAR, "sync.conf"))
        log(f"túnel {'montado' if novo else 'atualizado'}: {r['ip']} ({len(r.get('peers') or [])} peer(s))")
    rodar("ip", "link", "set", "mtu", "1420", "up", "dev", NOME_IF)
    dns(r)


SEM_DNS = False     # instalado com --sem-dns (config "sem_dns"): não toca no DNS da máquina


def dns(r):
    """Nomes .ultra pelo DNS do hub, só para esse domínio (systemd-resolved). Sem resolved, usa-se o IP."""
    if subprocess.run(["sh", "-c", "command -v resolvectl"], capture_output=True).returncode:
        return
    if SEM_DNS:     # e desfaz o que uma instalação anterior com DNS tenha deixado na interface
        rodar("resolvectl", "revert", NOME_IF, checar=False)
        return
    if not r.get("dns"):
        return
    rodar("resolvectl", "dns", NOME_IF, r["dns"], checar=False)
    rodar("resolvectl", "domain", NOME_IF, "~" + r.get("dominio", "ultra"), checar=False)


IF_DOCKER = ("docker", "hassio", "veth")     # redes internas do Docker: iguais em toda máquina, não servem de endereço


def ips_locais():
    saida = rodar("ip", "-4", "-o", "addr", "show", checar=False)
    ips = []
    for linha in saida.splitlines():
        m = re.search(r"^\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+)/", linha)
        if m and m.group(1) not in ("lo", NOME_IF) and not m.group(1).startswith(IF_DOCKER) and not m.group(2).startswith(("127.", "169.254.", "10.77.")):
            ips.append(m.group(2))
    return ips[:6]


# ------------------------------------------------------------------ laço
def status(etapa, r=None, erro=""):
    s = {"etapa": etapa, "erro": erro, "versao": VERSAO, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if r:
        s.update({k: r.get(k) for k in ("estado", "nome", "ip", "dominio")})
        s["peers"] = [{"nome": p.get("nome"), "ip": p.get("ip"), "modo": p.get("modo")} for p in r.get("peers") or []]
    gravar("status.json", json.dumps(s, ensure_ascii=False, indent=1), 0o644)


def uma_volta(srv, nome, codigo=""):
    """Uma conversa com o servidor. Devolve quantos segundos esperar."""
    privada, publica = chaves()
    token = (ler("no.token") or "").strip()
    if not token:
        st, r = srv.post("/api/vpn/registrar", {"chave": publica, "nome": nome, "plataforma": "linux",
                                                "versao": VERSAO, "codigo": codigo})
        if st != 200 or not r.get("token"):
            raise RuntimeError(r.get("erro") or f"cadastro recusado ({st})")
        gravar("no.token", r["token"] + "\n")
        token = r["token"]
        log(f"cadastrado como {r.get('nome')} ({r.get('ip')}), estado {r.get('estado')}")
    st, r = srv.post("/api/vpn/estado", {"versao": VERSAO, "locais": ips_locais(), "porta": PORTA}, token)
    if st == 401:          # a TI removeu este aparelho: tira o túnel e pede cadastro de novo (fica pendente)
        log("o servidor não conhece mais este aparelho: removendo o túnel e cadastrando de novo")
        tirar_tunel()
        try:
            os.remove(os.path.join(VAR, "no.token"))
        except OSError:
            pass
        status("removido pela TI")
        return 30
    if st != 200:
        raise RuntimeError(r.get("erro") or f"erro {st}")
    if r.get("estado") == "aprovado":
        aplicar(r, privada)
        status("conectado", r)
    else:
        tirar_tunel()
        status("aguardando aprovação da TI" if r.get("estado") == "pendente" else "bloqueado pela TI", r)
    return max(5, int(r.get("intervalo") or 10))


def principal():
    if os.geteuid() != 0:
        raise SystemExit("rode como root (o serviço vpnultra já roda assim)")
    with open(os.path.join(ETC, "config.json")) as f:
        config = json.load(f)
    global SEM_DNS
    SEM_DNS = bool(config.get("sem_dns"))
    nome = config.get("nome") or socket.gethostname().split(".")[0]
    srv = Servidor(config)
    ultimo_erro = None
    log(f"VpnUltra {VERSAO} iniciando como {nome}")
    while True:
        try:
            espera = uma_volta(srv, nome, config.get("codigo") or "")
            ultimo_erro = None
        except Exception as e:  # noqa: BLE001  (o serviço nunca morre: registra e tenta de novo)
            msg = str(e)[:300]
            if msg != ultimo_erro:
                log("erro: " + msg)
                ultimo_erro = msg
            status("erro", erro=msg)
            espera = 30
        time.sleep(espera)


if __name__ == "__main__":
    if sys.argv[1:] == ["--parar"]:      # ExecStopPost do systemd: tira o túnel ao parar o serviço
        if os.geteuid() == 0:
            tirar_tunel()
    else:
        principal()
