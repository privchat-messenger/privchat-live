# PrivChat Live: el volumen persistente (diseno §6.6, §6.7.6, §7.4).
#
# La particion 3 del USB de arranque: LUKS2 (parametros de serie de cryptsetup,
# Argon2id calibrado en la maquina) con ext4 dentro. Solo datos, montado con
# noexec, nodev y nosuid:
#   datos/         la carpeta de PrivChat (~/.local/share/privchat)
#   wifi/          redes wifi, solo si se pide
#   ajustes.json   idioma, teclado, zona, MAC, graficos y wifi
#   version        la version mas alta de la imagen que lo ha abierto
#
# Lo usa la bienvenida, que corre como root. Nada de aqui escribe en el USB
# salvo crear() y abrir(): «seguir sin guardar nada» no toca el disco.

import json
import os
import random
import stat
import subprocess

MAPA = "privchat-datos"
ETIQUETA = "PrivChatDatos"
VOL = "/run/privchat-live/volumen"
CASA = "/home/privchat"
DATOS_APP = CASA + "/.local/share/privchat"
WIFI = "/etc/NetworkManager/system-connections"
UID = 1000
OPCIONES = "noexec,nodev,nosuid,noatime"
MINIMO = 20          # caracteres de la frase del USB
PALABRAS = 10        # palabras de la frase propuesta: 70 bits
MINIMO_MIB = 256     # espacio libre minimo para ofrecer crearlo


class Fallo(Exception):
    """Un error que se puede ensenar: clave del texto y detalle."""

    def __init__(self, clave, detalle=""):
        super().__init__(clave)
        self.clave = clave
        self.detalle = detalle


def _run(args, entrada=None, comprobar=True):
    r = subprocess.run(args, input=entrada, capture_output=True, check=False)
    if comprobar and r.returncode != 0:
        raise Fallo("error", "%s: %s" % (" ".join(args[:2]), r.stderr.decode(errors="replace").strip()[-300:]))
    return r


def _lsblk(*campos, dispositivo=None):
    args = ["lsblk", "-J", "-p", "-o", ",".join(campos)]
    if dispositivo:
        args.append(dispositivo)
    r = _run(args, comprobar=False)
    try:
        return json.loads(r.stdout or b"{}").get("blockdevices", [])
    except ValueError:
        return []


def particion_arranque():
    """La particion de donde arranco live-boot, o None."""
    try:
        with open("/proc/mounts") as f:
            for linea in f:
                p = linea.split()
                if len(p) > 2 and p[1] == "/run/live/medium":
                    return p[0], p[2]
    except OSError:
        pass
    return None


def disco_arranque():
    """(disco, sistema de ficheros del medio) o (None, motivo)."""
    pa = particion_arranque()
    if not pa:
        return None, "sin_medio"
    part, fs = pa
    if fs != "vfat":  # la ISO (iso9660) no lleva sitio para el volumen
        return None, "iso"
    for d in _lsblk("NAME,PKNAME", dispositivo=part):
        if d.get("pkname"):
            return d["pkname"], fs
    return None, "sin_disco"


def particion_datos(disco):
    for d in _lsblk("NAME,PARTLABEL,TYPE", dispositivo=disco):
        for h in d.get("children") or []:
            if h.get("partlabel") == ETIQUETA:
                return h["name"]
    return None


def libre_mib(disco):
    """MiB libres detras de la ultima particion, leyendo /sys: sin escribir
    nada (la GPT de respaldo de la imagen esta en mitad de un USB mayor y
    sgdisk la moveria; eso solo se hace en crear())."""
    nombre = os.path.basename(disco)
    base = "/sys/block/" + nombre

    def num(ruta):
        with open(ruta) as f:
            return int(f.read().strip())
    try:
        total = num(base + "/size")
        fin = 2048
        for h in os.listdir(base):
            if h.startswith(nombre) and os.path.exists(os.path.join(base, h, "start")):
                fin = max(fin, num(os.path.join(base, h, "start")) + num(os.path.join(base, h, "size")))
    except (OSError, ValueError):
        return 0
    return max(0, (total - 34 - fin) * 512 // (1024 * 1024))


def estado():
    """Que ofrecer en la bienvenida: ('iso'|'sin_medio'|'sin_disco'|'otro_formato'|'sin_sitio'|'crear'|'abrir', disco)."""
    disco, motivo = disco_arranque()
    if not disco:
        return motivo, None
    if particion_datos(disco):
        return "abrir", disco
    # Solo un USB grabado desde la .img tiene la particion de arranque BIOS
    # de hacer-img.sh. Uno hecho de otra forma (Rufus en modo ISO: una FAT
    # que ocupa todo) no tiene donde poner el volumen: «No disponible», no
    # «No queda sitio» (08-12).
    tipos = [(h.get("parttype") or "").upper()
             for d in _lsblk("NAME,PARTTYPE", dispositivo=disco) for h in d.get("children") or []]
    if "21686148-6449-6E6F-744E-656564454649" not in tipos:
        return "otro_formato", disco
    if libre_mib(disco) < MINIMO_MIB:
        return "sin_sitio", disco
    return "crear", disco


def proponer():
    try:
        with open("/usr/share/privchat-live/palabras") as f:
            lista = [p.strip() for p in f if p.strip()]
    except OSError:
        lista = []
    if len(lista) != 128:
        return ""
    azar = random.SystemRandom()
    return " ".join(azar.choice(lista) for _ in range(PALABRAS))


def abierto():
    return os.path.ismount(VOL)


def _udev():
    _run(["udevadm", "settle", "--timeout=10"], comprobar=False)


def crear(disco, frase):
    """Particion 3 en el espacio libre, LUKS2 y ext4. Lo deja abierto y montado."""
    if particion_datos(disco):
        raise Fallo("ya_existe")
    # la GPT de respaldo de la imagen queda en mitad de un USB mayor: al final
    _run(["sgdisk", "-e", disco])
    _run(["sgdisk", "-n", "3:0:0", "-t", "3:8309", "-c", "3:" + ETIQUETA, disco])
    # el sistema esta montado: el nucleo no relee la tabla entera, se le anade la 3
    _run(["partx", "-a", "--nr", "3", disco], comprobar=False)
    _udev()
    part = particion_datos(disco)
    if not part:
        raise Fallo("error", "no aparece la particion nueva")
    _run(["cryptsetup", "luksFormat", "--type", "luks2", "--batch-mode", "--label", ETIQUETA,
          "--key-file", "-", part], entrada=frase.encode())
    _run(["cryptsetup", "open", "--key-file", "-", part, MAPA], entrada=frase.encode())
    _udev()
    _run(["mkfs.ext4", "-q", "-L", "datos", "-m", "0", "-E", "root_owner=0:0", "/dev/mapper/" + MAPA])
    _montar()


def abrir(disco, frase):
    """Desbloquea y monta. Fallo('frase') si la frase no es."""
    if abierto():
        return
    part = particion_datos(disco)
    if not part:
        raise Fallo("error", "no hay volumen")
    r = _run(["cryptsetup", "open", "--key-file", "-", part, MAPA], entrada=frase.encode(), comprobar=False)
    if r.returncode == 2:
        raise Fallo("frase")
    if r.returncode != 0:
        raise Fallo("error", r.stderr.decode(errors="replace").strip()[-300:])
    _udev()
    try:
        _montar()
    except Fallo:
        cerrar()
        raise


def _montar():
    os.makedirs(VOL, mode=0o700, exist_ok=True)
    _run(["mount", "-t", "ext4", "-o", OPCIONES, "/dev/mapper/" + MAPA, VOL])
    try:
        comprobar_version()
    except Fallo:
        cerrar()
        raise
    for d, dueno, modo in (("datos", UID, 0o700), ("wifi", 0, 0o700)):
        ruta = os.path.join(VOL, d)
        os.makedirs(ruta, exist_ok=True)
        os.chown(ruta, dueno, dueno)
        os.chmod(ruta, modo)


def cerrar():
    for m in (DATOS_APP, WIFI, VOL):
        if os.path.ismount(m):
            _run(["umount", m], comprobar=False)
    if os.path.exists("/dev/mapper/" + MAPA):
        _run(["cryptsetup", "close", MAPA], comprobar=False)


def version_imagen():
    try:
        with open("/etc/privchat-live/version") as f:
            return f.read().strip()
    except OSError:
        return ""


def comprobar_version():
    """§6.7.6: una imagen no abre un volumen que uso una version mas nueva."""
    ruta = os.path.join(VOL, "version")
    img = version_imagen()
    try:
        with open(ruta) as f:
            vol = f.read().strip()
    except OSError:
        vol = ""
    if vol and img and subprocess.run(["dpkg", "--compare-versions", vol, "gt", img]).returncode == 0:
        raise Fallo("mas_nuevo", vol)
    if img and (not vol or subprocess.run(["dpkg", "--compare-versions", img, "gt", vol]).returncode == 0):
        _escribir(ruta, img + "\n")


def _escribir(ruta, texto, modo=0o600):
    tmp = ruta + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, modo)
    with os.fdopen(fd, "w") as f:
        f.write(texto)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, ruta)


def leer_ajustes():
    try:
        with open(os.path.join(VOL, "ajustes.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def guardar_ajustes(ajustes):
    _escribir(os.path.join(VOL, "ajustes.json"), json.dumps(ajustes, sort_keys=True) + "\n")


def _bind(origen, destino):
    _run(["mount", "--bind", origen, destino])
    # un bind nuevo no hereda noexec: se vuelve a montar con las opciones
    _run(["mount", "-o", "remount,bind," + OPCIONES, destino])


def poner_en_su_sitio(wifi):
    """La carpeta de la app (y las redes wifi si se pidio) pasan al volumen."""
    for d in (CASA + "/.local", CASA + "/.local/share"):
        os.makedirs(d, exist_ok=True)
        os.chown(d, UID, UID)
    os.makedirs(DATOS_APP, exist_ok=True)
    os.chown(DATOS_APP, UID, UID)
    os.chmod(DATOS_APP, 0o700)
    if not os.path.ismount(DATOS_APP):
        _bind(os.path.join(VOL, "datos"), DATOS_APP)
    if wifi and not os.path.ismount(WIFI):
        os.makedirs(WIFI, exist_ok=True)
        _bind(os.path.join(VOL, "wifi"), WIFI)
        os.chmod(WIFI, stat.S_IRWXU)
        _run(["nmcli", "connection", "reload"], comprobar=False)
