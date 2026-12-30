#!/bin/bash
# PrivChat Live: monta la imagen de disco para USB (diseno §6.2) a partir del
# arbol de la ISO que deja construir.sh. Como root:
#   wsl -u root -e bash hacer-img.sh <nombre> [<nombre de la version anterior>]
#
# Tabla GPT:
#   1  BIOS boot (1 MiB)            GRUB para BIOS heredado
#   2  sistema, FAT32 = particion EFI, etiqueta PRIVCHAT
#        EFI/boot/      shim y GRUB firmados de Debian (Secure Boot)
#        boot/grub/     menu comun a BIOS y UEFI
#        live-a/ live-b/  dos huecos: nucleo, initrd y squashfs de cada version
#        privchat-live/hueco   el hueco activo (lo cambia el actualizador, F4)
# El volumen persistente (particion 3) lo crea la bienvenida en el espacio
# libre del USB (F2); la imagen no lo lleva.
#
# Con <version anterior>, el hueco live-b lleva esa version: sirve para probar
# la entrada «version anterior» del menu.
set -euo pipefail
N=${1:?nombre}; ANT=${2:-}
R=/srv/live-f0; C=$R/chroot; S=$R/salida
A=$S/$N.arbol
[ -d "$A" ] || { echo "no existe $A: construye antes con construir.sh" >&2; exit 1; }
IMG=$S/$N.img
exec > >(tee "$S/$N.img.log") 2>&1
echo "== hacer-img.sh $N $(date -u +%FT%TZ)"
SDE=$(stat -c %Y "$A/live/filesystem.squashfs")

for d in proc sys dev dev/pts; do mountpoint -q "$C/$d" || mount --bind /$d "$C/$d"; done
chroot "$C" sh -c 'command -v sgdisk >/dev/null && command -v grub-install >/dev/null' || \
    chroot "$C" env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends gdisk mtools grub2-common >/dev/null

# Tamano de la particion de sistema: dos huecos con margen, redondeado a 64 MiB
hueco=$(du -sb "$A/live" | cut -f1)
sis=$(( (2 * hueco + 256*1024*1024 + 64*1024*1024 - 1) / (64*1024*1024) * 64 ))
total=$(( sis + 4 ))
echo "hueco: $hueco bytes; particion de sistema: $sis MiB; imagen: $total MiB"

T=$C/tmp/img-$N
rm -rf "$T"; mkdir -p "$T/raiz"
rm -f "$IMG"; truncate -s ${total}M "$IMG"
sgd() { chroot "$C" sgdisk "$@"; }
mv "$IMG" "$T/disco.img"
sgd --disk-guid=50524956-4348-4154-4c49-564500000001 \
    -n 1:2048:+1M -t 1:ef02 -c 1:"BIOS" -u 1:50524956-4348-4154-4c49-564500000002 \
    -n 2:0:+${sis}M -t 2:ef00 -c 2:"PrivChat" -u 2:50524956-4348-4154-4c49-564500000003 \
    /tmp/img-$N/disco.img >/dev/null
sgd -p /tmp/img-$N/disco.img | tail -4

# Contenido de la particion de sistema
P=$T/raiz
mkdir -p "$P/EFI/boot" "$P/EFI/debian" "$P/boot/grub" "$P/live-a" "$P/privchat-live" "$P/.disk"
cp "$A/EFI/boot/bootx64.efi" "$A/EFI/boot/grubx64.efi" "$P/EFI/boot/"
cp -r "$A/boot/grub/x86_64-efi" "$A/boot/grub/unicode.pf2" "$A/boot/grub/config.cfg" \
      "$A/boot/grub/theme.cfg" "$A/boot/grub/live-theme" "$A/boot/grub/splash.png" "$P/boot/grub/" 2>/dev/null || true
cp "$A/.disk/info" "$P/.disk/info"
for f in vmlinuz initrd.img filesystem.squashfs filesystem.packages; do cp "$A/live/$f" "$P/live-a/"; done
cat "$A/.version" > "$P/live-a/version"
if [ -n "$ANT" ]; then
    mkdir -p "$P/live-b"
    for f in vmlinuz initrd.img filesystem.squashfs filesystem.packages; do cp "$S/$ANT.arbol/live/$f" "$P/live-b/"; done
    cat "$S/$ANT.arbol/.version" > "$P/live-b/version"
fi
echo "live-a" > "$P/privchat-live/hueco"
printf 'search --set=root --file /.disk/info\nset prefix=($root)/boot/grub\nconfigfile ($root)/boot/grub/grub.cfg\n' > "$P/EFI/debian/grub.cfg"

# Parametros del nucleo: los de la ISO, cambiando findiso por el hueco
PARAM=$(sed -n 's/^[[:space:]]*append //p' "$A/isolinux/live.cfg" | head -1)
SEG="nomodeset privchat.graficos=software"
# H15-01: la bienvenida avisa si el nucleo arranca con algo que no sea esto; que su lista este al dia.
# (La imagen de depuracion arranca a proposito con parametros de prueba y no se mira.)
# AQUI: la carpeta live/ cuando el guion corre copiado en /srv/live-f0 (hacer-img-en-uso.sh), como construir.sh.
COMPROBAR="${AQUI:-$(dirname "$(readlink -f "$0")")/..}/imagen/config/includes.chroot/usr/lib/privchat-live/arranque.py"
[ -s "$COMPROBAR" ] || { echo "ERROR: no encuentro arranque.py en $COMPROBAR (falta AQUI=.../live)"; exit 1; }
case "$PARAM" in
    *privchat.auto=*) ;;
    *) python3 "$COMPROBAR" $PARAM $SEG live-media-path=/live-a live-media-path=/live-b ;;
esac
cat > "$P/boot/grub/grub.cfg" <<EOF
source /boot/grub/config.cfg
# El hueco activo y el otro; el actualizador (F4) cambia /boot/grub/hueco.cfg
set hueco=live-a
set otro=live-b
if [ -f /boot/grub/hueco.cfg ]; then source /boot/grub/hueco.cfg; fi
if [ -f /\$hueco/version ]; then cat --set=ver /\$hueco/version; fi

menuentry "PrivChat Live" --hotkey=p {
	linux	/\$hueco/vmlinuz $PARAM live-media-path=/\$hueco
	initrd	/\$hueco/initrd.img
}
menuentry "PrivChat Live (gráficos seguros · safe graphics)" --hotkey=g {
	linux	/\$hueco/vmlinuz $PARAM $SEG live-media-path=/\$hueco
	initrd	/\$hueco/initrd.img
}
if [ -f /\$otro/vmlinuz ]; then
	menuentry "PrivChat Live (versión anterior · previous version)" --hotkey=a {
		linux	/\$otro/vmlinuz $PARAM live-media-path=/\$otro
		initrd	/\$otro/initrd.img
	}
fi
if [ "\${grub_platform}" = "efi" ]; then
	menuentry "UEFI" --hotkey=f {
		fwsetup
	}
fi
EOF

# FAT32 con numero de serie fijo, fechas fijas; GRUB para BIOS con grub-install
find "$P" -exec touch -h -d @"$SDE" {} +
LOOP=$(losetup -fP --show "$T/disco.img")
trap 'umount "$C/mnt/sis" 2>/dev/null || true; losetup -d "$LOOP" 2>/dev/null || true' EXIT
sleep 1
chroot "$C" mkfs.fat -F 32 -n PRIVCHAT -i 50524956 "${LOOP}p2" >/dev/null
mkdir -p "$C/mnt/sis"
mount -t vfat -o uid=0,gid=0 "${LOOP}p2" "$C/mnt/sis"
cp -r --preserve=timestamps "$P/." "$C/mnt/sis/"
chroot "$C" grub-install --target=i386-pc --boot-directory=/mnt/sis/boot     --modules="part_gpt fat search search_fs_file configfile" --no-floppy "$LOOP"
rm -rf "$C/mnt/sis/boot/grub/locale" "$C/mnt/sis/boot/grub/grubenv"
find "$C/mnt/sis" -exec touch -h -d @"$SDE" {} + 2>/dev/null || true
df -h "$C/mnt/sis" | tail -1 | sed 's/^/particion de sistema: /'
umount "$C/mnt/sis"
losetup -d "$LOOP"
trap - EXIT

mv "$T/disco.img" "$IMG"
rm -rf "$T"
stat -c 'TAMANO IMG: %s bytes' "$IMG"
sha256sum "$IMG" | tee "$S/$N.img.sha256"
echo "== hacer-img.sh terminado $(date -u +%FT%TZ)"
