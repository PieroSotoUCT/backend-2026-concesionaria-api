"""Hashing de contrasenas, emision y validacion de access JWT."""

import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from jwt.exceptions import InvalidTokenError

from app.errores import ErrorAplicacion

ALGORITMO_JWT = "HS256"
DURACION_ACCESS = timedelta(minutes=5)
ITERACIONES_PASSWORD = 600_000
PERMISOS_INVENTARIO = {"inventario:leer", "inventario:escribir"}


@dataclass(frozen=True)
class Principal:
    tipo: str
    id: int
    permisos: frozenset[str]


def hash_password(password: str) -> str:
    if not 12 <= len(password) <= 128:
        raise ValueError("La contrasena debe tener entre 12 y 128 caracteres")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERACIONES_PASSWORD)
    return f"pbkdf2_sha256${ITERACIONES_PASSWORD}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    if stored_hash is None:
        return False
    try:
        algorithm, iterations, salt_hex, digest_hex = stored_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        iteraciones = int(iterations)
        if iteraciones != ITERACIONES_PASSWORD:
            return False
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), iteraciones
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def _jwt_secret() -> str:
    secret = os.getenv("CONCESIONARIA_JWT_SECRET", "")
    if len(secret.encode("utf-8")) < 32:
        raise RuntimeError("CONCESIONARIA_JWT_SECRET debe tener al menos 32 bytes")
    return secret


def validar_configuracion_jwt() -> None:
    _jwt_secret()


def crear_access_token(
    principal: Principal,
    token_version: int,
    family_id: str,
    *,
    mfa: bool,
) -> tuple[str, datetime]:
    ahora = datetime.now(timezone.utc)
    expira = ahora + DURACION_ACCESS
    claims = {
        "iss": "concesionaria-api",
        "aud": "concesionaria-api",
        "sub": str(principal.id),
        "principal_type": principal.tipo,
        "purpose": "access",
        "permissions": sorted(principal.permisos),
        "token_version": token_version,
        "sid": family_id,
        "mfa": mfa,
        "iat": ahora,
        "exp": expira,
        "jti": secrets.token_urlsafe(16),
    }
    return jwt.encode(claims, _jwt_secret(), algorithm=ALGORITMO_JWT), expira


def validar_access_token(token: str) -> dict[str, object]:
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != ALGORITMO_JWT:
            raise InvalidTokenError("Algoritmo no permitido")
        claims = jwt.decode(
            token,
            _jwt_secret(),
            algorithms=[ALGORITMO_JWT],
            audience="concesionaria-api",
            issuer="concesionaria-api",
            options={
                "require": [
                    "sub",
                    "exp",
                    "iat",
                    "jti",
                    "purpose",
                    "principal_type",
                    "token_version",
                    "permissions",
                    "mfa",
                    "sid",
                ],
            },
        )
        if claims.get("purpose") != "access":
            raise InvalidTokenError("Proposito de token invalido")
        if claims.get("principal_type") not in {"cliente", "personal"}:
            raise InvalidTokenError("Tipo de sujeto invalido")
        if not isinstance(claims.get("sub"), str) or not claims["sub"].isdecimal():
            raise InvalidTokenError("Sujeto invalido")
        if not isinstance(claims.get("permissions"), list):
            raise InvalidTokenError("Permisos invalidos")
        if not isinstance(claims.get("token_version"), int):
            raise InvalidTokenError("Version de token invalida")
        if not isinstance(claims.get("mfa"), bool):
            raise InvalidTokenError("Estado MFA invalido")
        if not isinstance(claims.get("sid"), str):
            raise InvalidTokenError("Sesion invalida")
        return claims
    except (InvalidTokenError, TypeError, ValueError) as error:
        raise ErrorAplicacion(
            401, "INVALID_ACCESS_TOKEN", "La sesion no es valida o ha expirado"
        ) from error


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def exigir_autenticacion() -> ErrorAplicacion:
    return ErrorAplicacion(401, "AUTHENTICATION_REQUIRED", "Se requiere una sesion valida")


def csrf_no_valido() -> ErrorAplicacion:
    return ErrorAplicacion(403, "CSRF_VALIDATION_FAILED", "La validacion CSRF fallo")
