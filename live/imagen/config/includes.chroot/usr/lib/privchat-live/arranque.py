"""PrivChat Live: ¿ha arrancado este USB con los parámetros con los que se hizo?

H15-01 de docs/modelo-de-amenazas.md. El menú de arranque vive en la partición
FAT del USB, que no va firmada: quien tenga el USB en la mano un rato puede
cambiarle la línea del núcleo (con `systemd.debug_shell`, `init=` o `rd.break`
se abre una consola de administrador sin contraseña) y devolverlo. Nada lo
avisaba.

Esto NO lo impide: sin una cadena de arranque verificada de punta a punta no se
puede, y quien cambie además el núcleo, el initrd o el sistema comprimido se
salta también esta comprobación. Lo que hace es que el cambio barato —editar
`grub.cfg`— deje de ser invisible: la bienvenida lo dice antes de pedir la
frase y no deja abrir el volumen.

La lista de abajo es la de `auto/config` (--bootappend-live) más lo que añaden
los menús propios (`0200-arranque.hook.binary` y `hacer-img.sh`), que comprueban
al construir que lo que escriben pasa por aquí: si alguien cambia los
parámetros y no esta lista, la construcción falla en vez de avisar en falso.
"""
import re
import sys

FIJOS = frozenset("""
boot=live components nopersistence init_on_free=1 init_on_alloc=1 nohibernate
noresume ipv6.disable=1 noautologin quiet splash loglevel=3
locales=es_ES.UTF-8 keyboard-layouts=es timezone=Etc/UTC hostname=localhost
username=privchat user-fullname=PrivChat
user-default-groups=audio,video,bluetooth,dialout,plugdev,netdev
nomodeset privchat.graficos=software
""".split())

# Lo que cambia de un arranque a otro sin que nadie haya tocado nada: el hueco
# (A/B) de la imagen de disco, y la ruta de la ISO cuando se arranca desde ella.
VARIABLES = (
    re.compile(r"BOOT_IMAGE=(\([\w,]+\))?/(live|live-a|live-b)/vmlinuz[\w.+-]*"),
    re.compile(r"initrd=/(live|live-a|live-b)/initrd[\w.+-]*"),
    re.compile(r"live-media-path=/(live-a|live-b)"),
    re.compile(r"findiso=[\w./+-]*"),
)


def raros(parametros):
    """Los parámetros de [parametros] que no son de un arranque de serie, en su orden."""
    return [p for p in parametros
            if p not in FIJOS and not any(v.fullmatch(p) for v in VARIABLES)]


def leer(ruta="/proc/cmdline"):
    try:
        with open(ruta) as f:
            return f.read().split()
    except OSError:
        return []


if __name__ == "__main__":
    # Al construir: `arranque.py <parámetros...>` falla si alguno no es de serie.
    sobran = raros(" ".join(sys.argv[1:]).split())
    if sobran:
        print("parámetros de arranque que arranque.py no conoce: " + " ".join(sobran), file=sys.stderr)
        sys.exit(1)
