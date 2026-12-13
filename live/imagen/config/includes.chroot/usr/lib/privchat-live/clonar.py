#!/usr/bin/python3 -I
# PrivChat Live: crear otro PrivChat Live en otro USB desde este (diseño §7.2,
# §6.7.5, D12). Copia SOLO el sistema: la tabla de particiones, el arranque
# BIOS y la partición de sistema con las versiones que tenga. El volumen
# cifrado no se copia nunca: el USB nuevo arranca sin identidad, y quien lo use
# crea la suya (o restaura una copia periódica, que es el respaldo bueno).
#
#   1. copia en crudo desde el principio del disco hasta el final de la
#      partición de sistema (la tabla primaria, BIOS, PrivChat);
#   2. en la tabla del USB nuevo: quita la entrada del volumen si venía, pone
#      la tabla de respaldo al final del disco y GUID nuevos (sgdisk);
#   3. relee del USB nuevo la zona de particiones y la compara con la origen.
#
# Destinos: solo discos USB o extraíbles, nunca el de arranque, nunca uno
# montado, y donde quepa. Lo borra entero: la bienvenida lo pide confirmar.
#
# Uso para pruebas, como root: clonar.py lista | crear <disco>
import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, "/usr/lib/privchat-live")
import volumen  # noqa: E402

TROZO = 4 * 1024 * 1024
EFI = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"
BIOS = "21686148-6449-6E6F-744E-656564454649"
SISTEMA = (EFI, BIOS)  # lo que viaja; todo lo demás (el volumen) no


class Fallo(Exception):
    """clave: no_disponible, destino, montado, pequeno, verificar, otro"""

    def __init__(self, clave, detalle=""):
        super().__init__(clave + (": " + detalle if detalle else ""))
        self.clave = clave
        self.detalle = detalle


def _run(*orden):
    return subprocess.run(list(orden), capture_output=True, text=True, check=False)


def _disco_arranque():
    disco, _ = volumen.disco_arranque()
    return disco


def disponible():
    """Solo desde un USB hecho con la imagen de disco (la ISO no tiene la tabla)."""
    try:
        return _disco_arranque() is not None and fin_sistema() > 0
    except Fallo:
        return False


def _particiones(disco):
    r = _run("sfdisk", "-J", disco)
    try:
        return json.loads(r.stdout)["partitiontable"]["partitions"]
    except (ValueError, KeyError):
        return []


def fin_sistema(disco=None):
    """Byte donde acaba la partición de sistema (EFI, «PrivChat») del disco de arranque."""
    disco = disco or _disco_arranque()
    if not disco:
        raise Fallo("no_disponible")
    r = _run("sfdisk", "-J", disco)
    try:
        partes = json.loads(r.stdout)["partitiontable"]["partitions"]
        sis = next(p for p in partes if p.get("type", "").upper() == EFI)
    except (ValueError, KeyError, StopIteration):
        raise Fallo("no_disponible", "sin partición de sistema")
    return (sis["start"] + sis["size"]) * 512


def destinos():
    """[(disco, modelo, bytes)] de discos USB o extraíbles donde cabe el sistema."""
    arranque = _disco_arranque()
    falta = fin_sistema() + 64 * 1024 * 1024  # y algo de sitio para la tabla de respaldo
    r = _run("lsblk", "-J", "-b", "-p", "-d", "-o", "NAME,TYPE,TRAN,RM,RO,SIZE,MODEL,VENDOR")
    salida = []
    try:
        discos = json.loads(r.stdout)["blockdevices"]
    except (ValueError, KeyError):
        return salida
    for d in discos:
        if d.get("type") != "disk" or d.get("name") == arranque or d.get("ro") in (True, "1", 1):
            continue
        if d.get("tran") != "usb" and d.get("rm") not in (True, "1", 1):
            continue  # nunca un disco interno
        tam = int(d.get("size") or 0)
        if tam < falta:
            continue
        modelo = " ".join(x for x in ((d.get("vendor") or "").strip(), (d.get("model") or "").strip()) if x)
        salida.append((d["name"], modelo or os.path.basename(d["name"]), tam))
    return salida


def _montado(disco):
    r = _run("lsblk", "-J", "-p", "-o", "NAME,MOUNTPOINTS", disco)
    try:
        arbol = json.loads(r.stdout)["blockdevices"]
    except (ValueError, KeyError):
        return False

    def mira(lista):
        for d in lista:
            if any(m for m in (d.get("mountpoints") or []) if m):
                return True
            if mira(d.get("children") or []):
                return True
        return False
    return mira(arbol)


def crear(destino, avance=None):
    """Borra `destino` y deja en él un PrivChat Live sin volumen."""
    avance = avance or (lambda x: None)
    origen = _disco_arranque()
    if not origen:
        raise Fallo("no_disponible")
    if destino not in [d[0] for d in destinos()]:
        raise Fallo("destino", destino)
    if _montado(destino):
        raise Fallo("montado", destino)
    fin = fin_sistema(origen)
    inicio_part = 1024 * 1024  # la primera partición empieza en el sector 2048
    try:
        _run("wipefs", "-a", destino)
        # 1. copia; la mitad del avance
        h = hashlib.sha256()
        hecho = 0
        with open(origen, "rb", buffering=0) as fo, open(destino, "r+b", buffering=0) as fd:
            while hecho < fin:
                b = fo.read(min(TROZO, fin - hecho))
                if not b:
                    raise Fallo("otro", "el USB de arranque se acaba antes de tiempo")
                fd.write(b)
                if hecho + len(b) > inicio_part:
                    h.update(b[max(0, inicio_part - hecho):])
                hecho += len(b)
                avance(0.5 * hecho / fin)
            os.fsync(fd.fileno())
        # 2. tabla propia del USB nuevo. Las entradas se leen del USB de
        # arranque: su tabla primaria es la que se ha copiado, y en el nuevo
        # sfdisk aún no ve la GPT (el respaldo apunta más allá de su final y
        # solo enseña el MBR protector; medido el 07-12).
        r = _run("sgdisk", "-e", destino)
        if r.returncode != 0:
            raise Fallo("otro", r.stderr.strip()[-300:])
        for p in _particiones(origen):
            n = re.search(r"(\d+)$", p.get("node", ""))
            if n and p.get("type", "").upper() not in SISTEMA:
                r = _run("sgdisk", "-d", n.group(1), destino)  # el volumen no viaja
                if r.returncode != 0:
                    raise Fallo("otro", r.stderr.strip()[-300:])
        r = _run("sgdisk", "-G", destino)
        if r.returncode != 0:
            raise Fallo("otro", r.stderr.strip()[-300:])
        _run("blockdev", "--flushbufs", destino)
        _run("blockdev", "--rereadpt", destino)
        quedan = sorted(p.get("type", "").upper() for p in _particiones(destino))
        if quedan != sorted(SISTEMA):
            raise Fallo("otro", "la tabla del USB nuevo no ha quedado bien: %s" % quedan)
        # 3. relectura de las particiones, sin caché
        h2 = hashlib.sha256()
        hecho = inicio_part
        fd = os.open(destino, os.O_RDONLY)
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
            os.lseek(fd, inicio_part, os.SEEK_SET)
            while hecho < fin:
                b = os.read(fd, min(TROZO, fin - hecho))
                if not b:
                    break
                h2.update(b)
                hecho += len(b)
                avance(0.5 + 0.5 * (hecho - inicio_part) / (fin - inicio_part))
        finally:
            os.close(fd)
        if h2.hexdigest() != h.hexdigest():
            raise Fallo("verificar", "lo copiado no se lee igual: el USB nuevo puede estar fallando")
    except OSError as e:
        raise Fallo("otro", str(e))
    finally:
        os.sync()


def main():
    if len(sys.argv) < 2:
        print(__doc__ or "", file=sys.stderr)
        return 2
    try:
        if sys.argv[1] == "lista":
            print("disponible:", disponible(), "| sistema hasta", fin_sistema() >> 20, "MiB")
            for d in destinos():
                print("destino:", d[0], d[1], d[2] >> 20, "MiB")
            return 0
        if sys.argv[1] == "crear":
            crear(sys.argv[2], lambda x: None)
            print("hecho en", sys.argv[2])
            return 0
    except Fallo as e:
        print("FALLO", e, file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
