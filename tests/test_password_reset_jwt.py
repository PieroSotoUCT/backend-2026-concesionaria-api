"""Pruebas unitarias de JWT de recuperacion de contrasena."""

import os
import secrets
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt

from app.errores import ErrorAplicacion
from app.security import (
    ALGORITMO_JWT,
    AUDIENCIA_PASSWORD_RESET,
    DURACION_PASSWORD_RESET,
    Principal,
    crear_access_token,
    crear_password_reset_token,
    hash_token,
    validar_access_token,
    validar_password_reset_token,
)


class PruebasPasswordResetJWT(unittest.TestCase):
    """Comprueba la seguridad de los JWT de recuperacion."""

    def setUp(self) -> None:
        self.secreto = secrets.token_urlsafe(64)

        self.enterContext(
            patch.dict(
                os.environ,
                {"CONCESIONARIA_JWT_SECRET": self.secreto},
            )
        )

    def _claims(self) -> dict:
        ahora = datetime.now(timezone.utc)

        return {
            "iss": "concesionaria-api",
            "aud": AUDIENCIA_PASSWORD_RESET,
            "sub": "1",
            "purpose": "password_reset",
            "iat": int(ahora.timestamp()),
            "exp": int((ahora + DURACION_PASSWORD_RESET).timestamp()),
            "jti": secrets.token_urlsafe(32),
        }

    def _firmar(self, claims: dict) -> str:
        return jwt.encode(
            claims,
            self.secreto,
            algorithm=ALGORITMO_JWT,
        )

    def _comprobar_rechazo(self, token: str) -> None:
        with self.assertRaises(ErrorAplicacion):
            validar_password_reset_token(token)

    def test_token_valido_devuelve_usuario(self) -> None:
        token, _ = crear_password_reset_token(15)

        self.assertEqual(
            validar_password_reset_token(token),
            15,
        )

    def test_duracion_de_quince_minutos(self) -> None:
        token, expiracion = crear_password_reset_token(1)

        claims = jwt.decode(
            token,
            self.secreto,
            algorithms=[ALGORITMO_JWT],
            audience=AUDIENCIA_PASSWORD_RESET,
        )

        self.assertEqual(
            claims["exp"] - claims["iat"],
            900,
        )

        self.assertEqual(
            claims["exp"],
            int(expiracion.timestamp()),
        )

    def test_tokens_del_mismo_usuario_son_distintos(self) -> None:
        primero, _ = crear_password_reset_token(1)
        segundo, _ = crear_password_reset_token(1)

        self.assertNotEqual(primero, segundo)
        self.assertNotEqual(
            hash_token(primero),
            hash_token(segundo),
        )

    def test_token_expirado_se_rechaza(self) -> None:
        claims = self._claims()

        ahora = datetime.now(timezone.utc)

        claims["iat"] = int((ahora - timedelta(minutes=16)).timestamp())
        claims["exp"] = int((ahora - timedelta(minutes=1)).timestamp())

        self._comprobar_rechazo(
            self._firmar(claims),
        )

    def test_firma_incorrecta_se_rechaza(self) -> None:
        token = jwt.encode(
            self._claims(),
            secrets.token_urlsafe(32),
            algorithm=ALGORITMO_JWT,
        )

        self._comprobar_rechazo(token)

    def test_proposito_incorrecto_se_rechaza(self) -> None:
        claims = self._claims()
        claims["purpose"] = "access"

        self._comprobar_rechazo(
            self._firmar(claims),
        )

    def test_audiencia_incorrecta_se_rechaza(self) -> None:
        claims = self._claims()
        claims["aud"] = "concesionaria-api"

        self._comprobar_rechazo(
            self._firmar(claims),
        )

    def test_emisor_incorrecto_se_rechaza(self) -> None:
        claims = self._claims()
        claims["iss"] = "otro-emisor"

        self._comprobar_rechazo(
            self._firmar(claims),
        )

    def test_sujeto_invalido_se_rechaza(self) -> None:
        for sujeto in ("0", "-1", "abc", ""):
            with self.subTest(sujeto=sujeto):
                claims = self._claims()
                claims["sub"] = sujeto

                self._comprobar_rechazo(
                    self._firmar(claims),
                )

    def test_claims_obligatorios(self) -> None:
        for campo in (
            "iss",
            "aud",
            "sub",
            "purpose",
            "iat",
            "exp",
            "jti",
        ):
            with self.subTest(campo=campo):
                claims = self._claims()
                del claims[campo]

                self._comprobar_rechazo(
                    self._firmar(claims),
                )

    def test_duracion_excesiva_se_rechaza(self) -> None:
        claims = self._claims()
        claims["exp"] = claims["iat"] + 3600

        self._comprobar_rechazo(
            self._firmar(claims),
        )

    def test_algoritmo_distinto_se_rechaza(self) -> None:
        token = jwt.encode(
            self._claims(),
            self.secreto,
            algorithm="HS512",
        )

        self._comprobar_rechazo(token)

    def test_access_no_sirve_para_recuperacion(self) -> None:
        token, _ = crear_access_token(
            Principal("cliente", 1, frozenset()),
            0,
            "familia-prueba",
            mfa=False,
        )

        self._comprobar_rechazo(token)

    def test_recuperacion_no_sirve_como_access(self) -> None:
        token, _ = crear_password_reset_token(1)

        with self.assertRaises(ErrorAplicacion):
            validar_access_token(token)

    def test_identificador_invalido_no_emite_token(self) -> None:
        for usuario_id in (0, -1, True, "1"):
            with self.subTest(usuario_id=usuario_id):
                with self.assertRaises(ValueError):
                    crear_password_reset_token(usuario_id)

    def test_token_malformado_se_rechaza(self) -> None:
        self._comprobar_rechazo("token-invalido")

    def test_jti_vacio_se_rechaza(self) -> None:
        claims = self._claims()
        claims["jti"] = ""

        self._comprobar_rechazo(
            self._firmar(claims),
        )


if __name__ == "__main__":
    unittest.main()
