"""Pruebas unitarias de hashing y politica de contrasenas."""

import hashlib
import unittest

from app.security import (
    ITERACIONES_PASSWORD,
    hash_password,
    password_needs_rehash,
    verify_password,
)


class PruebasPassword(unittest.TestCase):
    PASSWORD = "MiContrasenaSegura2026!"

    def _generar_hash_pbkdf2(self, password: str) -> str:
        """Genera un hash compatible con la implementacion anterior."""
        salt = bytes.fromhex("00112233445566778899aabbccddeeff")

        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            ITERACIONES_PASSWORD,
        )

        return f"pbkdf2_sha256${ITERACIONES_PASSWORD}${salt.hex()}${digest.hex()}"

    def test_hash_utiliza_argon2id(self):
        """Las nuevas contrasenas utilizan Argon2id."""
        hashed = hash_password(self.PASSWORD)

        self.assertTrue(hashed.startswith("$argon2id$"))
        self.assertNotIn(self.PASSWORD, hashed)

    def test_contrasena_correcta(self):
        """Una contrasena correcta supera la verificacion."""
        hashed = hash_password(self.PASSWORD)

        self.assertTrue(verify_password(self.PASSWORD, hashed))

    def test_contrasena_incorrecta(self):
        """Una contrasena incorrecta se rechaza."""
        hashed = hash_password(self.PASSWORD)

        self.assertFalse(verify_password("ContrasenaIncorrecta!", hashed))

    def test_salt_aleatorio_genera_hashes_distintos(self):
        """La misma contrasena genera hashes diferentes."""
        primer_hash = hash_password(self.PASSWORD)
        segundo_hash = hash_password(self.PASSWORD)

        self.assertNotEqual(primer_hash, segundo_hash)

        self.assertTrue(verify_password(self.PASSWORD, primer_hash))
        self.assertTrue(verify_password(self.PASSWORD, segundo_hash))

    def test_contrasena_demasiado_corta(self):
        """Se rechazan contrasenas menores de 12 caracteres."""
        with self.assertRaises(ValueError):
            hash_password("a" * 11)

    def test_contrasena_demasiado_larga(self):
        """Se rechazan contrasenas mayores de 128 caracteres."""
        with self.assertRaises(ValueError):
            hash_password("a" * 129)

    def test_limites_de_longitud_permitidos(self):
        """Se aceptan contrasenas de 12 y 128 caracteres."""
        for longitud in (12, 128):
            with self.subTest(longitud=longitud):
                password = "a" * longitud
                hashed = hash_password(password)

                self.assertTrue(verify_password(password, hashed))

    def test_hashes_invalidos_se_rechazan(self):
        """Los hashes invalidos no provocan errores de autenticacion."""
        hashes_invalidos = (
            None,
            "",
            "hash_desconocido",
            "$argon2id$hash_invalido",
            "pbkdf2_sha256$600000$invalido$invalido",
            "pbkdf2_sha256$1$00$00",
        )

        for hashed in hashes_invalidos:
            with self.subTest(hashed=hashed):
                self.assertFalse(verify_password(self.PASSWORD, hashed))

    def test_compatibilidad_con_pbkdf2(self):
        """Las contrasenas antiguas continuan siendo validas."""
        hashed = self._generar_hash_pbkdf2(self.PASSWORD)

        self.assertTrue(verify_password(self.PASSWORD, hashed))

        self.assertFalse(verify_password("ContrasenaIncorrecta!", hashed))

    def test_pbkdf2_necesita_actualizacion(self):
        """Los hashes antiguos deben migrarse a Argon2id."""
        hashed = self._generar_hash_pbkdf2(self.PASSWORD)

        self.assertTrue(password_needs_rehash(hashed))

    def test_argon2id_vigente_no_necesita_actualizacion(self):
        """Un hash con la politica vigente no necesita actualizarse."""
        hashed = hash_password(self.PASSWORD)

        self.assertFalse(password_needs_rehash(hashed))


if __name__ == "__main__":
    unittest.main()
