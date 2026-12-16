#!/usr/bin/env python3
"""Habla con privchat-mando (solo variante de depuracion) por el socket del
segundo puerto serie que abre arrancar.sh.

    python3 mando.py <socket> 'orden de bash' [plazo s]
    python3 mando.py <socket> 'root:orden como root'
    python3 mando.py <socket> --esperar        (hasta MANDO-LISTO o una orden que conteste)

Escribe la salida de la orden y sale con su codigo."""
import socket, sys, time

def hablar(ruta, orden, plazo):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(ruta)
    s.settimeout(plazo)
    s.sendall(orden.encode() + b"\n")
    buf = b""
    fin = time.time() + plazo
    while time.time() < fin:
        try:
            trozo = s.recv(65536)
        except socket.timeout:
            break
        if not trozo:
            break
        buf += trozo
        i = buf.find(b"MANDO-FIN ")
        if i >= 0 and buf.endswith(b"\n"):
            cola = buf[i:].split(b"\n")[0]
            sys.stdout.write(buf[:i].replace(b"MANDO-LISTO\n", b"").decode(errors="replace"))
            s.close()
            return int(cola.split()[1])
    sys.stdout.write(buf.decode(errors="replace"))
    s.close()
    return 124

if __name__ == "__main__":
    ruta, orden = sys.argv[1], sys.argv[2]
    plazo = float(sys.argv[3]) if len(sys.argv) > 3 else 120
    if orden == "--esperar":
        fin = time.time() + plazo
        while time.time() < fin:
            try:
                if hablar(ruta, "true", 5) == 0:
                    print("mando listo"); sys.exit(0)
            except OSError:
                pass
            time.sleep(3)
        print("mando no contesta"); sys.exit(1)
    sys.exit(hablar(ruta, orden, plazo))
