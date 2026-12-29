#!/usr/bin/env python3
"""Pruebas sin WhatsApp: python3 prueba.py"""
import io
import json
import sys
from subprocess import CompletedProcess
from unittest import TestCase, main
from unittest.mock import patch

import enviar


class NumeroNuevo(TestCase):
    def test_reconoce_telefonos(self):
        self.assertEqual(enviar.numero("+52 (55) 1234-5678"), "+525512345678")
        for nombre in ("Ventas 2026", "2026", "525512345678@s.whatsapp.net", "+52 55 1234 5678 Ana"):
            self.assertIsNone(enviar.numero(nombre))
        with self.assertRaises(SystemExit):
            enviar.numero("55 1234 5678")

    def correr(self, pulsa, cuentas=("default",), existe=True):
        """Devuelve los métodos llamados, lo que mostró la ventana y cómo terminó."""
        metodos, ventana = [], []

        def run(orden, **kw):
            if orden[0] == "osascript":
                ventana.append(orden[2])
                return CompletedProcess(orden, 0, pulsa + "\n", "")
            metodos.append((orden[orden.index("call") + 1], json.loads(kw["input"])))
            return CompletedProcess(orden, 0 if existe else 1, json.dumps({"jid": "1@lid", "title": "Ana", "is_group": False}), "")

        with patch.object(enviar.subprocess, "run", run), patch.object(enviar.leer, "cuentas", lambda: list(cuentas)), \
                patch.object(sys, "argv", ["enviar.py", "+52 55 1234 5678", "--texto"]), \
                patch.object(sys, "stdin", io.StringIO("Hola")), patch.object(sys, "stdout", io.StringIO()):
            try:
                enviar.main()
                fin = None
            except SystemExit as e:
                fin = str(e)
        return metodos, ventana, fin

    def test_envia_solo_si_se_aprueba(self):
        resolver = ("contact.resolve", {"phone": "+525512345678"})
        metodos, ventana, fin = self.correr("Enviar")
        self.assertEqual(metodos, [resolver, ("message.send", {"chat_jid": "1@lid", "text": "Hola"})])
        self.assertIn("+525512345678", ventana[0])
        self.assertIsNone(fin)
        metodos, _, fin = self.correr("Cancelar")
        self.assertEqual(metodos, [resolver])
        self.assertIn("NO ENVIADO", fin)

    def test_no_abre_la_ventana_si_falta_algo(self):
        self.assertEqual(self.correr("Enviar", cuentas=("default", "trabajo"))[:2], ([], []))
        self.assertEqual(self.correr("Enviar", existe=False)[1], [])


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
        metodos, ventana = [], []

        def llamar(cuenta, metodo, params):
            metodos.append((metodo, params))
            return CompletedProcess([], 0, "{}", "")

        def osascript(orden, **kw):
            ventana.append(orden[2])
            return CompletedProcess(orden, 0, "Enviar\n", "")

        chat = {"jid": "9@g.us", "title": "Obra", "is_group": True, "cuenta": "default"}
        with patch.object(enviar, "llamar", llamar), patch.object(enviar.subprocess, "run", osascript), \
                patch.object(enviar.leer, "cuentas", lambda: ["default"]), patch.object(enviar.leer, "encontrar", lambda *_: [chat]), \
                patch.object(enviar.leer, "miembros", lambda _: [ANA, LUIS]), patch.object(sys, "stdout", io.StringIO()), \
                patch.object(sys, "argv", ["enviar.py", "Obra", "--mencionar", "Ana", "--texto", "--archivo", __file__]), \
                patch.object(sys, "stdin", io.StringIO("@Ana listo")):
            enviar.main()
        self.assertEqual([m for m, _ in metodos], ["message.send_media", "message.send"])
        self.assertEqual(metodos[0][1]["caption"], "")
        self.assertEqual(metodos[1][1], {"chat_jid": "9@g.us", "text": "@111 listo", "mentions": [{"jid": "111@lid", "name": "Ana López"}]})
        self.assertIn("Etiqueta a: Ana López (+525511111111)", ventana[0])
        self.assertIn("@Ana López listo", ventana[0])


if __name__ == "__main__":
    main()
