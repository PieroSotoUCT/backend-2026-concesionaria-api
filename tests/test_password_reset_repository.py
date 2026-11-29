"""Pruebas de integracion del repositorio de recuperacion."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

from app.models import PasswordResetToken
from app.repositories import recuperacion
from app.security import hash_token
from tests.soporte_bd import base_orm_temporal
from tests.soporte_personal import crear_personal_prueba


class PruebasRepositorioRecuperacion(unittest.TestCase):
    """Comprueba persistencia, consumo y revocacion de tokens."""

    def setUp(self) -> None:
        self.sesiones = self.enterContext(base_orm_temporal())

        self.usuario_id = crear_personal_prueba(
            fabrica_sesiones=self.sesiones,
        )

        self.ahora = datetime.now(timezone.utc).replace(
            tzinfo=None,
            microsecond=0,
        )

    def _crear_token(self, **cambios) -> PasswordResetToken:
        datos = {
            "usuario_id": self.usuario_id,
            "token_hash": hash_token(uuid4().hex),
            "created_at": self.ahora,
            "expires_at": self.ahora + timedelta(minutes=15),
        }

        datos.update(cambios)

        return PasswordResetToken(**datos)

    def _guardar(self, **cambios) -> PasswordResetToken:
        with self.sesiones.begin() as session:
            return recuperacion.guardar(
                session,
                self._crear_token(**cambios),
            )

    def test_guardar_asigna_identificador(self) -> None:
        token = self._guardar()

        self.assertGreater(token.id, 0)

    def test_buscar_por_hash_existente(self) -> None:
        token = self._guardar()

        with self.sesiones() as session:
            encontrado = recuperacion.buscar_por_hash(
                session,
                token.token_hash,
            )

            self.assertIsNotNone(encontrado)
            self.assertEqual(encontrado.id, token.id)
            self.assertEqual(
                encontrado.usuario_id,
                self.usuario_id,
            )

    def test_buscar_hash_inexistente(self) -> None:
        with self.sesiones() as session:
            encontrado = recuperacion.buscar_por_hash(
                session,
                hash_token("inexistente"),
            )

            self.assertIsNone(encontrado)

    def test_buscar_con_bloqueo(self) -> None:
        token = self._guardar()

        with self.sesiones.begin() as session:
            encontrado = recuperacion.buscar_por_hash(
                session,
                token.token_hash,
                bloquear=True,
            )

            self.assertIsNotNone(encontrado)
            self.assertEqual(encontrado.id, token.id)

    def test_contar_solicitudes_en_ventana(self) -> None:
        self._guardar()
        self._guardar(
            created_at=self.ahora - timedelta(minutes=5),
        )
        self._guardar(
            created_at=self.ahora - timedelta(minutes=30),
            expires_at=self.ahora - timedelta(minutes=15),
        )

        with self.sesiones() as session:
            cantidad = recuperacion.contar_solicitudes_desde(
                session,
                self.usuario_id,
                self.ahora - timedelta(minutes=15),
            )

            self.assertEqual(cantidad, 2)

    def test_contador_incluye_tokens_consumidos_y_revocados(
        self,
    ) -> None:
        self._guardar(used_at=self.ahora)
        self._guardar(revoked_at=self.ahora)

        with self.sesiones() as session:
            cantidad = recuperacion.contar_solicitudes_desde(
                session,
                self.usuario_id,
                self.ahora - timedelta(minutes=15),
            )

            self.assertEqual(cantidad, 2)

    def test_contador_aisla_usuarios(self) -> None:
        otro_usuario = crear_personal_prueba(
            fabrica_sesiones=self.sesiones,
        )

        self._guardar()
        self._guardar(usuario_id=otro_usuario)

        with self.sesiones() as session:
            cantidad = recuperacion.contar_solicitudes_desde(
                session,
                self.usuario_id,
                self.ahora - timedelta(minutes=15),
            )

            self.assertEqual(cantidad, 1)

    def test_consumir_token_valido(self) -> None:
        token = self._guardar()

        with self.sesiones.begin() as session:
            resultado = recuperacion.consumir(
                session,
                token.id,
                self.ahora,
            )

            self.assertTrue(resultado)

        with self.sesiones() as session:
            registro = session.get(
                PasswordResetToken,
                token.id,
            )

            self.assertEqual(registro.used_at, self.ahora)

    def test_consumir_token_dos_veces_se_rechaza(self) -> None:
        token = self._guardar()

        with self.sesiones.begin() as session:
            primero = recuperacion.consumir(
                session,
                token.id,
                self.ahora,
            )

            segundo = recuperacion.consumir(
                session,
                token.id,
                self.ahora,
            )

            self.assertTrue(primero)
            self.assertFalse(segundo)

    def test_consumir_token_expirado_se_rechaza(self) -> None:
        token = self._guardar(
            created_at=self.ahora - timedelta(minutes=20),
            expires_at=self.ahora - timedelta(minutes=5),
        )

        with self.sesiones.begin() as session:
            self.assertFalse(
                recuperacion.consumir(
                    session,
                    token.id,
                    self.ahora,
                )
            )

    def test_consumir_token_en_limite_de_expiracion(
        self,
    ) -> None:
        token = self._guardar(
            created_at=self.ahora - timedelta(minutes=15),
            expires_at=self.ahora,
        )

        with self.sesiones.begin() as session:
            self.assertFalse(
                recuperacion.consumir(
                    session,
                    token.id,
                    self.ahora,
                )
            )

    def test_consumir_token_revocado_se_rechaza(self) -> None:
        token = self._guardar(revoked_at=self.ahora)

        with self.sesiones.begin() as session:
            self.assertFalse(
                recuperacion.consumir(
                    session,
                    token.id,
                    self.ahora,
                )
            )

    def test_consumir_token_futuro_se_rechaza(self) -> None:
        token = self._guardar(
            created_at=self.ahora + timedelta(minutes=1),
        )

        with self.sesiones.begin() as session:
            self.assertFalse(
                recuperacion.consumir(
                    session,
                    token.id,
                    self.ahora,
                )
            )

    def test_consumir_token_inexistente(self) -> None:
        with self.sesiones.begin() as session:
            self.assertFalse(
                recuperacion.consumir(
                    session,
                    999_999,
                    self.ahora,
                )
            )

    def test_revocar_solo_tokens_pendientes(self) -> None:
        pendiente = self._guardar()
        utilizado = self._guardar(used_at=self.ahora)

        fecha_anterior = self.ahora - timedelta(minutes=1)

        revocado = self._guardar(
            created_at=self.ahora - timedelta(minutes=2),
            revoked_at=fecha_anterior,
        )

        expirado = self._guardar(
            created_at=self.ahora - timedelta(minutes=20),
            expires_at=self.ahora - timedelta(minutes=5),
        )

        with self.sesiones.begin() as session:
            cantidad = recuperacion.revocar_pendientes(
                session,
                self.usuario_id,
                self.ahora,
            )

            self.assertEqual(cantidad, 1)

        with self.sesiones() as session:
            self.assertEqual(
                session.get(
                    PasswordResetToken,
                    pendiente.id,
                ).revoked_at,
                self.ahora,
            )

            self.assertIsNone(
                session.get(
                    PasswordResetToken,
                    utilizado.id,
                ).revoked_at
            )

            self.assertEqual(
                session.get(
                    PasswordResetToken,
                    revocado.id,
                ).revoked_at,
                fecha_anterior,
            )

            self.assertIsNone(
                session.get(
                    PasswordResetToken,
                    expirado.id,
                ).revoked_at
            )

    def test_revocacion_no_afecta_otro_usuario(self) -> None:
        otro_usuario = crear_personal_prueba(
            fabrica_sesiones=self.sesiones,
        )

        propio = self._guardar()
        ajeno = self._guardar(usuario_id=otro_usuario)

        with self.sesiones.begin() as session:
            cantidad = recuperacion.revocar_pendientes(
                session,
                self.usuario_id,
                self.ahora,
            )

            self.assertEqual(cantidad, 1)

        with self.sesiones() as session:
            self.assertIsNotNone(
                session.get(
                    PasswordResetToken,
                    propio.id,
                ).revoked_at
            )

            self.assertIsNone(
                session.get(
                    PasswordResetToken,
                    ajeno.id,
                ).revoked_at
            )

    def test_consumo_se_revierte_con_rollback(self) -> None:
        token = self._guardar()

        with self.assertRaises(RuntimeError):
            with self.sesiones.begin() as session:
                self.assertTrue(
                    recuperacion.consumir(
                        session,
                        token.id,
                        self.ahora,
                    )
                )

                raise RuntimeError("Fallo simulado")

        with self.sesiones() as session:
            registro = session.get(
                PasswordResetToken,
                token.id,
            )

            self.assertIsNone(registro.used_at)

    def test_dos_consumos_simultaneos_solo_permiten_uno(
        self,
    ) -> None:
        token = self._guardar()
        barrera = Barrier(2)

        def consumir() -> bool:
            with self.sesiones.begin() as session:
                barrera.wait(timeout=10)

                return recuperacion.consumir(
                    session,
                    token.id,
                    self.ahora,
                )

        with ThreadPoolExecutor(max_workers=2) as ejecutor:
            primero = ejecutor.submit(consumir)
            segundo = ejecutor.submit(consumir)

            resultados = [
                primero.result(timeout=15),
                segundo.result(timeout=15),
            ]

        self.assertEqual(resultados.count(True), 1)
        self.assertEqual(resultados.count(False), 1)


if __name__ == "__main__":
    unittest.main()
