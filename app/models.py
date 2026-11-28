"""Modelos ORM de las entidades de la concesionaria."""

from datetime import date

from sqlalchemy import BigInteger, Date, ForeignKey, Integer, LargeBinary, String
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
    __table_args__ = {"sqlite_autoincrement": True}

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
