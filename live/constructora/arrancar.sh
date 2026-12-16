#!/bin/bash
# PrivChat Live: arranca la imagen en QEMU/KVM sin pantalla y recoge la
# consola serie y capturas. Como root:
#   wsl -u root -e bash arrancar.sh <iso|img> <uefi-sb|uefi|bios> <memoria MiB>
# Variables:
#   NORED=1        red de QEMU sin salida (pruebas con Avast encendido)
#   PLAZO=<s>      la maquina se apaga a los PLAZO segundos (de serie 900) o al ver «F0| FIN»
#   USB=<qcow2>    una .img entra como USB escribible por una capa qcow2 (la
#                  .img no cambia); con USB se reutiliza una capa ya hecha,
#                  que es arrancar otra vez el mismo USB
#   VARS=<fichero> variables UEFI ya existentes (la NVRAM del mismo PC)
#   DISCOS="a.qcow2 b.qcow2"  discos internos (F3)
#   QEMU_EXTRA="..."          lo que haga falta anadir a QEMU
#   SIGUE=1        no parar al ver «F0| FIN»: la maquina sigue hasta PLAZO o
#                  hasta que aparezca salida/<nombre>.parar (pruebas por mando)
# Variante de depuracion: salida/<nombre>.mando es el segundo puerto serie
# (privchat-mando); se le habla con mando.py
#   PARAMS="..."   arranca el nucleo directamente (sin menu ni Secure Boot)
#                  con los parametros de la imagen mas PARAMS (idiomas, etc.);
#                  SIN_AUTO=1 quita privchat.auto para ver la bienvenida
#                  HUECO=live-b arranca ese hueco de la .img (de serie live-a)
#                  INITRD=<fichero> otro initrd para el arranque directo
set -euo pipefail
ISO=$1; MODO=${2:-uefi-sb}; MEM=${3:-4096}; PLAZO=${PLAZO:-900}
R=/srv/live-f0; S=$R/salida
N=$(basename "${ISO%.*}")-$MODO-$MEM${ETIQUETA:+-$ETIQUETA}
LOG=$S/$N.serie; MON=$S/$N.monitor
rm -f "$LOG" "$MON"
case $MODO in
    uefi-sb) [ -n "${VARS:-}" ] || { VARS=$S/$N.vars; cp /usr/share/OVMF/OVMF_VARS_4M.ms.fd "$VARS"; }
             FW=(-machine q35,smm=on -global driver=cfi.pflash01,property=secure,value=on
                 -drive if=pflash,format=raw,unit=0,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd,readonly=on
                 -drive if=pflash,format=raw,unit=1,file=$VARS) ;;
    uefi)    [ -n "${VARS:-}" ] || { VARS=$S/$N.vars; cp /usr/share/OVMF/OVMF_VARS_4M.fd "$VARS"; }
             FW=(-machine q35
                 -drive if=pflash,format=raw,unit=0,file=/usr/share/OVMF/OVMF_CODE_4M.fd,readonly=on
                 -drive if=pflash,format=raw,unit=1,file=$VARS) ;;
    bios)    FW=(-machine q35) ;;
    *)       echo "modo: uefi-sb, uefi o bios" >&2; exit 2 ;;
esac
case $ISO in
    *.img) if [ -n "${USB:-}" ]; then CAPA=$USB; else
               CAPA=$S/$N.usb.qcow2
               qemu-img create -q -f qcow2 -b "$ISO" -F raw "$CAPA" "${TAMANO_USB:-16G}"
           fi
           UNIDAD="if=none,id=usb,format=qcow2,file=$CAPA" ;;
    *)     UNIDAD="if=none,id=usb,format=raw,readonly=on,file=$ISO" ;;
esac
EXTRA=()
k=0
for d in ${DISCOS:-}; do
    EXTRA+=(-drive "if=none,id=d$k,format=qcow2,file=$d" -device "virtio-blk-pci,drive=d$k"); k=$((k+1))
done
DIRECTO=()
if [ -n "${PARAMS:-}" ]; then
    A=$S/$(basename "${ISO%.*}").arbol
    BASE=$(sed -n 's/^[[:space:]]*append //p' "$A/isolinux/live.cfg" | head -1)
    [ -n "${SIN_AUTO:-}" ] && BASE=$(echo "$BASE" | sed 's/privchat.auto=[a-z]*//')
    case $ISO in *.img) BASE="$BASE live-media-path=/${HUECO:-live-a}" ;; esac
    DIRECTO=(-kernel "$A/live/vmlinuz" -initrd "${INITRD:-$A/live/initrd.img}" -append "$BASE $PARAMS")
fi
BOOTIDX=0; [ -n "${PARAMS:-}" ] && BOOTIDX=1
RED="user,id=n0"
[ -n "${NORED:-}" ] && RED="$RED,restrict=on"
t0=$(date +%s.%N)
# shellcheck disable=SC2086
qemu-system-x86_64 -enable-kvm -cpu host -smp 2 -m "$MEM" "${FW[@]}" \
    -drive "$UNIDAD" "${EXTRA[@]}" "${DIRECTO[@]}" \
    -device qemu-xhci -device "usb-storage,id=usbdisco,drive=usb,bootindex=$BOOTIDX" \
    -audiodev none,id=snd0 -device intel-hda -device hda-duplex,audiodev=snd0 \
    -netdev "$RED" -device virtio-net-pci,netdev=n0 \
    -vga std -display none -serial file:"$LOG" \
    -monitor unix:"$MON",server,nowait -serial unix:"$S/$N.mando",server,nowait \
    -no-reboot ${QEMU_EXTRA:-} &
Q=$!
fin=0; MARCA=""
captura() { echo "screendump $S/$N-$1.ppm" | socat - unix-connect:"$MON" >/dev/null 2>&1 || true; }
for i in $(seq 1 "$PLAZO"); do
    sleep 1
    kill -0 $Q 2>/dev/null || { fin=1; break; }
    if [ -z "$MARCA" ] && grep -qa 'F0| INICIO' "$LOG" 2>/dev/null; then
        MARCA=$(echo "$(date +%s.%N) - $t0" | bc); echo "medidas empiezan a los $MARCA s"
    fi
    case $i in 30|60|120|240) captura $i ;; esac
    [ -z "${SIGUE:-}" ] && grep -qa 'F0| FIN' "$LOG" 2>/dev/null && { fin=2; break; }
    [ -e "$S/$N.parar" ] && { rm -f "$S/$N.parar"; fin=3; break; }
done
captura final
sleep 1
echo quit | socat - unix-connect:"$MON" >/dev/null 2>&1 || kill $Q 2>/dev/null || true
wait $Q 2>/dev/null || true
echo "fin=$fin (1 qemu salio, 2 medidas terminadas, 3 parada, 0 plazo) tras $(echo "$(date +%s.%N) - $t0" | bc) s"
for p in "$S/$N"-*.ppm; do
    [ -f "$p" ] && python3 -I /srv/live-f0/ppm2png.py "$p" && rm -f "$p"
done
grep -a 'F0|' "$LOG" || { echo "sin medidas; ultimas lineas de la consola:"; tail -40 "$LOG"; }
