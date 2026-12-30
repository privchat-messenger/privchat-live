#!/usr/bin/env python3
"""Prueba de arranque.py (H15-01): los arranques de serie pasan y el adulterado de la campaña se ve.

    python3 live/constructora/prueba-arranque.py
"""
import os
import re
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "imagen", "config", "includes.chroot", "usr", "lib", "privchat-live"))
import arranque  # noqa: E402


def de_serie():
    """Los parámetros que de verdad pone auto/config, leídos de auto/config: si cambian, esto lo nota."""
    texto = open(os.path.join(AQUI, "..", "imagen", "auto", "config"), encoding="utf-8").read()
    linea = re.search(r'--bootappend-live "([^"]*)"', texto).group(1)
    return linea.replace("${CONSOLA_SERIE}", "").split()


class Arranque(unittest.TestCase):
    def test_los_tres_menus_de_la_imagen_de_disco_pasan(self):
        base = ["BOOT_IMAGE=/live-a/vmlinuz"] + de_serie()
        self.assertEqual([], arranque.raros(base + ["live-media-path=/live-a"]))
        self.assertEqual([], arranque.raros(base + ["nomodeset", "privchat.graficos=software", "live-media-path=/live-a"]))
        self.assertEqual([], arranque.raros(["BOOT_IMAGE=/live-b/vmlinuz"] + de_serie() + ["live-media-path=/live-b"]))

    def test_la_iso_pasa(self):
        self.assertEqual([], arranque.raros(["BOOT_IMAGE=/live/vmlinuz"] + de_serie() + ["findiso=/privchat-live-1.29.0.iso"]))
        self.assertEqual([], arranque.raros(["BOOT_IMAGE=/live/vmlinuz", "initrd=/live/initrd.img"] + de_serie()))

    def test_el_arranque_adulterado_de_la_campana_se_ve(self):
        # linux/live-repesca: `systemd.debug_shell=ttyS1 privchat.marca=ADULTERADO-…` añadido a la entrada por defecto
        cmd = ["BOOT_IMAGE=/live-a/vmlinuz"] + de_serie() + ["live-media-path=/live-a", "systemd.debug_shell=ttyS1",
                                                             "privchat.marca=ADULTERADO-H1501V-1798421106"]
        self.assertEqual(["systemd.debug_shell=ttyS1", "privchat.marca=ADULTERADO-H1501V-1798421106"], arranque.raros(cmd))

    def test_otras_puertas_conocidas_se_ven(self):
        for p in ("init=/bin/bash", "rd.break", "break=init", "single", "1", "emergency", "systemd.unit=rescue.target",
                  "rw", "console=ttyS0,115200", "privchat.auto=es", "privchat.frase=x", "persistence",
                  "live-media-path=/otro", "BOOT_IMAGE=/live-a/otro", "hostname=localhost2", "boot=livex"):
            self.assertEqual([p], arranque.raros(["BOOT_IMAGE=/live-a/vmlinuz"] + de_serie() + [p]), p)


if __name__ == "__main__":
    unittest.main()
