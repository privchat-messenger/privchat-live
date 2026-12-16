#!/usr/bin/python3 -I
# PrivChat Live (F3): cuenta cuántas veces sale cada texto en un volcado de
# RAM, en ASCII/UTF-8 y en UTF-16 (las cadenas de Java pueden ir así).
# Uso: buscar-marca.py volcado texto [texto...]
import mmap
import sys


def contar(m, aguja):
    n, p = 0, m.find(aguja)
    while p != -1:
        n += 1
        p = m.find(aguja, p + 1)
    return n


def main():
    with open(sys.argv[1], "rb") as f:
        m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        for t in sys.argv[2:]:
            a = contar(m, t.encode("utf-8"))
            u = contar(m, t.encode("utf-16-le"))
            print("%-40s utf-8: %d  utf-16: %d" % (t, a, u))
    return 0


if __name__ == "__main__":
    sys.exit(main())
