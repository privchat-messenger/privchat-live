#!/usr/bin/python3 -I
# PrivChat Live (F3): lista las variables de un fichero de variables de OVMF
# (almacén autenticado), o compara dos: qué variables aparecen, desaparecen o
# cambian. Uso: nvram.py antes.vars [despues.vars]
import hashlib
import struct
import sys
import uuid

GUIDS = {
    "8be4df61-93ca-11d2-aa0d-00e098032b8c": "EFI_GLOBAL",
    "d719b2cb-3d3a-4596-a3bc-dad00e67656f": "IMAGE_SECURITY_DB",
    "605dab50-e046-4300-abb6-3dd810dd8b23": "SHIM",
    "4c19049f-4137-4dd3-9c10-8b97a83ffdfa": "MEMORY_TYPE_INFO",
    "eb704011-1402-11d3-8e77-00a0c969723b": "MTC",
}


def variables(ruta):
    datos = open(ruta, "rb").read()
    # cabecera del volumen de firmware: longitud de la cabecera en el byte 48
    long_cab = struct.unpack_from("<H", datos, 48)[0]
    p = long_cab + 28  # cabecera del almacén de variables (GUID 16 + tamaño 4 + formato/estado 4 + reservado 4)
    salida = {}
    while p + 60 <= len(datos):
        inicio, estado, _, atrib, cuenta = struct.unpack_from("<HBBIQ", datos, p)
        if inicio != 0x55AA:
            break
        _, _, tam_nombre, tam_datos = struct.unpack_from("<16sIII", datos, p + 16)
        guid = str(uuid.UUID(bytes_le=datos[p + 44:p + 60]))
        nombre = datos[p + 60:p + 60 + tam_nombre].decode("utf-16-le").rstrip("\0")
        valor = datos[p + 60 + tam_nombre:p + 60 + tam_nombre + tam_datos]
        if estado == 0x3F:  # VAR_ADDED, sin borrar
            clave = "%s:%s" % (GUIDS.get(guid, guid), nombre)
            salida[clave] = (atrib, valor)
        p += 60 + tam_nombre + tam_datos
        p = (p + 3) & ~3
    return salida


def resumen(v):
    atrib, valor = v
    return "attr=%#x %d B sha256=%s" % (atrib, len(valor), hashlib.sha256(valor).hexdigest()[:16])


def main():
    a = variables(sys.argv[1])
    if len(sys.argv) < 3:
        for k in sorted(a):
            print(k, resumen(a[k]))
        return 0
    b = variables(sys.argv[2])
    cambios = 0
    for k in sorted(set(a) | set(b)):
        if k not in a:
            print("NUEVA   ", k, resumen(b[k])); cambios += 1
        elif k not in b:
            print("BORRADA ", k, resumen(a[k])); cambios += 1
        elif a[k] != b[k]:
            print("CAMBIA  ", k, resumen(a[k]), "->", resumen(b[k]))
            if k.endswith(":MTC") or k.startswith("MTC"):
                print("         (contador monotónico del firmware: lo sube OVMF en cada arranque)")
            cambios += 1
    print("%d variables antes, %d después, %d diferencias" % (len(a), len(b), cambios))
    return 0


if __name__ == "__main__":
    sys.exit(main())
