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


if __name__ == "__main__":
    main()
