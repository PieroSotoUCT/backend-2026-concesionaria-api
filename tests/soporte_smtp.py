"""Servidor SMTP real y temporal para pruebas E2E."""

import json
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4

IMAGEN = "axllent/mailpit@sha256:23a2ef85bc50853ab3093645d1d64679afd8887e89da5e48a88940c172591a4e"
REMITENTE = "seguridad@example.com"


def _ejecutar(*args: str) -> str:
    return subprocess.run(
        args, check=True, capture_output=True, text=True, timeout=180
    ).stdout.strip()


def _certificados(ruta: Path) -> None:
    ca = ruta / "ca.cnf"
    servidor = ruta / "server.cnf"
    ca.write_text(
        "[req]\ndistinguished_name=dn\nprompt=no\nx509_extensions=v3_ca\n"
        "[dn]\nCN=Concesionaria Test CA\n[v3_ca]\n"
        "basicConstraints=critical,CA:TRUE\n"
        "keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n",
        encoding="utf-8",
    )
    servidor.write_text(
        "[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN=localhost\n"
        "[v3_server]\nbasicConstraints=critical,CA:FALSE\n"
        "keyUsage=critical,digitalSignature,keyEncipherment\n"
        "extendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\n"
        "authorityKeyIdentifier=keyid:always,issuer\n"
        "subjectAltName=DNS:localhost,IP:127.0.0.1\n",
        encoding="utf-8",
    )
    _ejecutar(
        "openssl",
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-sha256",
        "-days",
        "2",
        "-keyout",
        str(ruta / "ca.key"),
        "-out",
        str(ruta / "ca.crt"),
        "-config",
        str(ca),
    )
    _ejecutar(
        "openssl",
        "req",
        "-new",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-keyout",
        str(ruta / "server.key"),
        "-out",
        str(ruta / "server.csr"),
        "-config",
        str(servidor),
    )
    _ejecutar(
        "openssl",
        "x509",
        "-req",
        "-in",
        str(ruta / "server.csr"),
        "-CA",
        str(ruta / "ca.crt"),
        "-CAkey",
        str(ruta / "ca.key"),
        "-CAcreateserial",
        "-out",
        str(ruta / "server.crt"),
        "-days",
        "2",
        "-sha256",
        "-extfile",
        str(servidor),
        "-extensions",
        "v3_server",
    )
    for nombre in ("ca.key", "server.key"):
        (ruta / nombre).chmod(0o600)


def consultar_buzon(url: str, ruta: str) -> dict:
    """Consulta exclusivamente el capturador local, sin proxies."""
    with build_opener(ProxyHandler({})).open(url + ruta, timeout=5) as respuesta:
        return json.load(respuesta)


@contextmanager
def servidor_smtp(ruta: Path) -> Iterator[tuple[dict[str, str], str]]:
    """Genera certificados y administra un contenedor aislado por prueba."""
    ruta.mkdir(mode=0o700)
    _certificados(ruta)
    nombre = f"concesionaria-smtp-{uuid4().hex}"
    _ejecutar("docker", "info", "--format", "{{.ServerVersion}}")
    try:
        _ejecutar(
            "docker",
            "run",
            "-d",
            "--name",
            nombre,
            "-p",
            "127.0.0.1::1025",
            "-p",
            "127.0.0.1::8025",
            "--mount",
            f"type=bind,source={ruta / 'server.crt'},target=/certs/server.crt,readonly",
            "--mount",
            f"type=bind,source={ruta / 'server.key'},target=/certs/server.key,readonly",
            "-e",
            "MP_SMTP_TLS_CERT=/certs/server.crt",
            "-e",
            "MP_SMTP_TLS_KEY=/certs/server.key",
            "-e",
            "MP_SMTP_REQUIRE_STARTTLS=true",
            "-e",
            "MP_SMTP_DISABLE_RDNS=true",
            "-e",
            r"MP_SMTP_ALLOWED_RECIPIENTS=@example\.com$",
            IMAGEN,
        )
        smtp = _ejecutar("docker", "port", nombre, "1025/tcp").rsplit(":", 1)[1]
        web = _ejecutar("docker", "port", nombre, "8025/tcp").rsplit(":", 1)[1]
        url = f"http://127.0.0.1:{web}"
        limite = time.monotonic() + 30
        while time.monotonic() < limite:
            try:
                consultar_buzon(url, "/api/v1/messages")
                break
            except (URLError, TimeoutError):
                time.sleep(0.2)
        else:
            raise RuntimeError("Mailpit no inicio a tiempo")
        yield (
            {
                "CONCESIONARIA_SMTP_HOST": "127.0.0.1",
                "CONCESIONARIA_SMTP_PORT": smtp,
                "CONCESIONARIA_SMTP_FROM": REMITENTE,
                "CONCESIONARIA_SMTP_SECURITY": "starttls",
                "CONCESIONARIA_SMTP_USER": "",
                "CONCESIONARIA_SMTP_PASSWORD": "",
                "SSL_CERT_FILE": str(ruta / "ca.crt"),
            },
            url,
        )
    finally:
        subprocess.run(["docker", "rm", "-f", nombre], capture_output=True, timeout=30, check=False)
