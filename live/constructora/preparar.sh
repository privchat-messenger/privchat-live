#!/bin/bash
# F0 de PrivChat Live: prepara la "constructora" dentro de WSL (Ubuntu 22.04).
# Se ejecuta como root: wsl -u root -e bash preparar.sh
#
# 1. Instala en Ubuntu lo que hace falta para crear un entorno Debian 13 y para
#    arrancar imagenes con KVM: debootstrap, QEMU y el firmware UEFI (OVMF).
# 2. Baja por HTTPS el anillo de claves de Debian (el de Ubuntu 22.04 no trae
#    las de bookworm ni trixie) y comprueba sus huellas contra una segunda
#    fuente, la pagina de claves de ftp-master.debian.org.
# 3. Crea un Debian 13 "trixie" en /srv/live-f0/chroot con live-build dentro.
#    La imagen se construye ahi, con el live-build de Debian 13, no el de Ubuntu.
set -euo pipefail
R=/srv/live-f0
mkdir -p "$R"
exec > >(tee -a "$R/preparar.log") 2>&1
echo "== preparar.sh $(date -u +%FT%TZ)"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends debootstrap qemu-system-x86 qemu-utils ovmf \
    socat bc python3 curl gnupg ca-certificates

# --- anillo de claves de Debian, verificado por dos caminos
K="$R/claves"
mkdir -p "$K"
cd "$K"
deb=$(curl -fsSL https://deb.debian.org/debian/pool/main/d/debian-archive-keyring/ \
      | grep -o 'debian-archive-keyring_[0-9.]*_all\.deb' | sort -uV | tail -1)
echo "anillo: $deb"
curl -fsSLO "https://deb.debian.org/debian/pool/main/d/debian-archive-keyring/$deb"
sha256sum "$deb"
rm -rf x && mkdir x && dpkg-deb -x "$deb" x
ANILLO=$(ls x/usr/share/keyrings/debian-archive-keyring.* | head -1)
echo "fichero: $ANILLO"
gpg --show-keys --with-colons "$ANILLO" | awk -F: '/^fpr/{print $10}' | sort -u > huellas-anillo.txt
curl -fsSL https://ftp-master.debian.org/keys.html | tr -d ' ' | grep -oE '[0-9A-F]{40}' | sort -u > huellas-ftpmaster.txt
echo "huellas del anillo que tambien publica ftp-master:"
comm -12 huellas-anillo.txt huellas-ftpmaster.txt | tee huellas-comunes.txt
# La clave de firma automatica de trixie tiene que estar en las dos fuentes.
gpg --show-keys "$ANILLO" | grep -B1 -A1 '13/trixie' || { echo "FALTA la clave de trixie en el anillo"; exit 1; }
trixie=$(gpg --show-keys --with-colons "$ANILLO" | awk -F: '/^pub/{p=1} /^fpr/&&p{f=$10;p=0} /^uid/&&/13\/trixie/{print f}' | head -1)
grep -q "$trixie" huellas-ftpmaster.txt || { echo "La huella de trixie $trixie NO esta en ftp-master: paro"; exit 1; }
echo "clave de trixie $trixie: comprobada en las dos fuentes"
cp "$ANILLO" "$R/debian-archive-keyring.gpg"

# --- Debian 13 con live-build dentro
C="$R/chroot"
if [ ! -x "$C/usr/bin/lb" ]; then
    debootstrap --variant=minbase --keyring="$R/debian-archive-keyring.gpg" \
        --include=ca-certificates trixie "$C" http://deb.debian.org/debian \
        /usr/share/debootstrap/scripts/sid
    cat > "$C/etc/apt/sources.list" <<'FIN'
deb http://deb.debian.org/debian trixie main non-free-firmware
deb http://deb.debian.org/debian trixie-updates main non-free-firmware
deb http://security.debian.org/debian-security trixie-security main non-free-firmware
FIN
    mount --bind /proc "$C/proc"
    chroot "$C" apt-get update
    chroot "$C" env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        live-build debootstrap xorriso squashfs-tools dosfstools mtools cpio \
        isolinux syslinux-common grub-efi-amd64-bin grub-pc-bin zstd xz-utils \
        rsync procps
    umount "$C/proc"
fi
chroot "$C" dpkg-query -W live-build live-boot debootstrap 2>/dev/null || true
chroot "$C" lb --version
cat "$C/etc/debian_version"
du -sh "$C"
echo "== preparar.sh terminado $(date -u +%FT%TZ)"
