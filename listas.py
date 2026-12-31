#!/usr/bin/env python3
"""Pone o quita un chat de una lista de WhatsApp. Sin --confirmado solo muestra qué cambiaría."""
import argparse
import sys

import enviar
import leer


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("accion", choices=["poner", "quitar"])
    p.add_argument("nombre", help="nombre o identificador del chat")
    p.add_argument("lista", help="nombre o identificador de la lista")
    p.add_argument("--cuenta", choices=leer.cuentas())
    p.add_argument("--confirmado", action="store_true", help="cambia ya: el usuario confirmó en el chat este cambio")
    a = p.parse_args()

    hallados = leer.encontrar(a.nombre, [a.cuenta] if a.cuenta else leer.cuentas())
    if len(hallados) != 1:
        print("Ningún chat coincide." if not hallados else "Hay varios posibles. Pregunta cuál y repite con su identificador y --cuenta:")
        leer.mostrar_chats(hallados)
        sys.exit(2)
    chat = hallados[0]
    etiqueta = leer.buscar_lista(a.lista, chat["cuenta"])
    nombres = leer.listas(chat["cuenta"])
    if leer.normal(nombres[etiqueta]) in leer.AUTOMATICAS:
        sys.exit(f"«{nombres[etiqueta]}» la llena WhatsApp solo: no se puede cambiar a mano.")

    def actuales():
        return leer.rpc(chat["cuenta"], "chat.labels", chat_jid=chat["jid"])["label_ids"] or []

    poner = a.accion == "poner"
    antes = actuales()
    if (etiqueta in antes) == poner:
        return print(f"SIN CAMBIOS: {chat['title']} {'ya está' if poner else 'no está'} en «{nombres[etiqueta]}».")
    print(f"{'Poner' if poner else 'Quitar'}: {chat['title']} ({'grupo' if chat['is_group'] else 'chat directo'}, "
          f"cuenta {chat['cuenta']}, {chat['jid']})\nLista: {nombres[etiqueta]} (identificador {etiqueta})\n"
          f"Hoy está en: {', '.join(nombres.get(i, i) for i in antes) or 'ninguna'}")
    if not a.confirmado:
        sys.exit("NO CAMBIADO: falta que el usuario lo confirme en el chat. Después, repite igual con --confirmado.")
    r = enviar.llamar(chat["cuenta"], "chat.label", {"chat_jid": chat["jid"], "label_id": etiqueta, "value": poner})
    if r.returncode or (etiqueta in actuales()) != poner:
        sys.exit(f"FALLÓ: revisa las listas del chat antes de repetir. {(r.stderr or r.stdout).strip()}")
    print("CAMBIADO.")


if __name__ == "__main__":
    main()
