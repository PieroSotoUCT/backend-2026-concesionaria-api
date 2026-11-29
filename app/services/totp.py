"""Activación controlada y segundo factor. Invocar desde autenticación confiable."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
from secrets import token_urlsafe

import pyotp
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.domain.totp import paso_valido
from app.errores import ErrorAplicacion
from app.models import FactorTotp
from app.repositories import totp as repositorio

VIGENCIA_ACTIVACION = 600
VIGENCIA_LOGIN = 180
MAX_INTENTOS = 5
VENTANA_INTENTOS = 300


@dataclass(frozen=True)
class DesafioTotp:
    token: str = field(repr=False)
    vence_en: int


@dataclass(frozen=True)
class ActivacionTotp:
    desafio: DesafioTotp
    qr_png: bytes = field(repr=False)


def _hash_token(token: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_-]{43}", token) is None:
        raise _desafio_invalido()
    return sha256(token.encode("ascii")).hexdigest()


def _desafio_invalido() -> ErrorAplicacion:
    return ErrorAplicacion(401, "TOTP_CHALLENGE_INVALID", "El desafío TOTP no es válido.")


def _limite_intentos() -> ErrorAplicacion:
    return ErrorAplicacion(429, "TOTP_ATTEMPTS_EXCEEDED", "Se alcanzó el límite de intentos TOTP.")


class ServicioTotp:
    def __init__(self, reloj: Callable[[], float] = time.time) -> None:
        self._reloj = reloj

    def preparar_activacion(self, cuenta_id: int, *, etiqueta: str | None = None) -> ActivacionTotp:
        """Solo después de verificar la identidad y el rol persistido del empleado."""
        ahora = int(self._reloj())
        desafio = DesafioTotp(token_urlsafe(32), ahora + VIGENCIA_ACTIVACION)
        secreto = pyotp.random_base32()
        uri = pyotp.TOTP(secreto).provisioning_uri(
            name=etiqueta or f"Personal {cuenta_id}", issuer_name="Concesionaria UCT"
        )
        qr = repositorio.crear_qr(uri)
        cifrado = repositorio.cifrar_secreto(cuenta_id, secreto)
        huella = _hash_token(desafio.token)

        try:
            with SessionLocal.begin() as session:
                factor = session.get(FactorTotp, cuenta_id)
                if factor is None:
                    session.add(
                        FactorTotp(
                            cuenta_id=cuenta_id,
                            secreto_cifrado=cifrado,
                            desafio_hash=huella,
                            vence_en=desafio.vence_en,
                        )
                    )
                elif (
                    factor.ultimo_paso is None
                    and factor.vence_en is not None
                    and factor.vence_en <= ahora
                ):
                    repositorio.actualizar(
                        session,
                        factor,
                        secreto_cifrado=cifrado,
                        desafio_hash=huella,
                        vence_en=desafio.vence_en,
                        intentos_fallidos=0,
                        ventana_hasta=0,
                    )
                else:
                    raise ErrorAplicacion(
                        409,
                        "TOTP_ALREADY_PROVISIONED",
                        "Ya existe una activación TOTP.",
                    )
        except IntegrityError:
            raise ErrorAplicacion(
                409, "TOTP_STATE_CHANGED", "El estado TOTP cambió. Reintenta."
            ) from None
        return ActivacionTotp(desafio, qr)

    def confirmar_activacion(self, cuenta_id: int, token: str, codigo: str) -> None:
        """Confirma la vinculación desde la cuenta verificada y consume el primer código."""
        self._verificar(token, codigo, activacion_cuenta=cuenta_id)

    def iniciar_desafio(self, cuenta_id: int) -> DesafioTotp:
        """Solo para personal activo cuya contraseña ya fue validada."""
        ahora = int(self._reloj())
        desafio = DesafioTotp(token_urlsafe(32), ahora + VIGENCIA_LOGIN)
        with SessionLocal.begin() as session:
            factor = session.get(FactorTotp, cuenta_id)
            if factor is None or factor.ultimo_paso is None:
                raise ErrorAplicacion(
                    403, "TOTP_NOT_ENROLLED", "La cuenta requiere activación TOTP."
                )
            if factor.ventana_hasta > ahora and factor.intentos_fallidos >= MAX_INTENTOS:
                raise _limite_intentos()
            repositorio.actualizar(
                session,
                factor,
                desafio_hash=_hash_token(desafio.token),
                vence_en=desafio.vence_en,
            )
        return desafio

    def verificar_desafio(self, token: str, codigo: str, *, cuenta_id: int | None = None) -> int:
        """Devuelve el ID de cuenta del intento consumido para la emisión de sesión."""
        return self._verificar(token, codigo, activacion_cuenta=None, cuenta_login=cuenta_id)

    def _verificar(
        self,
        token: str,
        codigo: str,
        *,
        activacion_cuenta: int | None,
        cuenta_login: int | None = None,
    ) -> int:
        ahora = int(self._reloj())
        huella = _hash_token(token)
        with SessionLocal.begin() as session:
            factor = session.scalar(select(FactorTotp).where(FactorTotp.desafio_hash == huella))
            if factor is None or factor.vence_en is None or factor.vence_en <= ahora:
                raise _desafio_invalido()
            if cuenta_login is not None and factor.cuenta_id != cuenta_login:
                raise _desafio_invalido()
            if activacion_cuenta is None:
                if factor.ultimo_paso is None:
                    raise _desafio_invalido()
            elif factor.ultimo_paso is not None or factor.cuenta_id != activacion_cuenta:
                raise _desafio_invalido()

            ventana_activa = factor.ventana_hasta > ahora
            fallos = factor.intentos_fallidos if ventana_activa else 0
            if fallos >= MAX_INTENTOS:
                raise _limite_intentos()

            paso = paso_valido(repositorio.descifrar_secreto(factor), codigo, ahora)
            if paso is not None and (factor.ultimo_paso is None or paso > factor.ultimo_paso):
                repositorio.actualizar(
                    session,
                    factor,
                    ultimo_paso=paso,
                    desafio_hash=None,
                    vence_en=None,
                    intentos_fallidos=0,
                    ventana_hasta=0,
                )
                return factor.cuenta_id

            fallos += 1
            repositorio.actualizar(
                session,
                factor,
                intentos_fallidos=fallos,
                ventana_hasta=factor.ventana_hasta if ventana_activa else ahora + VENTANA_INTENTOS,
            )
        # El intento se confirma antes de responder con un error de autenticación.
        if fallos >= MAX_INTENTOS:
            raise _limite_intentos()
        raise ErrorAplicacion(401, "TOTP_CODE_INVALID", "El código TOTP no es válido.")
