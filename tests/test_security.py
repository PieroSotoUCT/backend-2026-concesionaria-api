"""Pruebas unitarias de emision y validacion de access JWT."""

import secrets
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt

from app.errores import ErrorAplicacion
from app.security import Principal, crear_access_token, validar_access_token


class PruebasAccessJwt(unittest.TestCase):
    def setUp(self) -> None:
        self.secreto = secrets.token_hex(32)
        parche = patch.dict("os.environ", {"CONCESIONARIA_JWT_SECRET": self.secreto})
        parche.start()
        self.addCleanup(parche.stop)
        ahora = datetime.now(timezone.utc)
        self.claims = {
            "iss": "concesionaria-api",
            "aud": "concesionaria-api",
            "sub": "7",
            "principal_type": "cliente",
            "purpose": "access",
            "permissions": [],
            "token_version": 2,
            "sid": "familia-prueba",
            "mfa": False,
            "iat": ahora,
            "exp": ahora + timedelta(minutes=5),
            "jti": secrets.token_urlsafe(16),
        }

    def _token(self, algoritmo: str = "HS256") -> str:
        return jwt.encode(self.claims, self.secreto, algorithm=algoritmo)

    def assert_token_invalido(self, token: str) -> None:
        with self.assertRaises(ErrorAplicacion) as contexto:
            validar_access_token(token)
        self.assertEqual(contexto.exception.estado_http, 401)
        self.assertEqual(contexto.exception.codigo, "INVALID_ACCESS_TOKEN")

    def test_token_emitido_se_valida(self) -> None:
        token, expira = crear_access_token(
            Principal("cliente", 7, frozenset()),
            2,
            "familia-prueba",
            mfa=False,
        )
        claims = validar_access_token(token)
        self.assertEqual(claims["sub"], "7")
        self.assertEqual(claims["purpose"], "access")
        self.assertEqual(claims["exp"] - claims["iat"], 18000)
        self.assertGreater(expira, datetime.now(timezone.utc))

    def test_token_alterado_se_rechaza(self) -> None:
        token = self._token()
        reemplazo = "A" if token[-1] != "A" else "B"
        self.assert_token_invalido(token[:-1] + reemplazo)

    def test_token_expirado_se_rechaza(self) -> None:
        self.claims["exp"] = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.assert_token_invalido(self._token())

    def test_token_de_otro_proposito_se_rechaza(self) -> None:
        self.claims["purpose"] = "refresh"
        self.assert_token_invalido(self._token())

    def test_algoritmo_no_permitido_se_rechaza(self) -> None:
        self.assert_token_invalido(self._token("HS512"))

    def test_sujeto_no_numerico_se_rechaza(self) -> None:
        self.claims["sub"] = "cliente-7"
        self.assert_token_invalido(self._token())


if __name__ == "__main__":
    unittest.main()
