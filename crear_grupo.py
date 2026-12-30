#!/usr/bin/env python3
"""Crea un grupo en WhatsAppGo, solo si el usuario pulsa «Crear grupo» en la ventana que se abre."""
import argparse
import json
import sys

import enviar
import leer


def integrante(buscado, cuenta):
    """El chat directo de esa persona, por teléfono, nombre o identificador. Si hay duda no elige."""
    if telefono := enviar.numero(buscado):
        return enviar.chat_de_numero(telefono, cuenta)
    hallados = [c for c in leer.encontrar(buscado, [cuenta]) if not c["is_group"]]
    if len(hallados) != 1:
        print(f"Ningún chat directo de la cuenta {cuenta} coincide con «{buscado}». Usa su teléfono con + y clave de país."
              if not hallados else f"Varios coinciden con «{buscado}». Pregunta cuál y repite con su identificador:")
        leer.mostrar_chats(hallados)
        sys.exit(2)
    return hallados[0]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("nombre", help="nombre del grupo")
    p.add_argument("--con", action="append", required=True, metavar="QUIEN",
                   help="teléfono con + y clave de país, o nombre de un chat directo; uno por persona")
    p.add_argument("--cuenta", choices=leer.cuentas())
    a = p.parse_args()
    nombre = a.nombre.strip()
    if not 1 <= len(nombre) <= 100 or not nombre.isprintable():
        p.error("el nombre debe tener entre 1 y 100 letras, en una sola línea")
    if len(a.con) > 20:
        sys.exit("Demasiadas personas para revisarlas en una ventana (máximo 20).")
    if not a.cuenta and len(leer.cuentas()) > 1:
        sys.exit(f"Hay varias cuentas. Pregunta desde cuál crearlo y repite con --cuenta: {', '.join(leer.cuentas())}")
    cuenta = a.cuenta or "default"

    personas = list({c["jid"]: c for c in (integrante(q, cuenta) for q in a.con)}.values())
    lineas = [f"Grupo nuevo: {nombre}", f"(cuenta {cuenta})", "\nIntegrantes, además de ti:"]
    lineas += [f"• {c['title']} ({c.get('telefono') or c['jid']})" for c in personas]
    if not enviar.ventana("\n".join(lineas), "Crear grupo"):
        sys.exit("NO CREADO: el usuario no lo aprobó.")

    r = enviar.llamar(cuenta, "group.create", {"name": nombre, "participants": [c["jid"] for c in personas]})
    if r.returncode:
        sys.exit(f"FALLÓ. {(r.stderr or r.stdout).strip()}\n"
                 "El grupo pudo haberse creado: pide al usuario que mire en su teléfono antes de repetir.")
    grupo = json.loads(r.stdout)
    print(f"CREADO «{nombre}», cuenta {cuenta}, {grupo['jid']}")

    # WhatsApp crea el grupo aunque la privacidad de alguien impida agregarlo.
    try:
        dentro = leer.rpc(cuenta, "group.info", chat_jid=grupo["jid"])["participants"]
    except SystemExit as e:
        sys.exit(f"No pude comprobar quién quedó dentro; revísalo con leer.py miembros. {e}")
    ids = {j for m in dentro for j in (m["jid"], *(m.get("aliases") or []))}
    if fuera := [c for c in personas if c["jid"] not in ids]:
        print("NO QUEDARON DENTRO: " + ", ".join(f"{c['title']} ({c.get('telefono') or c['jid']})" for c in fuera))


if __name__ == "__main__":
    main()
