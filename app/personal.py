"""Administracion local de cuentas y vinculacion con Google Authenticator."""

import argparse
from getpass import getpass
from pathlib import Path

from app.errores import ErrorAplicacion
from app.services.autenticacion import autenticar_personal
from app.services.personal import crear_personal
from app.services.totp import ServicioTotp


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    acciones = parser.add_subparsers(dest="accion", required=True)
    crear = acciones.add_parser("crear", help="Crear una cuenta de personal")
    crear.add_argument("--correo", required=True)
    vincular = acciones.add_parser("vincular", help="Vincular el telefono de una cuenta")
    vincular.add_argument("--correo", required=True)
    vincular.add_argument("--qr", type=Path, required=True)
    args = parser.parse_args()
    try:
        password = getpass("Contrasena (entrada oculta): ")
        if args.accion == "crear":
            if password != getpass("Repite la contrasena: "):
                parser.exit(1, "Las contrasenas deben coincidir.\n")
            crear_personal(args.correo, password)
            print(f"Cuenta de personal creada para {args.correo}.")
            return

        cuenta_id = autenticar_personal(args.correo, password)
        args.qr.parent.mkdir(parents=True, exist_ok=True)
        # La apertura exclusiva impide sobrescribir un archivo existente.
        with args.qr.open("xb") as salida:
            try:
                servicio = ServicioTotp()
                activacion = servicio.preparar_activacion(cuenta_id, etiqueta=args.correo)
                salida.write(activacion.qr_png)
                salida.flush()
                print(f"Abre {args.qr.resolve()} y escanea el QR con Google Authenticator.")
                codigo = getpass("Codigo de seis digitos del telefono: ")
                servicio.confirmar_activacion(cuenta_id, activacion.desafio.token, codigo)
            finally:
                salida.close()
                args.qr.unlink(missing_ok=True)
        print("Telefono vinculado. Usa el siguiente codigo para iniciar sesion.")
    except ErrorAplicacion as error:
        parser.exit(1, f"{error.codigo}: {error.mensaje}\n")
    except (ValueError, OSError):
        parser.exit(1, "Revisa el correo, la longitud de contrasena, la ruta QR y el entorno.\n")


if __name__ == "__main__":
    main()
