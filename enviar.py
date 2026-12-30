#!/usr/bin/env python3
"""Envía texto o archivos a un chat de WhatsAppGo. Sin --confirmado solo muestra qué saldría y a quién."""
import argparse
import base64
import json
import mimetypes
import re
import subprocess
import sys
from pathlib import Path

import leer

ESPERA = 180
VENTANA = """on run argv
    set botones to {"Cancelar", item 3 of argv}
    if (count of argv) > 3 then set botones to {"Cancelar", "Ver en Finder", item 3 of argv}
    set r to display dialog (item 1 of argv) with title "Claude pide permiso para usar WhatsApp" ¬
        buttons botones default button "Cancelar" giving up after (item 2 of argv as integer)
    if gave up of r then return "sin respuesta"
    return button returned of r
end run"""


def video(ruta):
    """Miniatura, duración y tamaño: sin ellos el teléfono muestra un cuadro gris."""
    datos = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name:format=duration",
         "-of", "json", ruta], capture_output=True, check=True).stdout)
    if datos["streams"][0]["codec_name"] != "h264":
        sys.exit(f"{ruta}: el video no es H.264 y muchos teléfonos no lo abren. Conviértelo o usa --documento.")
    cuadro = subprocess.run(["ffmpeg", "-v", "error", "-i", ruta, "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"],
                            capture_output=True, check=True).stdout
    mini = subprocess.run(["ffmpeg", "-v", "error", "-f", "png_pipe", "-i", "-", "-vf",
                           "scale=160:160:force_original_aspect_ratio=decrease", "-f", "mjpeg", "-"],
                          input=cuadro, capture_output=True, check=True).stdout
    return {"thumbnail": base64.b64encode(mini).decode(), "seconds": max(1, round(float(datos["format"]["duration"]))),
            "width": int.from_bytes(cuadro[16:20], "big"), "height": int.from_bytes(cuadro[20:24], "big")}


def preparar(ruta, documento):
    ruta = Path(ruta).expanduser().resolve()
    if not ruta.is_file():
        sys.exit(f"No existe el archivo {ruta}")
    params = {"path": str(ruta), "document": documento}
    tipo = mimetypes.guess_type(ruta.name)[0] or ""
    if not documento and tipo.startswith(("image/", "video/")):
        if tipo not in ("image/jpeg", "image/png", "video/mp4"):
            sys.exit(f"{ruta}: muchos teléfonos no muestran {tipo}. Convierte una copia a JPEG o MP4, o usa --documento.")
        if tipo == "video/mp4":
            params |= video(str(ruta))
    return params


def numero(texto):
    """+ y dígitos si es un teléfono con clave de país; None si es el nombre o identificador de un chat."""
    if not re.fullmatch(r"\+?[\d\s().-]+", texto.strip()):
        return None
    digitos = re.sub(r"\D", "", texto)
    if not 7 <= len(digitos) <= 15:
        return None
    if not texto.strip().startswith("+"):
        sys.exit(f"Escribe {digitos} con + y clave de país, por ejemplo +52 y 10 dígitos para México.")
    return f"+{digitos}"


def chat_de_numero(telefono, cuenta):
    """El chat de ese número, exista o no. WhatsAppGo lo crea vacío en este Mac; a la persona no le llega nada."""
    if not cuenta:
        if len(leer.cuentas()) > 1:
            sys.exit(f"Hay varias cuentas. Pregunta desde cuál enviar y repite con --cuenta: {', '.join(leer.cuentas())}")
        cuenta = "default"
    r = llamar(cuenta, "contact.resolve", {"phone": telefono})
    if r.returncode:
        sys.exit(f"No pude abrir un chat con {telefono}. No se envió nada. {(r.stderr or r.stdout).strip()}")
    return {**json.loads(r.stdout), "cuenta": cuenta, "telefono": telefono}


def persona(buscado, miembros):
    """El único miembro con ese nombre, teléfono o identificador. Si hay duda no elige."""
    nombre, digitos = leer.normal(buscado), re.sub(r"\D", "", buscado)
    hallados = [m for m in miembros if buscado == m["jid"].split("@")[0]
                or numero("+" + buscado.lstrip("+")) and digitos == re.sub(r"\D", "", m.get("phone") or "")] \
        or [m for m in miembros if leer.normal(m["name"]) == nombre] \
        or [m for m in miembros if set(nombre.split()) <= set(leer.normal(m["name"]).split())]
    if len(hallados) != 1:
        print(f"Nadie del grupo coincide con «{buscado}». Miembros:" if not hallados else
              f"Varios coinciden con «{buscado}». Pregunta cuál y usa su nombre completo, teléfono o identificador sin @…:")
        leer.mostrar_miembros(hallados or miembros)
        sys.exit(2)
    return hallados[0]


def etiquetar(texto, buscados, miembros):
    """El texto que viaja (@identificador), el que se lee (@nombre) y las personas etiquetadas."""
    personas = {b: persona(b, miembros) for b in buscados}
    # Los más largos primero: «@Ana López» no es «@Ana».
    patron = r"(?<![\w@])@(" + "|".join(re.escape(b) for b in sorted(personas, key=len, reverse=True)) + r")(?!\w)"
    if faltan := set(personas) - set(re.findall(patron, texto)):
        sys.exit(f"En el texto falta @{' ni @'.join(sorted(faltan))}, escrito igual que en --mencionar.")
    return (re.sub(patron, lambda m: "@" + personas[m[1]]["jid"].split("@")[0], texto),
            re.sub(patron, lambda m: "@" + personas[m[1]]["name"], texto),
            list({p["jid"]: p for p in personas.values()}.values()))


def ventana(mensaje, boton, rutas=()):
    """True solo si el usuario pulsa ese botón."""
    while True:
        r = subprocess.run(["osascript", "-", mensaje, str(ESPERA), boton, *rutas],
                           input=VENTANA, capture_output=True, text=True)
        if r.stdout.strip() != "Ver en Finder":
            return r.returncode == 0 and r.stdout.strip() == boton
        subprocess.run(["open", "-R", *rutas])


def resumen(chat, texto, archivos, etiquetados=()):
    lineas = [f"Para: {chat['title']}", *([f"Número: {chat['telefono']}"] if "telefono" in chat else []),
              f"({'grupo' if chat['is_group'] else 'chat directo'}, cuenta {chat['cuenta']}, {chat['jid']})"]
    for a in archivos:
        lineas.append(f"\nArchivo{' como documento' if a['document'] else ''}: {a['path']} ({Path(a['path']).stat().st_size / 1e6:.1f} MB)")
    if etiquetados:
        lineas.append("\nEtiqueta a: " + ", ".join(f"{m['name']} ({m.get('phone') or 'teléfono oculto'})" for m in etiquetados))
    if texto:
        lineas.append(f"\nTexto:\n{texto}")
    return "\n".join(lineas)


def llamar(cuenta, metodo, params):
    return subprocess.run([leer.CTL, "--profile", cuenta, "--timeout", "8m", "call", metodo, "-"],
                          input=json.dumps(params), capture_output=True, text=True)


def enviar(chat, metodo, params):
    r = llamar(chat["cuenta"], metodo, {"chat_jid": chat["jid"], **params})
    return None if r.returncode == 0 else (r.stderr or r.stdout).strip()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("nombre", help="nombre del chat, o teléfono con + y clave de país")
    p.add_argument("--cuenta", choices=leer.cuentas())
    p.add_argument("--texto", action="store_true", help="lee el texto de la entrada estándar")
    p.add_argument("--mencionar", action="append", default=[], metavar="QUIEN",
                   help="etiqueta a alguien del grupo; el texto debe llevar @QUIEN")
    p.add_argument("--archivo", action="append", default=[])
    p.add_argument("--documento", action="store_true", help="envía los archivos sin comprimir ni vista previa")
    p.add_argument("--confirmado", action="store_true", help="envía ya: el usuario confirmó en el chat este texto y destinatario")
    a = p.parse_args()
    texto = sys.stdin.read().strip() if a.texto else ""
    if not texto and not a.archivo:
        p.error("falta --texto o --archivo")
    if a.mencionar and not texto:
        p.error("--mencionar necesita --texto")

    if telefono := numero(a.nombre):
        hallados = [chat_de_numero(telefono, a.cuenta)]
    else:
        hallados = leer.encontrar(a.nombre, [a.cuenta] if a.cuenta else leer.cuentas())
    if len(hallados) != 1:
        print("Ningún chat coincide." if not hallados else "Hay varios posibles. Pregunta cuál y repite con su identificador y --cuenta:")
        leer.mostrar_chats(hallados)
        sys.exit(2)
    chat = hallados[0]
    archivos = [preparar(r, a.documento) for r in a.archivo]
    visible, etiquetados = texto, []
    if a.mencionar:
        texto, visible, etiquetados = etiquetar(texto, a.mencionar, leer.miembros(chat))
    if not a.confirmado:
        print(resumen(chat, visible, archivos, etiquetados))
        sys.exit("NO ENVIADO: falta que el usuario lo confirme en el chat. Después, repite igual con --confirmado.")

    # El texto va como pie del primer archivo, igual que en WhatsApp. Un pie no puede etiquetar: entonces va aparte.
    aparte = etiquetados or not archivos
    envios = [("message.send_media", {**f, "caption": "" if i or aparte else texto}) for i, f in enumerate(archivos)]
    if aparte:
        menciones = [{"jid": m["jid"], "name": m["name"]} for m in etiquetados]
        envios.append(("message.send", {"text": texto, **({"mentions": menciones} if menciones else {})}))
    for i, (metodo, params) in enumerate(envios):
        if error := enviar(chat, metodo, params):
            sys.exit(f"FALLÓ el mensaje {i + 1} de {len(envios)} (salieron {i} antes). {error}\n"
                     "El que falló pudo haber salido: revisa el chat con leer.py antes de repetir.")
    print(f"ENVIADO a {chat['title']}: {len(envios)} mensaje(s).")


if __name__ == "__main__":
    main()
