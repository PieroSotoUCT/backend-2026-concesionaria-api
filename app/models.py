"""Modelos ORM de las entidades de la concesionaria."""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Sucursal(Base):
    __tablename__ = "sucursales"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    direccion: Mapped[str] = mapped_column(String(200), nullable=False)
    ciudad: Mapped[str] = mapped_column(String(100), nullable=False)
    telefono: Mapped[str] = mapped_column(String(30), nullable=False)
    horario_atencion: Mapped[str] = mapped_column(String(120), nullable=False)
    vehiculos: Mapped[list["Vehiculo"]] = relationship(back_populates="sucursal")


class Cliente(Base):
    __tablename__ = "clientes"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rut: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    correo: Mapped[str] = mapped_column(String(254), nullable=False)
    telefono: Mapped[str] = mapped_column(String(30), nullable=False)
    direccion: Mapped[str] = mapped_column(String(200), nullable=False)
    reservas: Mapped[list["Reserva"]] = relationship(back_populates="cliente")
    usuario: Mapped["Usuario | None"] = relationship(back_populates="cliente")


class Usuario(Base):
    """Cuenta de autenticacion independiente de los datos comerciales."""

    __tablename__ = "usuarios"
    __table_args__ = (
        UniqueConstraint("correo", name="uq_usuarios_correo"),
        UniqueConstraint("cliente_id", name="uq_usuarios_cliente_id"),
        CheckConstraint(
            "rol IN ('cliente', 'personal')",
            name="ck_usuarios_rol",
        ),
        CheckConstraint(
            "estado IN ('activo', 'inactivo')",
            name="ck_usuarios_estado",
        ),
        CheckConstraint(
            "intentos_fallidos >= 0",
            name="ck_usuarios_intentos_fallidos",
        ),
        CheckConstraint(
            "(rol = 'cliente' AND cliente_id IS NOT NULL) OR "
            "(rol = 'personal' AND cliente_id IS NULL)",
            name="ck_usuarios_rol_cliente",
        ),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    cliente_id: Mapped[int | None] = mapped_column(
        ForeignKey("clientes.id"),
        nullable=True,
    )

    correo: Mapped[str] = mapped_column(String(254), nullable=False)

    contrasena_hash: Mapped[str] = mapped_column(
        String(256),
        nullable=False,
    )

    rol: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    estado: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="activo",
        server_default="activo",
    )

    intentos_fallidos: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    bloqueado_hasta: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )

    cliente: Mapped["Cliente | None"] = relationship(
        back_populates="usuario",
    )


class AuthPrincipal(Base):
    __tablename__ = "auth_principals"
    __table_args__ = (UniqueConstraint("tipo", "principal_id", name="uq_auth_principal_tipo_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    principal_id: Mapped[int] = mapped_column(Integer, nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    family_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    principal_type: Mapped[str] = mapped_column(String(20), nullable=False)
    principal_id: Mapped[int] = mapped_column(Integer, nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False)
    permissions_json: Mapped[str] = mapped_column(String(500), nullable=False, default="[]")
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    csrf_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Vehiculo(Base):
    __tablename__ = "vehiculos"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    marca: Mapped[str] = mapped_column(String(50), nullable=False)
    modelo: Mapped[str] = mapped_column(String(50), nullable=False)
    anio: Mapped[int] = mapped_column(Integer, nullable=False)
    precio: Mapped[int] = mapped_column(Integer, nullable=False)
    kilometraje: Mapped[int] = mapped_column(Integer, nullable=False)
    transmision: Mapped[str] = mapped_column(String(20), nullable=False)
    condicion: Mapped[str] = mapped_column(String(20), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    sucursal_id: Mapped[int] = mapped_column(ForeignKey("sucursales.id"), nullable=False)
    sucursal: Mapped[Sucursal] = relationship(back_populates="vehiculos")
    reservas: Mapped[list["Reserva"]] = relationship(back_populates="vehiculo")


class Reserva(Base):
    __tablename__ = "reservas"
    __table_args__ = (
        Index(
            "uq_reserva_activa_vehiculo",
            "vehiculo_id",
            unique=True,
            sqlite_where=text("estado = 'activa'"),
            postgresql_where=text("estado = 'activa'"),
        ),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), nullable=False)
    vehiculo_id: Mapped[int] = mapped_column(ForeignKey("vehiculos.id"), nullable=False)
    fecha_reserva: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_vencimiento: Mapped[date] = mapped_column(Date, nullable=False)
    monto_reserva: Mapped[int] = mapped_column(Integer, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    cliente: Mapped[Cliente] = relationship(back_populates="reservas")
    vehiculo: Mapped[Vehiculo] = relationship(back_populates="reservas")


class FactorTotp(Base):
    __tablename__ = "factores_totp"

    cuenta_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    secreto_cifrado: Mapped[bytes] = mapped_column(LargeBinary)
    ultimo_paso: Mapped[int | None] = mapped_column(BigInteger)
    desafio_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    vence_en: Mapped[int | None] = mapped_column(BigInteger)
    intentos_fallidos: Mapped[int] = mapped_column(Integer, default=0)
    ventana_hasta: Mapped[int] = mapped_column(BigInteger, default=0)
    version: Mapped[int] = mapped_column(Integer, default=0)


class PasswordResetToken(Base):
    """Registro persistente de un token de recuperacion de uso unico."""

    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_password_reset_token_hash"),
        CheckConstraint("expires_at > created_at", name="ck_reset_token_expiracion"),
        Index("ix_password_reset_tokens_usuario_id", "usuario_id"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    usuario: Mapped[Usuario] = relationship()


class LimiteRecuperacionIP(Base):
    """Contador persistente de solicitudes por origen de red."""

    __tablename__ = "limites_recuperacion_ip"
    __table_args__ = (
        CheckConstraint("solicitudes > 0", name="ck_limite_ip_solicitudes"),
        CheckConstraint("ventana_fin > ventana_inicio", name="ck_limite_ip_ventana"),
        Index("ix_limite_ip_ventana_fin", "ventana_fin"),
    )

    ip_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    solicitudes: Mapped[int] = mapped_column(Integer, nullable=False)
    ventana_inicio: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ventana_fin: Mapped[datetime] = mapped_column(DateTime, nullable=False)
