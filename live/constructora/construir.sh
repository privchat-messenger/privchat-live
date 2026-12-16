#!/bin/bash
# PrivChat Live: construye la imagen dentro del Debian 13 de la constructora.
# Como root:  wsl -u root -e bash construir.sh <nombre> <ruta del .deb>
#   VERSION_LIVE=1.27.0-2   numero de la imagen si no es el del .deb (revision de la base)
#   VARIANTE=producto|depuracion (de serie, producto)
#   COMPRESION=xz|zstd (de serie, xz)
# Deja en /srv/live-f0/salida/<nombre>.iso la ISO, su suma, el registro, la
# lista de paquetes y el arbol binary/ en /srv/live-f0/salida/<nombre>.arbol
# para que hacer-img.sh monte la imagen de disco.
set -euo pipefail
N=${1:?nombre}
DEB=${2:?ruta del .deb de PrivChat para escritorio}
VARIANTE=${VARIANTE:-producto}
R=/srv/live-f0; C=$R/chroot; S=$R/salida
AQUI=${AQUI:-$(cd "$(dirname "$0")/.." && pwd)}
mkdir -p "$S"
exec > >(tee "$S/$N.log") 2>&1
# live-build solo instala de packages.chroot lo que acabe en _<arquitectura>.deb (o _all.deb); con otro nombre lo
# ignora con un aviso y la imagen sale SIN la app (paso dos veces el 13-12, diseno L50.7).
[ -s "$DEB" ] || { echo "ERROR: no existe el .deb: $DEB"; exit 1; }
case "$(basename "$DEB")" in
    *_"$(dpkg-deb -f "$DEB" Architecture)".deb) ;;
    *) echo "ERROR: el .deb se llama $(basename "$DEB") y live-build solo lo instala si acaba en _$(dpkg-deb -f "$DEB" Architecture).deb"; exit 1 ;;
esac
echo "== construir.sh $N variante=$VARIANTE $(date -u +%FT%TZ)"
echo "app: $DEB"

# Fecha fija para que dos construcciones salgan iguales: la del .deb de la app
export SOURCE_DATE_EPOCH=$(stat -c %Y "$DEB")
echo "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH ($(date -u -d @$SOURCE_DATE_EPOCH +%F))"

montar() {
    for d in proc sys dev dev/pts; do mountpoint -q "$C/$d" || mount --bind /$d "$C/$d"; done
}
desmontar() {
    for d in dev/pts dev sys proc; do mountpoint -q "$C/$d" && umount -l "$C/$d" || true; done
}
trap desmontar EXIT
montar

B=$C/build
mkdir -p $R/cache
if [ -d "$B" ]; then
    [ -d "$B/cache" ] && { rm -rf $R/cache; mv "$B/cache" $R/cache; }
    chroot "$C" sh -c 'cd /build && lb clean --purge' >/dev/null 2>&1 || true
    rm -rf "$B"
fi
mkdir -p "$B"
rsync -a --delete "$AQUI/imagen/" "$B/"
mkdir -p "$B/config/packages.chroot" "$B/config/includes.chroot/etc/privchat-live"
cp "$DEB" "$B/config/packages.chroot/"
mv $R/cache "$B/cache"
# VERSION_LIVE: revisión de la base con la misma app (1.27.0-2, §10.2) o pruebas del actualizador
VERSION=${VERSION_LIVE:-$(dpkg-deb -f "$DEB" Version)}
echo "$SOURCE_DATE_EPOCH" > "$B/config/includes.chroot/etc/privchat-live/fecha-construccion"
echo "$VERSION" > "$B/config/includes.chroot/etc/privchat-live/version"
touch -d @$SOURCE_DATE_EPOCH "$B/config/includes.chroot/etc/privchat-live/"*
if [ "$VARIANTE" = depuracion ]; then
    : > "$B/config/includes.chroot/etc/privchat-live/depuracion"
    # clave de PRUEBAS para el actualizador (F4): nunca en el producto
    if [ -s $R/prueba-firma/publica.pgp ]; then
        cat $R/prueba-firma/publica.pgp >> "$B/config/includes.chroot/usr/share/privchat-live/firma.pgp"
        cat $R/prueba-firma/huella >> "$B/config/includes.chroot/usr/share/privchat-live/huellas"
    fi
else
    rm -f "$B/config/package-lists/depuracion.list.chroot" \
          "$B/config/includes.chroot/usr/local/sbin/privchat-medidas" \
          "$B/config/includes.chroot/etc/systemd/system/privchat-medidas.service"           "$B/config/includes.chroot/usr/local/sbin/privchat-mando"           "$B/config/includes.chroot/etc/systemd/system/privchat-mando.service" \
          "$B/config/includes.chroot/usr/local/sbin/privchat-red-diario" \
          "$B/config/includes.chroot/etc/systemd/system/privchat-red-diario.service"
fi
chmod +x "$B/auto/config" "$B"/config/hooks/live/*.hook.*

df -BM --output=avail,target / | tail -1 | sed 's/^/libre antes: /'
chroot "$C" sh -c "cd /build && VARIANTE=$VARIANTE COMPRESION=${COMPRESION:-xz} lb config" >/dev/null
t0=$(date +%s)
chroot "$C" env SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH sh -c 'cd /build && lb build'
t1=$(date +%s)
echo "TIEMPO de lb build: $((t1-t0)) s"
du -sh "$B" | sed 's/^/espacio total de build: /'

ISO=$(ls "$B"/*.iso | head -1)
cp "$ISO" "$S/$N.iso"
stat -c 'TAMANO ISO: %s bytes' "$S/$N.iso"
sha256sum "$S/$N.iso" | tee "$S/$N.sha256"
cp "$B/chroot.packages.live" "$S/$N.paquetes" 2>/dev/null || true
wc -l < "$S/$N.paquetes" | sed 's/^/paquetes en la imagen: /'
# el arbol de la ISO, para montar la imagen de disco
rm -rf "$S/$N.arbol"
cp -a "$B/binary" "$S/$N.arbol"
echo "$VERSION" > "$S/$N.arbol/.version"
mv "$B/cache" $R/cache
# la imagen sin la app no sirve de nada: se comprueba el paquete y su lanzador
PAQ_APP=$(dpkg-deb -f "$DEB" Package)
grep -q "^$PAQ_APP[[:space:]]" "$S/$N.paquetes" || { echo "ERROR: la imagen no lleva el paquete $PAQ_APP"; exit 1; }
# (sin grep -q: cortaria a unsquashfs a mitad y, con pipefail, daria un fallo que no lo es)
LANZADOR=$(chroot "$C" unsquashfs -l /build/binary/live/filesystem.squashfs | grep -c 'opt/privchat/bin/PrivChat$' || true)
[ "$LANZADOR" = 1 ] || { echo "ERROR: la imagen no lleva /opt/privchat/bin/PrivChat"; exit 1; }
echo "app en la imagen: $PAQ_APP $(awk -v p="$PAQ_APP" '$1==p{print $2}' "$S/$N.paquetes")"
# lo de la imagen que el diseno dice que no lleva (§6.1)
NOLLEVA="firefox|chromium|thunderbird|nautilus|pcmanfm|thunar|xterm|gnome-terminal|sudo|openssh-server|cups|avahi-daemon|modemmanager|brltty|systemd-timesyncd|chrony|ntp|ntpsec|tor|openjdk|default-jre"
echo "de la lista de «no lleva»: $(awk '{print $1}' "$S/$N.paquetes" | grep -E "^($NOLLEVA)$" | xargs || true)"
# el producto no puede llevar nada de la depuracion (el mando es una puerta trasera)
if [ "$VARIANTE" != depuracion ]; then
    DEP=$(chroot "$C" unsquashfs -l /build/binary/live/filesystem.squashfs         | grep -E 'privchat-(mando|medidas|red-diario)|etc/privchat-live/depuracion|bin/(xterm|xdotool|xclip|tcpdump)$' || true)
    if [ -n "$DEP" ]; then echo "ERROR: el producto lleva cosas de depuracion:"; echo "$DEP"; exit 1; fi
    HU=$(chroot "$C" unsquashfs -cat /build/binary/live/filesystem.squashfs usr/share/privchat-live/huellas | xargs)
    [ "$HU" = 081758897C0F9F6BB5B3D7815A25C27F62024CCF ] || { echo "ERROR: el producto acepta otras firmas: $HU"; exit 1; }
    echo "depuracion en el producto: nada (firma: solo 0817...4CCF)"
fi
# lo que se construye se borra para que la siguiente no ocupe el doble
rm -rf "$B"
sync; fstrim / 2>/dev/null || true
echo "== construir.sh terminado $(date -u +%FT%TZ)"
