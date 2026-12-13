#!/usr/bin/python3 -I
# PrivChat Live: dialogos de la sesion.
#   dialogo.py cerrada  -> «PrivChat se ha cerrado»: Abrir (sale 0) o Apagar (sale 1)
#   dialogo.py apagar   -> confirmar el apagado; si se confirma, apaga
import os
import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

T = {
    "cerrada": {"es": "PrivChat se ha cerrado.", "en": "PrivChat has closed.",
                "ru": "PrivChat закрыт.", "zh": "PrivChat 已关闭。"},
    "abrir": {"es": "Abrir PrivChat", "en": "Open PrivChat", "ru": "Открыть PrivChat", "zh": "打开 PrivChat"},
    "apagar": {"es": "Apagar", "en": "Shut down", "ru": "Выключить", "zh": "关机"},
    "cancelar": {"es": "Cancelar", "en": "Cancel", "ru": "Отмена", "zh": "取消"},
    "seguro": {"es": "¿Apagar el ordenador?", "en": "Shut down the computer?",
               "ru": "Выключить компьютер?", "zh": "关闭电脑？"},
    "seguro_txt": {"es": "Se cierra PrivChat y se borra la memoria. Lo que no esté en el volumen persistente se pierde.",
                   "en": "PrivChat closes and memory is wiped. Anything not on the persistent volume is lost.",
                   "ru": "PrivChat закроется, память будет стёрта. Всё, что не на постоянном томе, будет потеряно.",
                   "zh": "PrivChat 将关闭并清除内存。不在持久卷上的内容都会丢失。"},
}
idioma = (os.environ.get("LANGUAGE") or "es")[:2]


def t(k):
    return T[k].get(idioma, T[k]["en"])


def pregunta(titulo, texto, si, no):
    d = Gtk.MessageDialog(message_type=Gtk.MessageType.QUESTION, text=titulo)
    if texto:
        d.format_secondary_text(texto)
    d.add_button(no, Gtk.ResponseType.CANCEL)
    b = d.add_button(si, Gtk.ResponseType.OK)
    b.get_style_context().add_class("suggested-action")
    d.set_position(Gtk.WindowPosition.CENTER)
    d.set_keep_above(True)
    r = d.run()
    d.destroy()
    return r == Gtk.ResponseType.OK


modo = sys.argv[1] if len(sys.argv) > 1 else "apagar"
if modo == "cerrada":
    sys.exit(0 if pregunta(t("cerrada"), None, t("abrir"), t("apagar")) else 1)
if pregunta(t("seguro"), t("seguro_txt"), t("apagar"), t("cancelar")):
    subprocess.run(["systemctl", "poweroff"], check=False)
