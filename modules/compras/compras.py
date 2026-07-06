"""
Modulo de Compras - HU-03, HU-04 y HU-05.
Funciones para comprar tiquetes, validar duplicados y notificar compras.
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from storage import db
from modules.eventos.eventos import (
    obtener_evento_por_id,
    descontar_cupo,
    restaurar_cupo,
)
from modules.models import Compra, Tiquete, Log


ARCHIVO_COMPRAS = "compras.json"
ARCHIVO_TIQUETES = "tiquetes.json"
ARCHIVO_USUARIOS = "usuarios.json"
ARCHIVO_NOTIFICACIONES = "notificaciones.json"
ARCHIVO_LOGS = "logs.json"


def _registrar_log(accion: str, detalle: str, usuario: str = "sistema") -> None:
    """Registra un evento en el log del sistema."""
    log = Log(accion=accion, detalle=detalle, usuario=usuario)
    db.agregar(ARCHIVO_LOGS, log.a_dict())


def _registrar_notificacion(usuario_id: int, mensaje: str) -> None:
    """HU-05 - Registra una notificacion de compra en notificaciones.json."""
    notificacion = {
        "usuario_id": usuario_id,
        "mensaje": mensaje,
        "leida": False,
    }
    db.agregar(ARCHIVO_NOTIFICACIONES, notificacion)


def existe_compra_duplicada(usuario_id: int, evento_id: int) -> bool:
    """
    HU-04 - Verifica si un usuario ya compro un tiquete para un evento.
    Retorna True si ya existe una compra activa para ese usuario y evento.
    """
    compras = db.leer(ARCHIVO_COMPRAS)
    for c in compras:
        if (
            c.get("usuario_id") == usuario_id
            and c.get("evento_id") == evento_id
            and c.get("estado") == "completada"
        ):
            return True
    return False


def comprar_tiquete(usuario_id: int, evento_id: int, metodo_pago: str = "efectivo") -> dict:
    """
    HU-03 - Comprar un tiquete para un evento.
    Valida: evento existe, hay cupo, no hay compra duplicada.
    Crea tiquete, compra, descuenta cupo y genera notificacion.
    Retorna el registro de compra creado.
    Lanza ValueError con mensaje claro si hay algun problema.
    """
    # Validar que el usuario existe
    usuario = db.buscar_por_id(ARCHIVO_USUARIOS, usuario_id)
    if not usuario:
        raise ValueError(f"No existe un usuario con ID {usuario_id}")

    # Validar que el evento existe y esta activo
    evento = db.buscar_por_id("eventos.json", evento_id)
    if not evento:
        raise ValueError(f"No existe un evento con ID {evento_id}")
    if evento.get("estado") != "activo":
        raise ValueError(f"El evento '{evento.get('nombre')}' no esta activo")

    # HU-04: Validar compra duplicada
    if existe_compra_duplicada(usuario_id, evento_id):
        raise ValueError(
            f"El usuario '{usuario.get('nombre')}' ya compro un tiquete para el evento '{evento.get('nombre')}'"
        )

    # Validar cupo
    if evento["cupo_disponible"] <= 0:
        raise ValueError(f"No hay cupos disponibles para el evento '{evento.get('nombre')}'")

    # Crear tiquete
    tiquete = Tiquete(
        evento_id=evento_id,
        comprador_id=usuario_id,
        precio_pagado=float(evento["precio"]),
    )
    tiquete_creado = db.agregar(ARCHIVO_TIQUETES, tiquete.a_dict())

    # Crear compra
    compra = Compra(
        usuario_id=usuario_id,
        evento_id=evento_id,
        tiquete_id=tiquete_creado["id"],
        monto_total=float(evento["precio"]),
        metodo_pago=metodo_pago,
    )
    compra_creada = db.agregar(ARCHIVO_COMPRAS, compra.a_dict())

    # Descontar cupo
    descontar_cupo(evento_id)

    # HU-05: Generar notificacion
    mensaje = (
        f"Compra exitosa! Tiquete #{tiquete_creado['id']} para '{evento.get('nombre')}'. "
        f"Monto: ${evento['precio']:.2f}. Metodo de pago: {metodo_pago}."
    )
    _registrar_notificacion(usuario_id, mensaje)

    # Registrar en logs
    _registrar_log(
        accion="COMPRA",
        detalle=f"Usuario {usuario.get('nombre')} compro tiquete #{tiquete_creado['id']} "
                f"para evento '{evento.get('nombre')}' por ${evento['precio']:.2f}",
        usuario=usuario.get("nombre"),
    )

    return compra_creada


def obtener_compras_por_usuario(usuario_id: int) -> list[dict]:
    """Retorna todas las compras de un usuario."""
    return db.buscar_por_campo(ARCHIVO_COMPRAS, "usuario_id", usuario_id)


def obtener_compras_por_evento(evento_id: int) -> list[dict]:
    """Retorna todas las compras de un evento."""
    return db.buscar_por_campo(ARCHIVO_COMPRAS, "evento_id", evento_id)


def cancelar_compra(compra_id: int) -> bool:
    """Cancela una compra, restaura el cupo del evento y registra en logs."""
    compra = db.buscar_por_id(ARCHIVO_COMPRAS, compra_id)
    if not compra:
        raise ValueError(f"No existe una compra con ID {compra_id}")
    if compra.get("estado") == "cancelada":
        raise ValueError(f"La compra #{compra_id} ya esta cancelada")

    # Restaurar cupo
    restaurar_cupo(compra["evento_id"])

    # Actualizar estado de la compra
    resultado = db.actualizar(ARCHIVO_COMPRAS, compra_id, {"estado": "cancelada"})

    # Actualizar estado del tiquete
    db.actualizar(ARCHIVO_TIQUETES, compra["tiquete_id"], {"estado": "cancelado"})

    # Registrar en logs
    _registrar_log(
        accion="CANCELACION",
        detalle=f"Compra #{compra_id} cancelada. Tiquete #{compra['tiquete_id']} cancelado.",
    )

    return resultado


def obtener_notificaciones(usuario_id: int) -> list[dict]:
    """Retorna las notificaciones de un usuario."""
    return db.buscar_por_campo(ARCHIVO_NOTIFICACIONES, "usuario_id", usuario_id)
