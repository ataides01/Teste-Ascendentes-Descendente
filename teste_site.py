import socket
import ssl
import time
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPSConnection
from urllib.parse import urlparse


TIMEOUT = 10


def normalizar_url(url_digitada):
    url = url_digitada.strip()

    if not url:
        return None

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    partes = urlparse(url)
    if not partes.netloc:
        return None

    caminho = partes.path or "/"
    if partes.query:
        caminho += "?" + partes.query

    return {
        "url": url,
        "protocolo": partes.scheme,
        "host": partes.hostname,
        "porta": partes.port or (443 if partes.scheme == "https" else 80),
        "caminho": caminho,
    }


def print_linha(titulo, valor):
    print(f"{titulo:<24} {valor}")


def testar_dns(host):
    inicio = time.perf_counter()
    enderecos = socket.getaddrinfo(host, None)
    tempo_ms = (time.perf_counter() - inicio) * 1000
    ips = sorted({item[4][0] for item in enderecos})
    return True, f"{', '.join(ips)} ({tempo_ms:.0f} ms)"


def testar_porta(host, porta):
    inicio = time.perf_counter()
    with socket.create_connection((host, porta), timeout=TIMEOUT):
        tempo_ms = (time.perf_counter() - inicio) * 1000
    return True, f"Porta {porta} aberta ({tempo_ms:.0f} ms)"


def testar_ssl(host, porta):
    contexto = ssl.create_default_context()
    with socket.create_connection((host, porta), timeout=TIMEOUT) as sock:
        with contexto.wrap_socket(sock, server_hostname=host) as ssock:
            certificado = ssock.getpeercert()

    validade = certificado.get("notAfter")
    if not validade:
        return True, "Certificado encontrado, mas sem data de validade"

    expira_em = datetime.strptime(validade, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
    dias_restantes = (expira_em - datetime.now(timezone.utc)).days
    return True, f"Valido ate {expira_em.date()} ({dias_restantes} dias restantes)"


def requisicao_http(dados, metodo="GET", seguir_redirect=True):
    conexao_cls = HTTPSConnection if dados["protocolo"] == "https" else HTTPConnection
    conexao = conexao_cls(dados["host"], dados["porta"], timeout=TIMEOUT)

    inicio = time.perf_counter()
    conexao.request(
        metodo,
        dados["caminho"],
        headers={
            "User-Agent": "TesteURL/1.0",
            "Accept": "*/*",
            "Connection": "close",
        },
    )
    resposta = conexao.getresponse()
    corpo = resposta.read() if metodo == "GET" else b""
    tempo_ms = (time.perf_counter() - inicio) * 1000

    resultado = {
        "status": resposta.status,
        "motivo": resposta.reason,
        "headers": dict(resposta.getheaders()),
        "tamanho": len(corpo),
        "tempo_ms": tempo_ms,
    }
    conexao.close()

    if seguir_redirect and resultado["status"] in (301, 302, 303, 307, 308):
        resultado["redirect"] = resultado["headers"].get("Location", "")

    return resultado


def executar_teste(nome, funcao, *args):
    try:
        ok, detalhe = funcao(*args)
        status = "OK" if ok else "FALHOU"
        print_linha(nome, f"{status} - {detalhe}")
        return ok
    except Exception as erro:
        print_linha(nome, f"FALHOU - {erro}")
        return False


def testar_site(dados):
    print("\n=== Teste do site ===")
    print_linha("URL", dados["url"])
    print_linha("Host", dados["host"])
    print_linha("Protocolo", dados["protocolo"].upper())
    print_linha("Porta", dados["porta"])
    print()

    dns_ok = executar_teste("DNS", testar_dns, dados["host"])
    porta_ok = executar_teste("Conexao", testar_porta, dados["host"], dados["porta"])

    ssl_ok = True
    if dados["protocolo"] == "https":
        ssl_ok = executar_teste("SSL/TLS", testar_ssl, dados["host"], dados["porta"])

    try:
        head = requisicao_http(dados, metodo="HEAD")
        print_linha("HEAD", f"{head['status']} {head['motivo']} ({head['tempo_ms']:.0f} ms)")
        if head.get("redirect"):
            print_linha("Redirect", head["redirect"])
    except Exception as erro:
        print_linha("HEAD", f"FALHOU - {erro}")

    get_ok = False
    try:
        get = requisicao_http(dados, metodo="GET")
        get_ok = 200 <= get["status"] < 400
        print_linha("GET", f"{get['status']} {get['motivo']} ({get['tempo_ms']:.0f} ms)")
        print_linha("Tamanho resposta", f"{get['tamanho']} bytes")
        print_linha("Servidor", get["headers"].get("Server", "Nao informado"))
        print_linha("Tipo conteudo", get["headers"].get("Content-Type", "Nao informado"))
        if get.get("redirect"):
            print_linha("Redirect", get["redirect"])
    except Exception as erro:
        print_linha("GET", f"FALHOU - {erro}")

    print("\n=== Resultado final ===")
    if dns_ok and porta_ok and ssl_ok and get_ok:
        print("SITE ONLINE / ASCENDENTE")
    else:
        print("SITE OFFLINE OU COM FALHA / DESCENDENTE")


def main():
    print("Teste de disponibilidade de site")
    print("Digite a URL sem alterar o codigo. Exemplo: google.com ou https://google.com\n")

    url_digitada = input("Informe o site/URL: ")
    dados = normalizar_url(url_digitada)

    if not dados:
        print("URL invalida. Tente novamente informando algo como: exemplo.com")
        return

    testar_site(dados)


if __name__ == "__main__":
    main()
