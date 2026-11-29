"""Pruebas de persistencia de tokens de recuperacion."""

import hashlib
import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import PasswordResetToken, Usuario
from tests.soporte_bd import base_orm_temporal
from tests.soporte_personal import crear_personal_prueba


class PruebasPasswordResetORM(unittest.TestCase):
    """Comprueba las restricciones del modelo de recuperacion."""

    def setUp(self) -> None:
        self.sesiones = self.enterContext(base_orm_temporal())

        self.usuario_id = crear_personal_prueba(
            fabrica_sesiones=self.sesiones,
        )

        self.ahora = datetime.now(timezone.utc).replace(
            tzinfo=None,
        )

        self.expiracion = self.ahora + timedelta(minutes=15)

    @staticmethod
    def _huella(valor: str) -> str:
        """Genera una huella SHA-256 para las pruebas."""
        return hashlib.sha256(valor.encode("utf-8")).hexdigest()

    def _crear_token(self, **cambios) -> PasswordResetToken:
        """Construye un token con valores validos."""

        datos = {
            "usuario_id": self.usuario_id,
            "token_hash": self._huella("token-prueba"),
            "created_at": self.ahora,
            "expires_at": self.expiracion,
        }

        datos.update(cambios)

        return PasswordResetToken(**datos)

    def _guardar_token(self, **cambios) -> int:
        """Persiste un token y devuelve su identificador."""

        with self.sesiones.begin() as session:
            token = self._crear_token(**cambios)

            session.add(token)
            session.flush()

            return token.id

    def _comprobar_rechazo(self, **cambios) -> None:
        """Comprueba que una restriccion impide guardar el token."""

        with self.assertRaises(IntegrityError):
            with self.sesiones.begin() as session:
                session.add(self._crear_token(**cambios))
                session.flush()

    def test_persistencia_token_valido(self) -> None:
        token_id = self._guardar_token()

        with self.sesiones() as session:
            token = session.get(PasswordResetToken, token_id)

            self.assertIsNotNone(token)
            self.assertEqual(token.usuario_id, self.usuario_id)
            self.assertEqual(
                token.token_hash,
                self._huella("token-prueba"),
            )
            self.assertEqual(token.created_at, self.ahora)
            self.assertEqual(token.expires_at, self.expiracion)
            self.assertIsNone(token.used_at)
            self.assertIsNone(token.revoked_at)

    def test_relacion_con_usuario(self) -> None:
        token_id = self._guardar_token()

        with self.sesiones() as session:
            token = session.get(PasswordResetToken, token_id)

            self.assertIsInstance(token.usuario, Usuario)
            self.assertEqual(
                token.usuario.id,
                self.usuario_id,
            )

    def test_huella_duplicada_se_rechaza(self) -> None:
        self._guardar_token()

        self._comprobar_rechazo()

    def test_usuario_inexistente_se_rechaza(self) -> None:
        self._comprobar_rechazo(
            usuario_id=999999,
        )

    def test_expiracion_anterior_se_rechaza(self) -> None:
        self._comprobar_rechazo(
            expires_at=self.ahora - timedelta(seconds=1),
        )

    def test_expiracion_igual_a_emision_se_rechaza(self) -> None:
        self._comprobar_rechazo(
            expires_at=self.ahora,
        )

    def test_usuario_puede_tener_varios_tokens(self) -> None:
        primer_id = self._guardar_token()

        segundo_id = self._guardar_token(
            token_hash=self._huella("segundo-token"),
        )

        self.assertNotEqual(primer_id, segundo_id)

        with self.sesiones() as session:
            tokens = session.scalars(
                select(PasswordResetToken).where(
                    PasswordResetToken.usuario_id == self.usuario_id,
                )
            ).all()

            self.assertEqual(len(tokens), 2)

    def test_persistencia_fecha_de_consumo(self) -> None:
        token_id = self._guardar_token()

        consumo = self.ahora + timedelta(minutes=2)

        with self.sesiones.begin() as session:
            token = session.get(PasswordResetToken, token_id)
            token.used_at = consumo

        with self.sesiones() as session:
            token = session.get(PasswordResetToken, token_id)

            self.assertEqual(token.used_at, consumo)
            self.assertIsNone(token.revoked_at)

    def test_persistencia_fecha_de_revocacion(self) -> None:
        token_id = self._guardar_token()

        revocacion = self.ahora + timedelta(minutes=3)

        with self.sesiones.begin() as session:
            token = session.get(PasswordResetToken, token_id)
            token.revoked_at = revocacion

        with self.sesiones() as session:
            token = session.get(PasswordResetToken, token_id)

            self.assertEqual(token.revoked_at, revocacion)
            self.assertIsNone(token.used_at)

    def test_persistencia_entre_sesiones(self) -> None:
        token_id = self._guardar_token()

        with self.sesiones() as primera_sesion:
            token = primera_sesion.get(
                PasswordResetToken,
                token_id,
            )

            huella = token.token_hash

        with self.sesiones() as segunda_sesion:
            token = segunda_sesion.get(
                PasswordResetToken,
                token_id,
            )

            self.assertIsNotNone(token)
            self.assertEqual(token.token_hash, huella)
            self.assertEqual(token.usuario_id, self.usuario_id)


if __name__ == "__main__":
    unittest.main()
