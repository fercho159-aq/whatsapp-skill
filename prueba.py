#!/usr/bin/env python3
"""Pruebas sin WhatsApp: python3 prueba.py"""
import io
import json
import sys
from subprocess import CompletedProcess
from unittest import TestCase, main
from unittest.mock import patch

import crear_grupo
import enviar
import listas


class NumeroNuevo(TestCase):
    def test_reconoce_telefonos(self):
        self.assertEqual(enviar.numero("+52 (55) 1234-5678"), "+525512345678")
        for nombre in ("Ventas 2026", "2026", "525512345678@s.whatsapp.net", "+52 55 1234 5678 Ana"):
            self.assertIsNone(enviar.numero(nombre))
        with self.assertRaises(SystemExit):
            enviar.numero("55 1234 5678")

    def correr(self, *extra, cuentas=("default",), existe=True):
        """Devuelve los métodos llamados, lo impreso y cómo terminó."""
        metodos, salida = [], io.StringIO()

        def run(orden, **kw):
            self.assertNotEqual(orden[0], "osascript")
            metodos.append((orden[orden.index("call") + 1], json.loads(kw["input"])))
            return CompletedProcess(orden, 0 if existe else 1, json.dumps({"jid": "1@lid", "title": "Ana", "is_group": False}), "")

        with patch.object(enviar.subprocess, "run", run), patch.object(enviar.leer, "cuentas", lambda: list(cuentas)), \
                patch.object(sys, "argv", ["enviar.py", "+52 55 1234 5678", "--texto", *extra]), \
                patch.object(sys, "stdin", io.StringIO("Hola")), patch.object(sys, "stdout", salida):
            try:
                enviar.main()
                fin = None
            except SystemExit as e:
                fin = str(e)
        return metodos, salida.getvalue(), fin

    def test_envia_solo_si_esta_confirmado(self):
        resolver = ("contact.resolve", {"phone": "+525512345678"})
        metodos, _, fin = self.correr("--confirmado")
        self.assertEqual(metodos, [resolver, ("message.send", {"chat_jid": "1@lid", "text": "Hola"})])
        self.assertIsNone(fin)
        metodos, salida, fin = self.correr()
        self.assertIn("+525512345678", salida)
        self.assertIn("Hola", salida)
        self.assertEqual(metodos, [resolver])
        self.assertIn("NO ENVIADO", fin)

    def test_no_envia_si_falta_algo(self):
        self.assertEqual(self.correr("--confirmado", cuentas=("default", "trabajo"))[0], [])
        self.assertEqual([m for m, _ in self.correr("--confirmado", existe=False)[0]], ["contact.resolve"])


ANA = {"jid": "111@lid", "name": "Ana López", "phone": "+525511111111", "is_admin": False}
ANA_R = {"jid": "222@lid", "name": "Ana Ruiz", "phone": "", "is_admin": False}
LUIS = {"jid": "333@lid", "name": "Luis", "phone": "+525533333333", "is_admin": True}


class Etiquetas(TestCase):
    def etiquetar(self, texto, *quien):
        with patch.object(sys, "stdout", io.StringIO()):
            return enviar.etiquetar(texto, quien, [ANA, ANA_R, LUIS])

    def test_cambia_nombres_por_identificadores(self):
        viaja, visible, quien = self.etiquetar("@ana lópez y @Luis: ana@luis.mx, @Luisa", "ana lópez", "Luis")
        self.assertEqual(viaja, "@111 y @333: ana@luis.mx, @Luisa")
        self.assertEqual(visible, "@Ana López y @Luis: ana@luis.mx, @Luisa")
        self.assertEqual(quien, [ANA, LUIS])
        self.assertEqual(self.etiquetar("@Ruiz @Ana López", "Ruiz", "Ana López")[0], "@222 @111")
        self.assertEqual(self.etiquetar("@+525533333333 @222", "+525533333333", "222")[0], "@333 @222")

    def test_no_adivina(self):
        for texto, quien in (("@Ana hola", "Ana"), ("@Pedro hola", "Pedro"), ("Luis hola", "Luis"), ("@Lu hola", "Lu")):
            with self.assertRaises(SystemExit):
                self.etiquetar(texto, quien)

    def test_con_archivo_el_texto_va_aparte(self):
        metodos = []

        def llamar(cuenta, metodo, params):
            metodos.append((metodo, params))
            return CompletedProcess([], 0, "{}", "")

        chat = {"jid": "9@g.us", "title": "Obra", "is_group": True, "cuenta": "default"}
        with patch.object(enviar, "llamar", llamar), \
                patch.object(enviar.leer, "cuentas", lambda: ["default"]), patch.object(enviar.leer, "encontrar", lambda *_: [chat]), \
                patch.object(enviar.leer, "miembros", lambda _: [ANA, LUIS]), patch.object(sys, "stdout", io.StringIO()), \
                patch.object(sys, "argv", ["enviar.py", "Obra", "--mencionar", "Ana", "--texto", "--archivo", __file__, "--confirmado"]), \
                patch.object(sys, "stdin", io.StringIO("@Ana listo")):
            enviar.main()
        self.assertEqual([m for m, _ in metodos], ["message.send_media", "message.send"])
        self.assertEqual(metodos[0][1]["caption"], "")
        self.assertEqual(metodos[1][1], {"chat_jid": "9@g.us", "text": "@111 listo", "mentions": [{"jid": "111@lid", "name": "Ana López"}]})
        self.assertIn("Etiqueta a: Ana López (+525511111111)", enviar.resumen(chat, "@Ana López listo", [], [ANA]))


class GrupoNuevo(TestCase):
    CHATS = [{"jid": "111@lid", "title": "Ana López", "is_group": False, "cuenta": "default"},
             {"jid": "222@lid", "title": "Ana Ruiz", "is_group": False, "cuenta": "default"},
             {"jid": "9@g.us", "title": "Luis y Ana Obra", "is_group": True, "cuenta": "default"}]

    def correr(self, pulsa, *con, cuentas=("default",), dentro=("111@lid", "5@lid")):
        """Devuelve los métodos llamados, lo que mostró la ventana, lo impreso y cómo terminó."""
        metodos, ventanas, salida = [], [], io.StringIO()

        def llamar(cuenta, metodo, params):
            metodos.append((metodo, params))
            r = {"jid": "5@s.whatsapp.net", "title": "Paco", "is_group": False} if metodo == "contact.resolve" else {"jid": "7@g.us"}
            return CompletedProcess([], 0, json.dumps(r), "")

        def osascript(orden, **kw):
            ventanas.append(orden[2])
            return CompletedProcess(orden, 0, pulsa + "\n", "")

        info = {"participants": [{"jid": j, "aliases": ["5@s.whatsapp.net"] if j == "5@lid" else None} for j in dentro]}
        with patch.object(enviar, "llamar", llamar), patch.object(enviar.subprocess, "run", osascript), \
                patch.object(enviar.leer, "cuentas", lambda: list(cuentas)), patch.object(enviar.leer, "rpc", lambda *_, **k: info), \
                patch.object(enviar.leer, "todos_los_chats", lambda _: self.CHATS), patch.object(sys, "stdout", salida), \
                patch.object(sys, "argv", ["crear_grupo.py", "Sitio web", *(x for q in con for x in ("--con", q))]):
            try:
                crear_grupo.main()
                fin = None
            except SystemExit as e:
                fin = str(e)
        return metodos, ventanas, salida.getvalue(), fin

    def test_crea_solo_si_se_aprueba(self):
        metodos, ventanas, salida, fin = self.correr("Crear grupo", "Ana López", "+52 55 1234 5678")
        self.assertEqual(metodos[-1], ("group.create", {"name": "Sitio web", "participants": ["111@lid", "5@s.whatsapp.net"]}))
        self.assertIn("Paco (+525512345678)", ventanas[0])
        self.assertIn("CREADO", salida)
        self.assertNotIn("NO QUEDARON", salida)
        self.assertIsNone(fin)
        metodos, _, _, fin = self.correr("Cancelar", "Ana López")
        self.assertEqual(metodos, [])
        self.assertIn("NO CREADO", fin)

    def test_encuentra_un_grupo_sin_mensajes(self):
        def rpc(cuenta, *_, **k):
            if cuenta == "trabajo":
                sys.exit("no es integrante")
            return {"name": "Sitio web", "is_member": True}

        with patch.object(enviar.leer, "todos_los_chats", lambda _: self.CHATS), patch.object(enviar.leer, "rpc", rpc):
            self.assertEqual(enviar.leer.encontrar("7@g.us", ["default", "trabajo"]),
                             [{"jid": "7@g.us", "title": "Sitio web", "is_group": True, "cuenta": "default"}])
            self.assertEqual(enviar.leer.encontrar("Sitio web", ["default"]), [])

    def test_avisa_quien_no_entro(self):
        self.assertIn("NO QUEDARON DENTRO: Paco", self.correr("Crear grupo", "Ana López", "+525512345678", dentro=["111@lid"])[2])

    def test_no_abre_la_ventana_si_hay_duda(self):
        for con, cuentas in (("Ana", ["default"]), ("Luis", ["default"]), ("Ana López", ["default", "trabajo"])):
            self.assertEqual(self.correr("Crear grupo", con, cuentas=cuentas)[:2], ([], []))


class Listas(TestCase):
    NOMBRES = [("1", "No leídos"), ("8", "Lead"), ("15", "\u200eCliente potencial"), ("16", "Lead")]

    def correr(self, *args, dentro=()):
        """Devuelve los cambios pedidos, lo impreso y cómo terminó."""
        actuales, cambios, salida = list(dentro), [], io.StringIO()

        def rpc(cuenta, metodo, **k):
            return {"labels": [{"id": i, "name": n} for i, n in self.NOMBRES]} if metodo == "labels.list" else {"label_ids": list(actuales)}

        def llamar(cuenta, metodo, params):
            cambios.append((metodo, params))
            (actuales.append if params["value"] else actuales.remove)(params["label_id"])
            return CompletedProcess([], 0, "{}", "")

        chat = {"jid": "1@lid", "title": "Ana", "is_group": False, "cuenta": "default"}
        with patch.object(enviar, "llamar", llamar), patch.object(enviar.leer, "rpc", rpc), \
                patch.object(enviar.leer, "cuentas", lambda: ["default"]), patch.object(enviar.leer, "encontrar", lambda *_: [chat]), \
                patch.object(sys, "stdout", salida), patch.object(sys, "argv", ["listas.py", *args]):
            try:
                listas.main()
                fin = None
            except SystemExit as e:
                fin = str(e)
        return cambios, salida.getvalue(), fin

    def test_cambia_solo_si_esta_confirmado(self):
        cambios, salida, fin = self.correr("poner", "Ana", "cliente potencial")
        self.assertEqual(cambios, [])
        self.assertIn("Cliente potencial", salida)
        self.assertIn("NO CAMBIADO", fin)
        for accion, dentro, valor in (("poner", [], True), ("quitar", ["15"], False)):
            cambios, salida, fin = self.correr(accion, "Ana", "Cliente potencial", "--confirmado", dentro=dentro)
            self.assertEqual(cambios, [("chat.label", {"chat_jid": "1@lid", "label_id": "15", "value": valor})])
            self.assertIn("CAMBIADO.", salida)
            self.assertIsNone(fin)

    def test_no_cambia_si_hay_duda_o_sobra(self):
        for args, dentro in ((("poner", "Ana", "Lead"), []), (("poner", "Ana", "No existe"), []),
                             (("poner", "Ana", "No leídos"), []), (("poner", "Ana", "8"), ["8"]), (("quitar", "Ana", "8"), [])):
            self.assertEqual(self.correr(*args, "--confirmado", dentro=dentro)[0], [])


if __name__ == "__main__":
    main()
