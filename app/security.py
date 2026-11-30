"""Hashing de contrasenas, emision y validacion de JWT."""

import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type
from jwt.exceptions import InvalidTokenError

from app.errores import ErrorAplicacion

ALGORITMO_JWT = "HS256"
DURACION_ACCESS = timedelta(hours=5)
DURACION_PASSWORD_RESET = timedelta(minutes=15)
AUDIENCIA_PASSWORD_RESET = "concesionaria-password-reset"
ITERACIONES_PASSWORD = 600_000

LONGITUD_MINIMA_PASSWORD = 12
LONGITUD_MAXIMA_PASSWORD = 128

PERMISOS_INVENTARIO = frozenset(
    {
        "inventario:leer",
        "inventario:escribir",
    }
)

PERMISOS_CLIENTES = frozenset(
    {
        "clientes:leer",
        "clientes:escribir",
    }
)

PERMISOS_SUCURSALES = frozenset(
    {
        "sucursales:escribir",
    }
)

PERMISOS_RESERVAS = frozenset({"reservas:leer", "reservas:escribir"})

PERMISOS_PERSONAL = (
    PERMISOS_INVENTARIO | PERMISOS_CLIENTES | PERMISOS_SUCURSALES | PERMISOS_RESERVAS
)

PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65_536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


@dataclass(frozen=True)
class Principal:
    tipo: str
    id: int
    permisos: frozenset[str]


def hash_password(password: str) -> str:
    """Genera un hash Argon2id para una contrasena valida."""
    if not LONGITUD_MINIMA_PASSWORD <= len(password) <= LONGITUD_MAXIMA_PASSWORD:
        raise ValueError("La contrasena debe tener entre 12 y 128 caracteres")

    return PASSWORD_HASHER.hash(password)


def _verify_pbkdf2(password: str, stored_hash: str) -> bool:
    """Verifica contrasenas almacenadas con el algoritmo anterior."""
    try:
        algorithm, iterations, salt_hex, digest_hex = stored_hash.split("$")

        if algorithm != "pbkdf2_sha256":
            return False

        iteraciones = int(iterations)

        if iteraciones != ITERACIONES_PASSWORD:
            return False

        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)

        if len(salt) != 16 or len(expected) != 32:
            return False

        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            iteraciones,
        )

    except (ValueError, TypeError):
        return False

    return hmac.compare_digest(actual, expected)


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Verifica hashes Argon2id y mantiene compatibilidad con PBKDF2."""
    if not isinstance(stored_hash, str):
        return False

    if not LONGITUD_MINIMA_PASSWORD <= len(password) <= LONGITUD_MAXIMA_PASSWORD:
        return False

    if stored_hash.startswith("$argon2id$"):
        try:
            return PASSWORD_HASHER.verify(stored_hash, password)
        except (VerificationError, InvalidHashError, ValueError):
            return False

    if stored_hash.startswith("pbkdf2_sha256$"):
        return _verify_pbkdf2(password, stored_hash)

    return False


def password_needs_rehash(stored_hash: str) -> bool:
    """Determina si un hash debe actualizarse a la politica vigente."""
    if stored_hash.startswith("pbkdf2_sha256$"):
        return True

    if stored_hash.startswith("$argon2id$"):
        try:
            return PASSWORD_HASHER.check_needs_rehash(stored_hash)
        except (InvalidHashError, ValueError):
            return True

    return True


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


def crear_password_reset_token(
    usuario_id: int,
) -> tuple[str, datetime]:
    """Emite un JWT exclusivo para recuperar una contrasena."""
    if type(usuario_id) is not int or usuario_id <= 0:
        raise ValueError("Identificador de usuario invalido")

    ahora = datetime.now(timezone.utc).replace(microsecond=0)
    expira = ahora + DURACION_PASSWORD_RESET

    claims = {
        "iss": "concesionaria-api",
        "aud": AUDIENCIA_PASSWORD_RESET,
        "sub": str(usuario_id),
        "purpose": "password_reset",
        "iat": ahora,
        "exp": expira,
        "jti": secrets.token_urlsafe(32),
    }

    return jwt.encode(
        claims,
        _jwt_secret(),
        algorithm=ALGORITMO_JWT,
    ), expira


def validar_password_reset_token(token: str) -> int:
    """Valida firma, vigencia y proposito; devuelve el ID de Usuario."""
    try:
        claims = jwt.decode(
            token,
            _jwt_secret(),
            algorithms=[ALGORITMO_JWT],
            audience=AUDIENCIA_PASSWORD_RESET,
            issuer="concesionaria-api",
            options={
                "require": [
                    "iss",
                    "aud",
                    "sub",
                    "purpose",
                    "iat",
                    "exp",
                    "jti",
                ],
                "strict_aud": True,
            },
        )

        sujeto = claims["sub"]

        if (
            claims["purpose"] != "password_reset"
            or not isinstance(sujeto, str)
            or not sujeto.isascii()
            or not sujeto.isdecimal()
            or int(sujeto) <= 0
            or not isinstance(claims["jti"], str)
            or not claims["jti"]
            or type(claims["iat"]) is not int
            or type(claims["exp"]) is not int
            or not 0 < claims["exp"] - claims["iat"] <= int(DURACION_PASSWORD_RESET.total_seconds())
        ):
            raise InvalidTokenError("Claims de recuperacion invalidos")

        return int(sujeto)

    except (InvalidTokenError, TypeError, ValueError) as error:
        raise ErrorAplicacion(
            400,
            "INVALID_PASSWORD_RESET_TOKEN",
            "El token de recuperacion no es valido o ha expirado",
        ) from error
