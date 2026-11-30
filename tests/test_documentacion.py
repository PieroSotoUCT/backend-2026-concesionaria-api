"""Contrato de Swagger y comportamiento del interceptor en JavaScript real."""

import shutil
import subprocess
import unittest

from fastapi.testclient import TestClient

from app.documentacion import INTERCEPTOR
from app.main import app


class PruebasDocumentacion(unittest.TestCase):
    def test_docs_habilita_cookies_y_no_agrega_operaciones_de_negocio(self):
        with TestClient(app) as client:
            respuesta = client.get("/docs")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('"withCredentials": true', respuesta.text)
        self.assertIn(INTERCEPTOR, respuesta.text)
        self.assertNotIn("/docs", app.openapi()["paths"])

    @unittest.skipUnless(shutil.which("node"), "Se requiere Node para ejecutar JavaScript")
    def test_interceptor_csrf_solo_para_sesiones_del_mismo_origen(self):
        script = (
            "const assert = require('node:assert/strict'); const config = {"
            + INTERCEPTOR
            + "};"
            + r"""
const window = {location:{href:'https://api.example.com/docs',origin:'https://api.example.com'}};
const document = {cookie:'otra=valor; csrf_token=prueba%2Dcsrf'};
for (const ruta of ['/auth/refresh','/auth/logout']) {
  const req = {url:ruta,method:'POST',body:'{"refresh_token":"ejemplo"}',headers:{}};
  const resultado=config.requestInterceptor(req);
  assert.equal(resultado.headers['X-CSRF-Token'],'prueba-csrf');
  assert.equal(resultado.body,'null');
}
for (const [url,method] of [
 ['/openapi.json',undefined],
 ['https://otro.example.com/auth/refresh','POST'],['/vehiculos','POST'],['/auth/refresh','GET']
]) {
 const req={url,method,body:'original',headers:{}};
 config.requestInterceptor(req);
 assert.equal(req.headers['X-CSRF-Token'],undefined);
 assert.equal(req.body,'original');
}
document.cookie='';
const manual={url:'/auth/refresh',method:'POST',headers:{},body:'manual'};
config.requestInterceptor(manual);
assert.equal(manual.body,'manual');
"""
        )
        subprocess.run(
            [shutil.which("node"), "-"], input=script, text=True, check=True, capture_output=True
        )
