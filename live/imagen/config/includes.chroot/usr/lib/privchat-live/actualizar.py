#!/usr/bin/python3 -I
# PrivChat Live: actualizar el USB a una versión nueva (diseño §10.1).
#
# La persona trae en otro USB la imagen nueva (privchat-live-<v>-amd64.img),
# SHA256SUMS y SHA256SUMS.asc, como se bajan de la web. Esto:
#   1. comprueba la firma de SHA256SUMS con la clave que lleva ESTA imagen
#      (/usr/share/privchat-live/firma.pgp, solo la 0817…4CCF) y la suma de la
#      imagen; si algo no cuadra, no toca nada;
#   2. comprueba que la versión nueva es mayor que la que está en uso;
#   3. copia núcleo, initrd y squashfs de la imagen nueva al hueco que NO está
#      en uso, los relee del USB y los compara;
#   4. cambia el arranque a ese hueco (boot/grub/hueco.cfg). El que estaba en
#      uso queda como «versión anterior» en el menú.
# Nunca toca el hueco en uso ni el volumen persistente. Un corte antes del
# paso 4 deja el USB arrancando lo mismo que antes; el paso 4 es reescribir un
# fichero pequeño y renombrarlo.
#
# Lo que NO se actualiza: shim, GRUB y su menú, que son comunes a los dos
# huecos. Cambiarlos sin poder volver atrás es justo lo que un corte rompería.
#
# Desde el 13-12 la imagen nueva puede venir también de la propia app, que la
# baja por Tor a la carpeta DESCARGADA del volumen cifrado (decisión P8). Lo que
# baja es la ISO, que es la mitad de grande y lleva el mismo núcleo, initrd y
# squashfs, byte a byte, que la imagen de disco. La app corre sin privilegios y
# solo deja ficheros: quien comprueba la firma y escribe en el USB sigue siendo
# esto, como root, desde la bienvenida y antes de que exista la sesión.
#
# Uso para pruebas, como root: actualizar.py buscar | instalar <dispositivo> | descargada
import errno
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, "/usr/lib/privchat-live")
import volumen  # noqa: E402

CLAVE = "/usr/share/privchat-live/firma.pgp"
# huellas aceptadas, una por línea: en el producto solo la 0817…4CCF (lo
# comprueba construir.sh); la variante de depuración añade una de pruebas
HUELLAS = "/usr/share/privchat-live/huellas"
MEDIO = "/run/live/medium"
TRAE = "/run/privchat-live/actualizar/trae"    # el USB con la versión nueva
NUEVA = "/run/privchat-live/actualizar/nueva"  # la partición de sistema de la imagen nueva (o la ISO)
RAIZ = "/run/privchat-live/actualizar/raiz"    # el squashfs de una ISO, para leer su versión
VERSION_ISO = "/run/privchat-live/actualizar/version"
# lo que la app bajó por Tor: <volumen>/datos es su carpeta (volumen.DATOS_APP)
DESCARGADA = os.path.join(volumen.VOL, "datos", "actualizacion-live")
FICHEROS = ["vmlinuz", "initrd.img", "filesystem.squashfs", "filesystem.packages", "version"]
NOMBRE = re.compile(r"^privchat-live-[0-9][0-9A-Za-z.+~-]*-amd64\.(img|iso)$")
# de dónde sale cada fichero de FICHEROS; lo rellena montar_nueva()
_origen = {}
TROZO = 4 * 1024 * 1024


class Fallo(Exception):
    """clave: firma, suma, version, sitio, medio, sin_imagen, reparar, otro
    (reparar: la partición del USB quedó en solo lectura por un error de la
    FAT; al arrancar se repasa con fsck.fat, ver privchat-fsck)"""

    def __init__(self, clave, detalle=""):
        super().__init__(clave + (": " + detalle if detalle else ""))
        self.clave = clave
        self.detalle = detalle


def _run(*orden, entrada=None):
    return subprocess.run(list(orden), input=entrada, capture_output=True, text=True, check=False)


def version_en_uso():
    try:
        with open("/etc/privchat-live/version") as f:
            return f.read().strip()
    except OSError:
        return "0"


def hueco_en_uso():
    with open("/proc/cmdline") as f:
        m = re.search(r"live-media-path=/(live-[ab])\b", f.read())
    return m.group(1) if m else None


def mayor(a, b):
    return _run("dpkg", "--compare-versions", a, "gt", b).returncode == 0


def _disco_arranque():
    """Ruta del disco de arranque (/dev/sdX) o None si es la ISO, un DVD, etc.
    volumen.disco_arranque() devuelve (disco, fs) o (None, motivo)."""
    disco, _ = volumen.disco_arranque()
    return disco


def disponible():
    """Solo se actualiza un USB hecho con la imagen de disco (no la ISO ni un DVD)."""
    return _disco_arranque() is not None and hueco_en_uso() is not None


# ---- el USB que trae la versión nueva

def medios():
    """Particiones de otros discos que se pueden leer: [(ruta, etiqueta, tamaño)].
    También un USB formateado entero, sin tabla de particiones."""
    arranque = _disco_arranque()
    r = _run("lsblk", "-J", "-p", "-o", "NAME,PKNAME,TYPE,FSTYPE,LABEL,SIZE")
    salida = []
    try:
        arbol = json.loads(r.stdout)["blockdevices"]
    except (ValueError, KeyError):
        return salida

    def recorrer(lista):
        for d in lista:
            # lsblk -p da rutas enteras (/dev/sdb2, padre /dev/sdb), como volumen
            nombre = d.get("name") or ""
            padre = d.get("pkname") or ""
            if d.get("type") in ("part", "disk") and d.get("fstype") in ("vfat", "exfat", "ext4", "ntfs") \
                    and arranque not in (nombre, padre):
                salida.append((d["name"], d.get("label") or "", d.get("size") or ""))
            recorrer(d.get("children") or [])
    recorrer(arbol)
    return salida


def _desmontar(punto):
    if os.path.ismount(punto):
        _run("umount", punto)


def montar_trae(dispositivo):
    _desmontar(TRAE)
    os.makedirs(TRAE, exist_ok=True)
    tipo = _run("lsblk", "-no", "FSTYPE", dispositivo).stdout.strip()
    tipo = "ntfs3" if tipo == "ntfs" else tipo
    r = _run("mount", "-t", tipo, "-o", "ro,noexec,nodev,nosuid", dispositivo, TRAE)
    if r.returncode != 0:
        raise Fallo("medio", r.stderr.strip())


def buscar():
    """En el USB montado: (imagen, SHA256SUMS, SHA256SUMS.asc) o Fallo('sin_imagen')."""
    for raiz, dirs, ficheros in os.walk(TRAE):
        if raiz[len(TRAE):].count(os.sep) >= 2:
            dirs[:] = []
        if "SHA256SUMS" in ficheros and "SHA256SUMS.asc" in ficheros:
            # la imagen de disco antes que la ISO si están las dos
            imgs = sorted((f for f in ficheros if NOMBRE.match(f)), key=lambda f: (f.endswith(".img"), f))
            if imgs:
                return (os.path.join(raiz, imgs[-1]), os.path.join(raiz, "SHA256SUMS"),
                        os.path.join(raiz, "SHA256SUMS.asc"))
    raise Fallo("sin_imagen")


def _normal(ruta):
    """Un fichero de verdad: ni enlace ni otra cosa. La carpeta es de la app."""
    try:
        import stat
        return stat.S_ISREG(os.lstat(ruta).st_mode)
    except OSError:
        return False


def descargada():
    """Lo que la app dejó entero en el volumen: (imagen, SHA256SUMS,
    SHA256SUMS.asc) o None. Solo con el volumen abierto. Una descarga a medias
    lleva otro nombre (.parcial) y no cuenta."""
    if not volumen.abierto() or os.path.islink(DESCARGADA) or not os.path.isdir(DESCARGADA):
        return None
    try:
        ficheros = os.listdir(DESCARGADA)
    except OSError:
        return None
    sumas = os.path.join(DESCARGADA, "SHA256SUMS")
    firma = os.path.join(DESCARGADA, "SHA256SUMS.asc")
    imgs = sorted(f for f in ficheros if NOMBRE.match(f) and _normal(os.path.join(DESCARGADA, f)))
    if not imgs or not _normal(sumas) or not _normal(firma):
        return None
    return os.path.join(DESCARGADA, imgs[-1]), sumas, firma


def borrar_descargada():
    """Quita lo descargado: ya instalado, o no valía. Solo ficheros de esa carpeta."""
    if os.path.islink(DESCARGADA) or not os.path.isdir(DESCARGADA):
        return
    for f in os.listdir(DESCARGADA):
        ruta = os.path.join(DESCARGADA, f)
        try:
            if os.path.islink(ruta) or os.path.isfile(ruta):
                os.unlink(ruta)
        except OSError:
            pass


def _sha256(ruta, avance=None, base=0, total=1):
    h = hashlib.sha256()
    hecho = 0
    with open(ruta, "rb") as f:
        while True:
            b = f.read(TROZO)
            if not b:
                break
            h.update(b)
            hecho += len(b)
            if avance:
                avance((base + hecho) / total)
    return h.hexdigest()


def verificar(img, sumas, firma, avance=None):
    """Firma con la clave de esta imagen, y la suma de la imagen nueva."""
    try:
        with open(HUELLAS) as f:
            aceptadas = {l.strip().upper() for l in f if l.strip()}
    except OSError:
        aceptadas = set()
    r = _run("sqv", "--keyring", CLAVE, firma, sumas)
    firmantes = {l.strip().upper() for l in r.stdout.splitlines() if l.strip()}
    if r.returncode != 0 or not (firmantes & aceptadas):
        raise Fallo("firma", (r.stderr or r.stdout).strip()[:200])
    esperada = None
    with open(sumas) as f:
        for linea in f:
            p = linea.split()
            if len(p) == 2 and p[1].lstrip("*").split("/")[-1] == os.path.basename(img):
                esperada = p[0].lower()
    if not esperada:
        raise Fallo("suma", "la imagen no está en SHA256SUMS")
    if _sha256(img, avance, 0, os.path.getsize(img)) != esperada:
        raise Fallo("suma")


def _montar_iso(iso):
    """La ISO: sus ficheros están en live/ y la versión, dentro del squashfs."""
    r = _run("mount", "-t", "iso9660", "-o", "ro,noexec,nodev,nosuid,loop", iso, NUEVA)
    if r.returncode != 0:
        raise Fallo("otro", r.stderr.strip())
    origen = {f: os.path.join(NUEVA, "live", f) for f in FICHEROS if f != "version"}
    for f, ruta in origen.items():
        if not os.path.isfile(ruta):
            raise Fallo("otro", "a la ISO le falta live/" + f)
    os.makedirs(RAIZ, exist_ok=True)
    r = _run("mount", "-t", "squashfs", "-o", "ro,noexec,nodev,nosuid,loop", origen["filesystem.squashfs"], RAIZ)
    if r.returncode != 0:
        raise Fallo("otro", r.stderr.strip())
    try:
        with open(os.path.join(RAIZ, "etc/privchat-live/version")) as f:
            version = f.read().strip()
    except OSError:
        raise Fallo("otro", "la ISO no dice su versión")
    finally:
        _desmontar(RAIZ)
    if not re.match(r"^[0-9][0-9A-Za-z.+~-]*$", version):
        raise Fallo("otro", "versión ilegible")
    with open(VERSION_ISO, "w") as f:
        f.write(version + "\n")
    origen["version"] = VERSION_ISO
    _origen.clear()
    _origen.update(origen)
    return version


def montar_nueva(img):
    """Monta (solo lectura) la partición de sistema de la imagen nueva, o la ISO; devuelve su versión."""
    _desmontar(RAIZ)
    _desmontar(NUEVA)
    os.makedirs(NUEVA, exist_ok=True)
    _origen.clear()
    if img.endswith(".iso"):
        return _montar_iso(img)
    r = _run("sfdisk", "-J", img)
    try:
        partes = json.loads(r.stdout)["partitiontable"]["partitions"]
        sis = next(p for p in partes if p.get("type", "").upper() == "C12A7328-F81F-11D2-BA4B-00A0C93EC93B")
    except (ValueError, KeyError, StopIteration):
        raise Fallo("otro", "la imagen no tiene partición de sistema")
    r = _run("mount", "-t", "vfat", "-o", "ro,noexec,nodev,nosuid,loop,offset=%d,sizelimit=%d"
             % (sis["start"] * 512, sis["size"] * 512), img, NUEVA)
    if r.returncode != 0:
        raise Fallo("otro", r.stderr.strip())
    for f in FICHEROS:
        if not os.path.isfile(os.path.join(NUEVA, "live-a", f)):
            raise Fallo("otro", "a la imagen le falta live-a/" + f)
    _origen.update({f: os.path.join(NUEVA, "live-a", f) for f in FICHEROS})
    with open(os.path.join(NUEVA, "live-a", "version")) as f:
        return f.read().strip()


def _escribir_atomico(ruta, texto):
    tmp = ruta + ".nuevo"
    with open(tmp, "w") as f:
        f.write(texto)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, ruta)
    fd = os.open(os.path.dirname(ruta), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _copiar(origen, destino, avance, base, total):
    hecho = 0
    h = hashlib.sha256()
    with open(origen, "rb") as fo, open(destino, "wb") as fd:
        while True:
            b = fo.read(TROZO)
            if not b:
                break
            fd.write(b)
            h.update(b)
            hecho += len(b)
            avance((base + hecho) / total)
        fd.flush()
        os.fsync(fd.fileno())
        # que la relectura venga del USB, no de la caché
        os.posix_fadvise(fd.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
    return h.hexdigest()


def _releer(ruta):
    h = hashlib.sha256()
    fd = os.open(ruta, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        while True:
            b = os.read(fd, TROZO)
            if not b:
                break
            h.update(b)
    finally:
        os.close(fd)
    return h.hexdigest()


def _quitar(ruta):
    """Borra una carpeta del USB. Antes era rmtree(ignore_errors=True): el
    07-12, tras cortar una instalación a mitad, el reintento borró los ficheros
    pero no la carpeta, y se callaba; luego makedirs fallaba con «File exists»
    en cada intento. Ahora se reintenta una vez y, si queda, se dice por qué.
    Lo que se vio: el núcleo encontró la FAT incoherente («deleting FAT entry
    beyond EOF») y dejó la partición en solo lectura; eso es «reparar»."""
    ro = False
    for _ in range(2):
        if not os.path.lexists(ruta):
            return
        errores = []

        def anotar(_f, p, e):
            nonlocal ro
            ro = ro or getattr(e, "errno", None) == errno.EROFS
            errores.append("%s: %s" % (p, e))
        shutil.rmtree(ruta, onexc=anotar)
    if os.path.lexists(ruta):
        if ro:
            raise Fallo("reparar", "; ".join(errores)[:300])
        raise Fallo("otro", "no se puede borrar %s: %s" % (ruta, "; ".join(errores)[:300]))


def instalar(avance=None):
    """Copia la imagen nueva (ya montada en NUEVA) al hueco libre y cambia el arranque."""
    avance = avance or (lambda x: None)
    actual = hueco_en_uso()
    if actual not in ("live-a", "live-b"):
        raise Fallo("otro", "no sé desde qué hueco ha arrancado")
    otro = "live-b" if actual == "live-a" else "live-a"
    if set(_origen) != set(FICHEROS):
        raise Fallo("otro", "no hay imagen nueva montada")
    tam = {f: os.path.getsize(_origen[f]) for f in FICHEROS}
    total = sum(tam.values())
    r = _run("mount", "-o", "remount,rw", MEDIO)
    if r.returncode != 0:
        raise Fallo("otro", r.stderr.strip())
    try:
        dest = os.path.join(MEDIO, otro)
        temp = dest + ".nuevo"
        _quitar(temp)  # lo que dejó a medias un corte anterior
        st = os.statvfs(MEDIO)
        libre = st.f_bavail * st.f_frsize
        if os.path.isdir(dest):
            libre += sum(os.path.getsize(os.path.join(dest, f)) for f in os.listdir(dest)
                         if os.path.isfile(os.path.join(dest, f)))
        if libre < total + 16 * 1024 * 1024:
            raise Fallo("sitio", "%d MiB libres, hacen falta %d" % (libre >> 20, total >> 20))
        # el hueco viejo se quita antes de copiar: con dos versiones y el margen
        # justo, no caben las tres a la vez. Hasta el cambio de hueco.cfg se
        # arranca el hueco en uso, que no se toca.
        _quitar(dest)
        os.makedirs(temp)
        hechos = 0
        sumas = {}
        for f in FICHEROS:
            sumas[f] = _copiar(_origen[f], os.path.join(temp, f), avance, hechos, total * 2)
            hechos += tam[f]
        for f in FICHEROS:
            if _releer(os.path.join(temp, f)) != sumas[f]:
                raise Fallo("otro", "la copia de %s no se lee igual: el USB puede estar fallando" % f)
            hechos += tam[f]
            avance(hechos / (total * 2))
        os.rename(temp, dest)
        _escribir_atomico(os.path.join(MEDIO, "boot/grub/hueco.cfg"),
                          "set hueco=%s\nset otro=%s\n" % (otro, actual))
        _escribir_atomico(os.path.join(MEDIO, "privchat-live/hueco"), otro + "\n")
    except OSError as e:
        raise Fallo("reparar" if e.errno == errno.EROFS else "otro", str(e))
    finally:
        os.sync()
        _run("mount", "-o", "remount,ro", MEDIO)
    return otro


def terminar():
    _origen.clear()
    _desmontar(RAIZ)
    _desmontar(NUEVA)
    _desmontar(TRAE)


def main():
    if len(sys.argv) < 2:
        print(__doc__ or "", file=sys.stderr)
        return 2
    if sys.argv[1] == "buscar":
        print("disponible:", disponible(), "| en uso:", version_en_uso(), hueco_en_uso())
        for m in medios():
            print("medio:", *m)
        return 0
    if sys.argv[1] in ("instalar", "descargada"):
        try:
            if sys.argv[1] == "descargada":
                hay = descargada()
                if not hay:
                    raise Fallo("sin_imagen")
                img, sumas, firma = hay
            else:
                montar_trae(sys.argv[2])
                img, sumas, firma = buscar()
            print("imagen:", img)
            verificar(img, sumas, firma)
            print("firma y suma: bien")
            nueva = montar_nueva(img)
            print("versión nueva:", nueva, "| en uso:", version_en_uso())
            if not mayor(nueva, version_en_uso()):
                raise Fallo("version", nueva)
            print("instalada en", instalar())
            return 0
        except Fallo as e:
            print("FALLO", e, file=sys.stderr)
            return 1
        finally:
            terminar()
    return 2


if __name__ == "__main__":
    sys.exit(main())
