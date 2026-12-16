#!/usr/bin/python3 -I
# PrivChat Live (F3): clasifica una captura pcap de la tarjeta de la máquina
# virtual (QEMU filter-dump). Criterio del §6.4: solo DHCP y TCP hacia
# repetidores de Tor o puentes; ni DNS, ni NTP, ni mDNS, ni HTTP en claro.
# Uso: trafico.py captura.pcap [direcciones-de-tor.txt]
# Con la lista (una IP por línea: repetidores del consenso y puentes) dice
# además qué TCP va a algo que no está en ella.
import collections
import struct
import sys


def paquetes(ruta):
    d = open(ruta, "rb").read()
    magia = struct.unpack_from("<I", d, 0)[0]
    e = "<" if magia in (0xA1B2C3D4, 0xA1B23C4D) else ">"
    p = 24
    while p + 16 <= len(d):
        _, _, incl, _ = struct.unpack_from(e + "IIII", d, p)
        yield d[p + 16:p + 16 + incl]
        p += 16 + incl


def opcion_dhcp(carga, codigo):
    p = 240
    while p < len(carga):
        c = carga[p]
        if c == 255:
            break
        if c == 0:
            p += 1
            continue
        n = carga[p + 1]
        if c == codigo:
            return carga[p + 2:p + 2 + n]
        p += 2 + n
    return None


def main():
    conocidas = set()
    if len(sys.argv) > 2:
        conocidas = {l.strip() for l in open(sys.argv[2]) if l.strip()}
    clases = collections.Counter()
    destinos = collections.Counter()
    raros = []
    macs = set()
    nombres = set()
    for f in paquetes(sys.argv[1]):
        if len(f) < 14:
            continue
        tipo = struct.unpack_from(">H", f, 12)[0]
        macs.add(f[6:12].hex(":"))
        if tipo == 0x86DD:
            clases["IPv6"] += 1; raros.append("IPv6"); continue
        if tipo == 0x0806:
            clases["ARP"] += 1; continue
        if tipo != 0x0800:
            clases["eth %#x" % tipo] += 1; raros.append("eth %#x" % tipo); continue
        ip = f[14:]
        ihl = (ip[0] & 15) * 4
        proto = ip[9]
        org = ".".join(map(str, ip[12:16]))
        dst = ".".join(map(str, ip[16:20]))
        resto = ip[ihl:]
        saliente = org.startswith("10.0.2.") and org != "10.0.2.2"
        if proto == 17:
            sp, dp = struct.unpack_from(">HH", resto, 0)
            carga = resto[8:]
            if {sp, dp} & {67, 68}:
                clases["DHCP"] += 1
                if dp == 67:
                    for cod, que in ((12, "nombre"), (81, "FQDN")):
                        v = opcion_dhcp(carga, cod)
                        if v is not None:
                            nombres.add("%s=%r" % (que, v))
                continue
            que = {53: "DNS", 123: "NTP", 5353: "mDNS", 5355: "LLMNR", 137: "NetBIOS", 1900: "SSDP"}.get(dp) or \
                {53: "DNS", 123: "NTP", 5353: "mDNS"}.get(sp) or "UDP %d" % dp
            clases[que] += 1
            raros.append("%s %s -> %s" % (que, org, dst))
        elif proto == 6:
            sp, dp = struct.unpack_from(">HH", resto, 0)
            off = (resto[12] >> 4) * 4
            carga = resto[off:]
            if saliente:
                destinos["%s:%d" % (dst, dp)] += 1
                if carga[:4] in (b"GET ", b"POST", b"HEAD", b"PUT ", b"CONN"):
                    clases["HTTP en claro"] += 1
                    raros.append("HTTP %s:%d %r" % (dst, dp, carga[:60]))
                elif conocidas and dst not in conocidas:
                    clases["TCP a algo que no es Tor"] += 1
                else:
                    clases["TCP"] += 1
            else:
                clases["TCP (respuestas)"] += 1
        elif proto == 1:
            clases["ICMP"] += 1
        else:
            clases["IP proto %d" % proto] += 1; raros.append("IP proto %d" % proto)
    for k, v in clases.most_common():
        print("%-28s %d" % (k, v))
    print("MAC vistas:", ", ".join(sorted(macs)))
    print("nombre en el DHCP:", ", ".join(sorted(nombres)) or "ninguno")
    print("destinos TCP (%d):" % len(destinos))
    for k, v in destinos.most_common():
        marca = "" if not conocidas else ("  tor" if k.split(":")[0] in conocidas else "  ¿?")
        print("   %-24s %6d%s" % (k, v, marca))
    if raros:
        print("FUERA DEL CRITERIO (%d), primeros:" % len(raros))
        for r in raros[:30]:
            print("   ", r)
    else:
        print("nada fuera del criterio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
