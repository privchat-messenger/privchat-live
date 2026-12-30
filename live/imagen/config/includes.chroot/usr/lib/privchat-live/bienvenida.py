#!/usr/bin/python3 -I
# PrivChat Live: la bienvenida (diseno §6.3, §6.5, §12.1).
#
# Corre como root, en su propio servidor X, antes de la sesion y sin red.
# Pide idioma, teclado y hora; ofrece seguir sin guardar nada; y, plegadas,
# las opciones: MAC aleatoria, graficos por software y «Esta red bloquea Tor».
# Al terminar aplica lo que es del sistema (zona, hora, MAC, DNS) y deja los
# ajustes de la sesion en /run/privchat-live/sesion.env.
#
# Nunca escribe el reloj de hardware: la hora corregida vale para la sesion.

import datetime
import os
import subprocess
import sys
import threading

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

# python3 -I no anade la carpeta del guion a sys.path
sys.path.insert(0, "/usr/lib/privchat-live")
import volumen  # noqa: E402
import actualizar  # noqa: E402
import clonar  # noqa: E402
import arranque  # noqa: E402

RUN = "/run/privchat-live"
ETC = "/etc/privchat-live"

IDIOMAS = [
    ("es", "Español", "es_ES.UTF-8", "es", "Europe/Madrid"),
    ("en", "English", "en_US.UTF-8", "us", "Europe/London"),
    ("ru", "Русский", "ru_RU.UTF-8", "ru", "Europe/Moscow"),
    ("zh", "中文", "zh_CN.UTF-8", "us", "Asia/Shanghai"),
]

TECLADOS = [
    ("es", "", "Español"),
    ("us", "", "English (US)"),
    ("gb", "", "English (UK)"),
    ("latam", "", "Español (Latinoamérica)"),
    ("fr", "", "Français"),
    ("de", "", "Deutsch"),
    ("it", "", "Italiano"),
    ("pt", "", "Português"),
    ("br", "", "Português (Brasil)"),
    ("ru", "", "Русский"),
    ("ua", "", "Українська"),
    ("cn", "", "中文 (US)"),
]

T = {
    # H15-01: el USB ha arrancado con parámetros que no son los suyos.
    "arranque_raro": {
        "es": "⚠ Este USB no ha arrancado como se hizo. Alguien ha cambiado su arranque, o se ha cambiado a mano en "
              "el menú. Con ese cambio, otra persona puede estar viendo lo que escribes aquí.\n"
              "No escribas tu frase. Apaga, y vuelve a crear el USB desde una descarga comprobada.\n"
              "Lo que sobra: %s",
        "en": "⚠ This USB did not start the way it was made. Someone has changed how it boots, or it was changed by "
              "hand in the menu. With that change, someone else may be watching what you type here.\n"
              "Do not type your passphrase. Power off, and create the USB again from a verified download.\n"
              "Unexpected: %s",
        "ru": "⚠ Этот USB загрузился не так, как был создан. Кто-то изменил его загрузку, или она была изменена "
              "вручную в меню. При таком изменении кто-то другой может видеть то, что вы здесь вводите.\n"
              "Не вводите свою фразу. Выключите компьютер и создайте USB заново из проверенной загрузки.\n"
              "Лишнее: %s",
        "zh": "⚠ 此 USB 的启动方式与制作时不同。有人更改了它的启动项，或在菜单中手动更改过。"
              "这样一来，别人可能看得到你在这里输入的内容。\n"
              "不要输入你的口令短语。请关机，并用经过验证的下载重新制作 USB。\n"
              "多出的参数：%s",
    },
    "titulo": {"es": "Bienvenida a PrivChat Live", "en": "Welcome to PrivChat Live",
               "ru": "Добро пожаловать в PrivChat Live", "zh": "欢迎使用 PrivChat Live"},
    # L47: sin tarjeta wifi a la vista. Lo medido el 13-12: con el «inicio
    # rápido» de Windows, «Apagar» hiberna el núcleo y deja la tarjeta sin
    # soltar; entrando con «Reiniciar» aparece al momento.
    "sin_wifi": {"es": "No se ve ninguna tarjeta wifi. Por cable de red puedes seguir. Si este ordenador tiene wifi y también Windows: al «Apagar», Windows no apaga del todo (inicio rápido) y no suelta la tarjeta. Entra en Windows, elige «Reiniciar» y arranca este USB en ese reinicio.",
                 "en": "No wifi card is visible. With a network cable you can go on. If this computer has wifi and also Windows: on «Shut down», Windows does not shut down completely (fast startup) and does not release the card. Go into Windows, choose «Restart» and boot this USB stick during that restart.",
                 "ru": "Wi-Fi-адаптер не обнаружен. С сетевым кабелем можно продолжать. Если в этом компьютере есть Wi-Fi и установлена Windows: при «Завершении работы» Windows выключается не полностью (быстрый запуск) и не освобождает адаптер. Зайдите в Windows, выберите «Перезагрузка» и загрузитесь с этой флешки во время этой перезагрузки.",
                 "zh": "没有发现 Wi-Fi 网卡。用网线可以继续。如果这台电脑有 Wi-Fi 并且装有 Windows：选择“关机”时 Windows 并没有完全关闭（快速启动），也不会释放网卡。请进入 Windows，选择“重启”，并在这次重启时从此 U 盘启动。"},
    "wifi_apagada": {"es": "La wifi está apagada con el interruptor o la tecla de modo avión de este ordenador. Enciéndela para ver las redes.",
                     "en": "Wifi is switched off with this computer's switch or airplane-mode key. Turn it on to see the networks.",
                     "ru": "Wi-Fi выключен переключателем или клавишей режима полёта на этом компьютере. Включите его, чтобы увидеть сети.",
                     "zh": "Wi-Fi 已被这台电脑的开关或飞行模式键关闭。请打开它以查看网络。"},
    "idioma": {"es": "Idioma", "en": "Language", "ru": "Язык", "zh": "语言"},
    "teclado": {"es": "Teclado", "en": "Keyboard", "ru": "Клавиатура", "zh": "键盘"},
    "prueba": {"es": "Prueba el teclado aquí", "en": "Try the keyboard here",
               "ru": "Проверьте клавиатуру здесь", "zh": "在这里试试键盘"},
    "hora": {"es": "Hora", "en": "Time", "ru": "Время", "zh": "时间"},
    "zona": {"es": "Zona horaria", "en": "Time zone", "ru": "Часовой пояс", "zh": "时区"},
    "hora_txt": {"es": "¿Es esta la hora de tu reloj? Si no, corrígela: Tor no conecta con la hora mal puesta.",
                 "en": "Is this the time on your watch? If not, correct it: Tor will not connect with the wrong time.",
                 "ru": "Это время на ваших часах? Если нет, исправьте его: с неверным временем Tor не подключится.",
                 "zh": "这是你手表上的时间吗？如果不是，请改正：时间不对 Tor 无法连接。"},
    "corregir": {"es": "Corregir la hora", "en": "Correct the time", "ru": "Исправить время", "zh": "改正时间"},
    "fecha": {"es": "Fecha", "en": "Date", "ru": "Дата", "zh": "日期"},
    "pila": {"es": "La hora de este ordenador es anterior a la fecha de esta imagen: su pila está agotada. Corrige la hora antes de seguir.",
             "en": "This computer's clock is earlier than the date of this image: its battery is flat. Correct the time before going on.",
             "ru": "Часы этого компьютера показывают время раньше даты этого образа: батарейка села. Исправьте время, прежде чем продолжить.",
             "zh": "这台电脑的时间早于本镜像的日期：它的电池没电了。请先改正时间再继续。"},
    # L31 / §10.2: la imagen pasa de VIEJA_DIAS desde su construcción
    "vieja": {"es": "Esta imagen es del %s: tiene más de tres meses. Le faltan los arreglos de seguridad publicados desde entonces y sus puentes incorporados pueden haber caducado. Pon una versión nueva (Opciones → Buscar la versión nueva en otro USB) o graba otra desde privchat.wiki.",
              "en": "This image is from %s: it is more than three months old. It lacks the security fixes published since then, and its built-in bridges may have expired. Install a new version (Options → Look for the new version on another USB stick) or write a new one from privchat.wiki.",
              "ru": "Этот образ от %s: ему больше трёх месяцев. В нём нет исправлений безопасности, вышедших с тех пор, а встроенные мосты могли устареть. Установите новую версию (Параметры → Найти новую версию на другой флешке) или запишите новый образ с privchat.wiki.",
              "zh": "本镜像的日期是 %s：已超过三个月。它缺少此后发布的安全修复，内置网桥也可能已失效。请安装新版本（选项 → 在另一个 U 盘上查找新版本），或从 privchat.wiki 写入新的镜像。"},
    "guardar": {"es": "Guardar o no", "en": "Keep or not", "ru": "Сохранять или нет", "zh": "保存与否"},
    "amnesica": {"es": "Seguir sin guardar nada", "en": "Continue without keeping anything",
                 "ru": "Продолжить, ничего не сохраняя", "zh": "继续，不保存任何内容"},
    "amnesica_txt": {"es": "Al apagar se pierde todo: la identidad, los contactos y los mensajes de esta sesión. Quien te añada hoy no podrá escribirte mañana.",
                     "en": "Everything is lost when you shut down: this session's identity, contacts and messages. Whoever adds you today will not be able to write to you tomorrow.",
                     "ru": "При выключении всё теряется: личность, контакты и сообщения этого сеанса. Кто добавит вас сегодня, не сможет написать завтра.",
                     "zh": "关机时一切都会丢失：本次会话的身份、联系人和消息。今天添加你的人明天将无法给你发消息。"},
    "volumen": {"es": "Volumen persistente cifrado", "en": "Encrypted persistent volume",
                "ru": "Зашифрованный постоянный том", "zh": "加密持久卷"},
    "no_disponible": {"es": "No disponible", "en": "Not available", "ru": "Недоступно", "zh": "不可用"},
    "crear": {"es": "Crear un volumen cifrado en este USB", "en": "Create an encrypted volume on this USB stick",
              "ru": "Создать зашифрованный том на этой флешке", "zh": "在此 U 盘上创建加密卷"},
    "abrir": {"es": "Abrir el volumen cifrado de este USB", "en": "Open this USB stick's encrypted volume",
              "ru": "Открыть зашифрованный том этой флешки", "zh": "打开此 U 盘上的加密卷"},
    "crear_txt": {"es": "Guarda la identidad, los contactos y los mensajes entre un arranque y otro, cifrados con la frase del USB. "
                        "Si la olvidas no hay forma de recuperarlos. No es invisible: quien mire el USB verá que lleva un volumen cifrado. "
                        "No clones este USB: para tener un respaldo, usa la copia periódica de PrivChat en otro USB. "
                        "Esta es la frase del USB; la frase de PrivChat te la pedirá la app después.",
                  "en": "Keeps the identity, contacts and messages from one start to the next, encrypted with the USB passphrase. "
                        "If you forget it there is no way to get them back. It is not invisible: anyone who looks at the stick will see it holds an encrypted volume. "
                        "Do not clone this stick: for a backup, use PrivChat's periodic backup on another USB stick. "
                        "This is the USB passphrase; the app will ask for the PrivChat passphrase afterwards.",
                  "ru": "Сохраняет личность, контакты и сообщения между запусками, зашифрованные фразой флешки. "
                        "Если вы её забудете, восстановить их будет невозможно. Том не невидим: любой, кто осмотрит флешку, увидит зашифрованный том. "
                        "Не клонируйте эту флешку: для резервной копии используйте периодическое копирование PrivChat на другую флешку. "
                        "Это фраза флешки; фразу PrivChat приложение спросит потом.",
                  "zh": "在每次启动之间保存身份、联系人和消息，并用 U 盘口令加密。"
                        "如果忘记口令，将无法找回。它并非不可见：查看 U 盘的人会看到其中有一个加密卷。"
                        "不要克隆此 U 盘：如需备份，请使用 PrivChat 的定期备份，存到另一个 U 盘。"
                        "这是 U 盘口令；PrivChat 口令稍后由应用询问。"},
    "abrir_txt": {"es": "Escribe la frase del USB (no la de PrivChat).", "en": "Type the USB passphrase (not the PrivChat one).",
                  "ru": "Введите фразу флешки (не фразу PrivChat).", "zh": "输入 U 盘口令（不是 PrivChat 口令）。"},
    "frase_usb": {"es": "Frase del USB", "en": "USB passphrase", "ru": "Фраза флешки", "zh": "U 盘口令"},
    "repetir": {"es": "Repítela", "en": "Repeat it", "ru": "Повторите её", "zh": "再输入一次"},
    "proponer": {"es": "Proponme una", "en": "Suggest one", "ru": "Предложить", "zh": "给我一个"},
    "ver": {"es": "Ver lo tecleado", "en": "Show what I type", "ru": "Показать ввод", "zh": "显示输入内容"},
    "teclado_activo": {"es": "Teclado activo: %s", "en": "Active keyboard: %s", "ru": "Активная раскладка: %s", "zh": "当前键盘：%s"},
    "wifi": {"es": "Guardar también las redes wifi", "en": "Also keep wifi networks",
             "ru": "Сохранять и сети Wi-Fi", "zh": "同时保存 Wi-Fi 网络"},
    "desbloquear": {"es": "Desbloquear", "en": "Unlock", "ru": "Разблокировать", "zh": "解锁"},
    "abierto": {"es": "Volumen abierto.", "en": "Volume open.", "ru": "Том открыт.", "zh": "卷已打开。"},
    "creando": {"es": "Creando el volumen cifrado… tarda un poco.", "en": "Creating the encrypted volume… it takes a while.",
                "ru": "Создаю зашифрованный том… это займёт немного времени.", "zh": "正在创建加密卷……需要一点时间。"},
    "abriendo": {"es": "Abriendo el volumen…", "en": "Opening the volume…", "ru": "Открываю том…", "zh": "正在打开卷……"},
    "err_frase": {"es": "Esa no es la frase del USB. No se ha abierto nada.", "en": "That is not the USB passphrase. Nothing was opened.",
                  "ru": "Это не фраза флешки. Ничего не открыто.", "zh": "这不是 U 盘口令。没有打开任何内容。"},
    "err_corta": {"es": "La frase del USB tiene que tener al menos %d caracteres.", "en": "The USB passphrase must be at least %d characters long.",
                  "ru": "Фраза флешки должна быть не короче %d символов.", "zh": "U 盘口令至少需要 %d 个字符。"},
    "err_distinta": {"es": "Las dos frases no coinciden.", "en": "The two passphrases do not match.",
                     "ru": "Фразы не совпадают.", "zh": "两次输入的口令不一致。"},
    "err_mas_nuevo": {"es": "Este volumen se usó con una versión más nueva (%s). Actualiza este USB.",
                      "en": "This volume was used with a newer version (%s). Update this USB stick.",
                      "ru": "Этот том использовался с более новой версией (%s). Обновите эту флешку.",
                      "zh": "此卷曾被更新的版本（%s）使用过。请更新此 U 盘。"},
    "err_otro": {"es": "No se pudo: %s", "en": "It failed: %s", "ru": "Не удалось: %s", "zh": "失败：%s"},
    "sin_sitio": {"es": "No queda sitio en este USB", "en": "No space left on this USB stick",
                  "ru": "На этой флешке нет места", "zh": "此 U 盘没有剩余空间"},
    "opciones": {"es": "Opciones", "en": "Options", "ru": "Параметры", "zh": "选项"},
    "mac": {"es": "MAC aleatoria (recomendado)", "en": "Random MAC address (recommended)",
            "ru": "Случайный MAC-адрес (рекомендуется)", "zh": "随机 MAC 地址（推荐）"},
    "software": {"es": "Gráficos por software (si la pantalla falla)", "en": "Software graphics (if the screen misbehaves)",
                 "ru": "Программная графика (если экран сбоит)", "zh": "软件图形（屏幕异常时）"},
    "bloquea": {"es": "Esta red bloquea Tor", "en": "This network blocks Tor",
                "ru": "Эта сеть блокирует Tor", "zh": "此网络屏蔽 Tor"},
    "bloquea_txt": {"es": "Permite a PrivChat consultar nombres (DNS) en esta sesión para usar los puentes webtunnel, snowflake y meek, y «Buscar más puentes». La red local verá esas consultas, entre ellas la de bridges.torproject.org si pulsas ese botón.",
                    "en": "Lets PrivChat look up names (DNS) in this session to use webtunnel, snowflake and meek bridges, and «Find more bridges». The local network will see those lookups, including bridges.torproject.org if you press that button.",
                    "ru": "Разрешает PrivChat в этом сеансе запрашивать имена (DNS), чтобы использовать мосты webtunnel, snowflake и meek и «Найти ещё мосты». Локальная сеть увидит эти запросы, в том числе bridges.torproject.org, если вы нажмёте эту кнопку.",
                    "zh": "允许 PrivChat 在本次会话中查询域名（DNS），以使用 webtunnel、snowflake 和 meek 网桥以及“查找更多网桥”。本地网络会看到这些查询，如果你按下该按钮，其中包括 bridges.torproject.org。"},
    "act": {"es": "Actualizar este USB", "en": "Update this USB stick", "ru": "Обновить эту флешку", "zh": "更新此 U 盘"},
    "act_txt": {"es": "Pon en otro USB la imagen nueva, SHA256SUMS y SHA256SUMS.asc, tal como se bajan de la web. Antes de tocar nada se comprueba la firma; el volumen no se toca. La versión en uso queda en el menú de arranque como «versión anterior».",
                "en": "Put the new image, SHA256SUMS and SHA256SUMS.asc on another USB stick, as downloaded from the website. The signature is checked before anything is touched; the volume is never touched. The version in use stays in the boot menu as «previous version».",
                "ru": "Положите на другую флешку новый образ, SHA256SUMS и SHA256SUMS.asc в том виде, в каком они скачаны с сайта. Подпись проверяется до любых изменений; том не затрагивается. Текущая версия останется в меню загрузки как «предыдущая версия».",
                "zh": "把从网站下载的新映像、SHA256SUMS 和 SHA256SUMS.asc 原样放到另一个 U 盘上。改动任何东西之前会先检查签名；加密卷不会被改动。当前版本会作为“上一版本”留在启动菜单中。"},
    "act_buscar": {"es": "Buscar la versión nueva en otro USB", "en": "Look for the new version on another USB stick",
                   "ru": "Найти новую версию на другой флешке", "zh": "在另一个 U 盘上查找新版本"},
    "act_comprobando": {"es": "Comprobando la firma y la imagen…", "en": "Checking the signature and the image…",
                        "ru": "Проверка подписи и образа…", "zh": "正在检查签名和映像…"},
    "act_lista": {"es": "Versión %s, firmada y completa. En uso: %s.", "en": "Version %s, signed and complete. In use: %s.",
                  "ru": "Версия %s, подписана и цела. Сейчас: %s.", "zh": "版本 %s，签名有效且完整。当前：%s。"},
    "act_instalar": {"es": "Instalar", "en": "Install", "ru": "Установить", "zh": "安装"},
    "act_copiando": {"es": "Copiando al USB… No lo saques.", "en": "Copying to the USB stick… Do not remove it.",
                     "ru": "Копирование на флешку… Не извлекайте её.", "zh": "正在复制到 U 盘…请勿拔出。"},
    "act_hecho": {"es": "Listo. La versión %s arrancará la próxima vez.", "en": "Done. Version %s will start next time.",
                  "ru": "Готово. Версия %s запустится в следующий раз.", "zh": "完成。下次启动时将运行版本 %s。"},
    "act_reiniciar": {"es": "Reiniciar", "en": "Restart", "ru": "Перезагрузить", "zh": "重新启动"},
    "act_sin_medio": {"es": "No encuentro otro USB. Ponlo y vuelve a pulsar.", "en": "No other USB stick found. Plug it in and press again.",
                      "ru": "Другая флешка не найдена. Вставьте её и нажмите снова.", "zh": "未找到其他 U 盘。请插入后再按一次。"},
    "act_sin_imagen": {"es": "En ningún USB están juntos la imagen, SHA256SUMS y SHA256SUMS.asc.",
                       "en": "No USB stick has the image, SHA256SUMS and SHA256SUMS.asc together.",
                       "ru": "Ни на одной флешке нет вместе образа, SHA256SUMS и SHA256SUMS.asc.",
                       "zh": "没有任何 U 盘同时包含映像、SHA256SUMS 和 SHA256SUMS.asc。"},
    "act_firma": {"es": "La firma no es válida. No se ha instalado nada.", "en": "The signature is not valid. Nothing was installed.",
                  "ru": "Подпись недействительна. Ничего не установлено.", "zh": "签名无效。未安装任何内容。"},
    "act_suma": {"es": "La imagen no coincide con SHA256SUMS. No se ha instalado nada.",
                 "en": "The image does not match SHA256SUMS. Nothing was installed.",
                 "ru": "Образ не совпадает с SHA256SUMS. Ничего не установлено.", "zh": "映像与 SHA256SUMS 不符。未安装任何内容。"},
    "act_version": {"es": "Esa versión (%s) no es más nueva que la que usas. No se ha instalado nada.",
                    "en": "That version (%s) is not newer than the one in use. Nothing was installed.",
                    "ru": "Эта версия (%s) не новее текущей. Ничего не установлено.", "zh": "该版本（%s）并不比当前版本新。未安装任何内容。"},
    "act_sitio": {"es": "No cabe en este USB. No se ha instalado nada.", "en": "It does not fit on this USB stick. Nothing was installed.",
                  "ru": "Не помещается на эту флешку. Ничего не установлено.", "zh": "此 U 盘空间不足。未安装任何内容。"},
    "act_reparar": {"es": "El USB tiene un error de escritura de una copia que se cortó. Reinicia: al arrancar se repara. Luego vuelve a intentarlo; la versión en uso sigue igual.",
                    "en": "The USB stick has a write error from a copy that was interrupted. Restart: it is repaired at startup. Then try again; the version in use has not changed.",
                    "ru": "На флешке ошибка записи от прерванного копирования. Перезагрузитесь: при запуске она исправится. Затем попробуйте снова; текущая версия не изменилась.",
                    "zh": "U 盘上有一次中断的复制留下的写入错误。请重新启动：启动时会自动修复。然后再试一次；当前版本没有改变。"},
    # P8: lo que la app bajó por Tor al volumen
    "desc_comprobando": {"es": "PrivChat descargó una versión nueva. Comprobando la firma y la imagen…",
                         "en": "PrivChat downloaded a new version. Checking the signature and the image…",
                         "ru": "PrivChat скачал новую версию. Проверка подписи и образа…",
                         "zh": "PrivChat 已下载新版本。正在检查签名和映像…"},
    "desc_preguntar": {"es": "PrivChat descargó la versión %s, firmada y completa. En uso: %s. ¿Instalarla ahora? Tarda unos minutos; el volumen no se toca y la versión en uso queda en el menú de arranque como «versión anterior».",
                       "en": "PrivChat downloaded version %s, signed and complete. In use: %s. Install it now? It takes a few minutes; the volume is not touched and the version in use stays in the boot menu as «previous version».",
                       "ru": "PrivChat скачал версию %s, подписанную и целую. Сейчас: %s. Установить её сейчас? Это займёт несколько минут; том не затрагивается, а текущая версия останется в меню загрузки как «предыдущая версия».",
                       "zh": "PrivChat 已下载版本 %s，签名有效且完整。当前：%s。现在安装吗？需要几分钟；加密卷不会被改动，当前版本会作为“上一版本”留在启动菜单中。"},
    "desc_luego": {"es": "Ahora no", "en": "Not now", "ru": "Не сейчас", "zh": "暂不"},
    "desc_mala": {"es": "Lo que PrivChat descargó no pasa la comprobación y se ha borrado. No se ha instalado nada.",
                  "en": "What PrivChat downloaded does not pass the check and has been deleted. Nothing was installed.",
                  "ru": "Скачанное PrivChat не прошло проверку и удалено. Ничего не установлено.",
                  "zh": "PrivChat 下载的内容未通过检查，已被删除。未安装任何内容。"},
    "clon": {"es": "Crear otro PrivChat Live", "en": "Make another PrivChat Live", "ru": "Создать ещё один PrivChat Live",
             "zh": "制作另一个 PrivChat Live"},
    "clon_txt": {"es": "Copia el sistema de este USB a otro, que queda listo para arrancar. Se borra todo lo que tenga ese otro USB. El volumen cifrado no se copia: el USB nuevo empieza sin identidad.",
                 "en": "Copies the system on this USB stick to another one, ready to boot. Everything on that other stick is erased. The encrypted volume is not copied: the new stick starts with no identity.",
                 "ru": "Копирует систему с этой флешки на другую, готовую к загрузке. Всё, что было на другой флешке, стирается. Зашифрованный том не копируется: новая флешка начинает без личности.",
                 "zh": "把此 U 盘上的系统复制到另一个 U 盘，使其可以直接启动。另一个 U 盘上的所有内容都会被清除。加密卷不会被复制：新的 U 盘没有身份，需要重新开始。"},
    "clon_buscar": {"es": "Buscar USB", "en": "Look for USB sticks", "ru": "Найти флешки", "zh": "查找 U 盘"},
    "clon_crear": {"es": "Crear en ese USB", "en": "Make it on that stick", "ru": "Создать на этой флешке", "zh": "在该 U 盘上制作"},
    "clon_ninguno": {"es": "No hay otro USB donde quepa. Pon uno de 8 GB o más y vuelve a pulsar.",
                     "en": "There is no other USB stick it fits on. Plug in one of 8 GB or more and press again.",
                     "ru": "Нет другой флешки, на которую он поместится. Вставьте флешку на 8 ГБ или больше и нажмите снова.",
                     "zh": "没有可容纳它的其他 U 盘。请插入 8 GB 或更大的 U 盘后再按一次。"},
    "clon_confirmar": {"es": "Se borrará todo lo que hay en %s. ¿Seguir?", "en": "Everything on %s will be erased. Continue?",
                       "ru": "Всё содержимое %s будет стёрто. Продолжить?", "zh": "%s 上的所有内容都将被清除。要继续吗？"},
    "clon_borrar": {"es": "Borrar y crear", "en": "Erase and make", "ru": "Стереть и создать", "zh": "清除并制作"},
    "cancelar": {"es": "Cancelar", "en": "Cancel", "ru": "Отмена", "zh": "取消"},
    "clon_copiando": {"es": "Copiando… No saques ninguno de los dos USB.", "en": "Copying… Do not remove either USB stick.",
                      "ru": "Копирование… Не извлекайте ни одну из флешек.", "zh": "正在复制……请不要拔出任何一个 U 盘。"},
    "clon_hecho": {"es": "Listo. Ya puedes sacar el USB nuevo y arrancar con él.", "en": "Done. You can remove the new stick and boot from it.",
                   "ru": "Готово. Можно извлечь новую флешку и загрузиться с неё.", "zh": "完成。现在可以拔出新的 U 盘并用它启动。"},
    "clon_verificar": {"es": "Lo copiado no se lee igual. Prueba con otro USB.", "en": "The copy does not read back the same. Try another USB stick.",
                       "ru": "Скопированное читается иначе. Попробуйте другую флешку.", "zh": "复制的内容读回时不一致。请换一个 U 盘试试。"},
    "clon_montado": {"es": "Ese USB está en uso. Sácalo, vuelve a ponerlo y pulsa «Buscar USB».",
                     "en": "That stick is in use. Remove it, plug it in again and press «Look for USB sticks».",
                     "ru": "Эта флешка используется. Извлеките её, вставьте снова и нажмите «Найти флешки».",
                     "zh": "该 U 盘正在使用中。请拔出后重新插入，再按“查找 U 盘”。"},
    "empezar": {"es": "Empezar", "en": "Start", "ru": "Начать", "zh": "开始"},
    "apagar": {"es": "Apagar", "en": "Shut down", "ru": "Выключить", "zh": "关机"},
    "error_hora": {"es": "No se pudo poner esa hora.", "en": "Could not set that time.",
                   "ru": "Не удалось установить это время.", "zh": "无法设置该时间。"},
}


def leer_cmdline():
    try:
        with open("/proc/cmdline") as f:
            return f.read().split()
    except OSError:
        return []


VIEJA_DIAS = 92  # unos tres meses (§10.2)


def fecha_imagen():
    try:
        with open(os.path.join(ETC, "fecha-construccion")) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return 0


def estado_wifi():
    """'hay', 'apagada' (interruptor o tecla del ordenador) o 'no' (ninguna tarjeta)."""
    hay = False
    try:
        for n in os.listdir("/sys/class/net"):
            if os.path.exists("/sys/class/net/%s/wireless" % n) or os.path.exists("/sys/class/net/%s/phy80211" % n):
                hay = True
    except OSError:
        return "hay"  # sin poder mirar no se afirma nada
    if not hay:
        return "no"
    duros = []
    try:
        for r in os.listdir("/sys/class/rfkill"):
            base = "/sys/class/rfkill/" + r
            with open(base + "/type") as f:
                if f.read().strip() != "wlan":
                    continue
            with open(base + "/hard") as f:
                duros.append(f.read().strip() == "1")
    except OSError:
        return "hay"
    return "apagada" if duros and all(duros) else "hay"


def zonas():
    lista = []
    try:
        with open("/usr/share/zoneinfo/tzdata.zi") as f:
            for linea in f:
                p = linea.split()
                if len(p) >= 2 and p[0] == "Z":
                    lista.append(p[1])
                elif len(p) >= 3 and p[0] == "L":
                    lista.append(p[2])
    except OSError:
        pass
    lista = sorted({z for z in lista if "/" in z and not z.startswith(("Etc/", "SystemV/", "posix/", "right/"))})
    return ["UTC"] + lista


def mostrar_todo(w):
    """show_all() no hace nada en un widget con no_show_all: se quita un momento."""
    w.set_no_show_all(False)
    w.show_all()
    w.set_no_show_all(True)


def escribir(ruta, texto):
    tmp = ruta + ".tmp"
    with open(tmp, "w") as f:
        f.write(texto)
    os.replace(tmp, ruta)


class Bienvenida(Gtk.Window):
    def __init__(self, auto=None):
        super().__init__(title="PrivChat Live")
        self.idioma = "es"
        self.cmd = leer_cmdline()
        # H15-01: lo que sobra en la línea del núcleo. En la imagen de depuración no se mira:
        # se arranca a propósito con parámetros de prueba.
        self.arranque_raro = [] if os.path.exists(os.path.join(ETC, "depuracion")) else arranque.raros(self.cmd)
        self.ajuste_hora = None  # datetime local elegido, o None si no se toca
        self.ocupado = False
        self.error_vol = None  # (clave, detalle) del ultimo fallo del volumen
        self.wifi = "hay"        # estado_wifi(); se mira cada pocos segundos
        self.wifi_vueltas = 0
        self.desc_ofrecida = False  # lo descargado por la app se ofrece una vez
        self.desc_origen = False    # lo que se instala viene de la descarga de la app
        self.forzar_wifi = next((p.split("=", 1)[1] for p in self.cmd if p.startswith("privchat.wifi_prueba=")), None)
        try:
            self.modo_vol, self.disco = volumen.estado()
        except Exception:  # noqa: BLE001 - la bienvenida nunca se cae por esto
            self.modo_vol, self.disco = "sin_disco", None
        self.auto_modo = bool(auto)
        self.connect("destroy", Gtk.main_quit)
        self.set_default_size(900, 700)
        self.construir()
        self.cambiar_idioma("es")
        # «Las demas veces: pide la frase. Debajo, seguir sin guardar nada» (§7.4)
        if self.modo_vol == "abrir" and not self.arranque_raro:
            self.r_volumen.set_active(True)
            GLib.idle_add(self.e_frase.grab_focus)
        if self.arranque_raro:
            # Con el arranque tocado no se pide la frase: solo cabe la sesión que no guarda nada, o apagar.
            self.r_amnesica.set_active(True)
            self.r_volumen.set_sensitive(False)
        if auto:
            GLib.idle_add(self.auto, auto)

    # ---- interfaz
    def t(self, clave):
        return T[clave].get(self.idioma, T[clave]["en"])

    def construir(self):
        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        caja.set_border_width(32)
        scroll = Gtk.ScrolledWindow()
        scroll.add(caja)
        self.scroll = scroll
        # los botones quedan fijos debajo: en 1024x768, con el volumen
        # desplegado, se salian de la pantalla (medido el 07-12)
        exterior = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        exterior.pack_start(scroll, True, True, 0)
        self.add(exterior)

        self.l_titulo = Gtk.Label(xalign=0)
        caja.pack_start(self.l_titulo, False, False, 0)
        self.l_arranque = Gtk.Label(xalign=0)
        self.l_arranque.set_line_wrap(True)
        self.l_arranque.set_no_show_all(True)
        caja.pack_start(self.l_arranque, False, False, 0)
        # L47: no hay tarjeta wifi, o está apagada con la tecla
        self.l_wifi = Gtk.Label(xalign=0)
        self.l_wifi.set_line_wrap(True)
        self.l_wifi.set_no_show_all(True)
        caja.pack_start(self.l_wifi, False, False, 0)

        # idioma
        self.l_idioma = self.seccion(caja)
        fila = Gtk.Box(spacing=8)
        self.botones_idioma = []
        grupo = None
        for cod, nombre, *_ in IDIOMAS:
            b = Gtk.RadioButton.new_with_label_from_widget(grupo, nombre)
            grupo = grupo or b
            b.connect("toggled", self.al_elegir_idioma, cod)
            fila.pack_start(b, False, False, 0)
            self.botones_idioma.append((cod, b))
        caja.pack_start(fila, False, False, 0)

        # teclado
        self.l_teclado = self.seccion(caja)
        fila = Gtk.Box(spacing=8)
        self.c_teclado = Gtk.ComboBoxText()
        for cod, var, nombre in TECLADOS:
            self.c_teclado.append(cod + ":" + var, nombre)
        self.c_teclado.connect("changed", self.al_elegir_teclado)
        fila.pack_start(self.c_teclado, False, False, 0)
        self.e_prueba = Gtk.Entry()
        self.e_prueba.set_width_chars(30)
        fila.pack_start(self.e_prueba, True, True, 0)
        caja.pack_start(fila, False, False, 0)

        # hora
        self.l_hora = self.seccion(caja)
        self.l_pila = Gtk.Label(xalign=0)
        self.l_pila.set_line_wrap(True)
        self.l_pila.set_no_show_all(True)
        caja.pack_start(self.l_pila, False, False, 0)
        self.l_vieja = Gtk.Label(xalign=0)
        self.l_vieja.set_line_wrap(True)
        self.l_vieja.set_no_show_all(True)
        caja.pack_start(self.l_vieja, False, False, 0)
        self.l_hora_txt = Gtk.Label(xalign=0)
        self.l_hora_txt.set_line_wrap(True)
        caja.pack_start(self.l_hora_txt, False, False, 0)
        self.l_reloj = Gtk.Label(xalign=0)
        caja.pack_start(self.l_reloj, False, False, 0)
        fila = Gtk.Box(spacing=8)
        self.l_zona = Gtk.Label()
        fila.pack_start(self.l_zona, False, False, 0)
        self.c_zona = Gtk.ComboBoxText.new_with_entry()
        self.lista_zonas = zonas()
        for z in self.lista_zonas:
            self.c_zona.append(z, z)
        compl = Gtk.EntryCompletion()
        modelo = Gtk.ListStore(str)
        for z in self.lista_zonas:
            modelo.append([z])
        compl.set_model(modelo)
        compl.set_text_column(0)
        compl.set_match_func(lambda c, k, it, _: k.lower() in modelo[it][0].lower(), None)
        self.c_zona.get_child().set_completion(compl)
        self.c_zona.connect("changed", lambda *_: self.pintar_reloj())
        fila.pack_start(self.c_zona, False, False, 0)
        self.b_corregir = Gtk.ToggleButton()
        self.b_corregir.connect("toggled", self.al_corregir)
        fila.pack_start(self.b_corregir, False, False, 0)
        caja.pack_start(fila, False, False, 0)

        self.fila_corregir = Gtk.Box(spacing=8)
        self.l_fecha = Gtk.Label()
        self.fila_corregir.pack_start(self.l_fecha, False, False, 0)
        ahora = datetime.datetime.now()
        self.s_dia = self.giro(1, 31, ahora.day)
        self.s_mes = self.giro(1, 12, ahora.month)
        self.s_anio = self.giro(2024, 2100, max(ahora.year, 2024))
        self.s_h = self.giro(0, 23, ahora.hour)
        self.s_m = self.giro(0, 59, ahora.minute)
        for w in (self.s_dia, Gtk.Label(label="/"), self.s_mes, Gtk.Label(label="/"), self.s_anio,
                  Gtk.Label(label="   "), self.s_h, Gtk.Label(label=":"), self.s_m):
            self.fila_corregir.pack_start(w, False, False, 0)
        self.fila_corregir.set_no_show_all(True)
        caja.pack_start(self.fila_corregir, False, False, 0)

        # guardar o no
        self.l_guardar = self.seccion(caja)
        self.r_amnesica = Gtk.RadioButton()
        self.r_amnesica.set_active(True)
        caja.pack_start(self.r_amnesica, False, False, 0)
        self.l_amnesica = Gtk.Label(xalign=0)
        self.l_amnesica.set_line_wrap(True)
        self.l_amnesica.set_margin_start(28)
        caja.pack_start(self.l_amnesica, False, False, 0)
        self.r_volumen = Gtk.RadioButton.new_from_widget(self.r_amnesica)
        self.r_volumen.set_sensitive(self.modo_vol in ("crear", "abrir"))
        self.r_volumen.connect("toggled", lambda *_: self.pintar_volumen())
        caja.pack_start(self.r_volumen, False, False, 0)

        # el volumen: frase (dos veces al crearlo), ver lo tecleado, teclado activo
        self.caja_vol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.caja_vol.set_margin_start(28)
        self.l_vol_txt = Gtk.Label(xalign=0)
        self.l_vol_txt.set_line_wrap(True)
        self.caja_vol.pack_start(self.l_vol_txt, False, False, 0)
        rejilla = Gtk.Grid(column_spacing=8, row_spacing=6)
        self.l_frase = Gtk.Label(xalign=0)
        self.e_frase = Gtk.Entry(visibility=False, width_chars=48)
        self.e_frase.connect("activate", lambda *_: self.al_desbloquear() if self.modo_vol == "abrir" else None)
        self.l_repetir = Gtk.Label(xalign=0)
        self.e_repetir = Gtk.Entry(visibility=False, width_chars=48)
        rejilla.attach(self.l_frase, 0, 0, 1, 1)
        rejilla.attach(self.e_frase, 1, 0, 1, 1)
        rejilla.attach(self.l_repetir, 0, 1, 1, 1)
        rejilla.attach(self.e_repetir, 1, 1, 1, 1)
        self.caja_vol.pack_start(rejilla, False, False, 0)
        fila = Gtk.Box(spacing=12)
        self.b_proponer = Gtk.Button()
        self.b_proponer.connect("clicked", lambda *_: self.al_proponer())
        fila.pack_start(self.b_proponer, False, False, 0)
        self.k_ver = Gtk.CheckButton()
        self.k_ver.connect("toggled", lambda b: (self.e_frase.set_visibility(b.get_active()),
                                                 self.e_repetir.set_visibility(b.get_active())))
        fila.pack_start(self.k_ver, False, False, 0)
        self.l_teclado_activo = Gtk.Label(xalign=0)
        fila.pack_start(self.l_teclado_activo, False, False, 0)
        self.b_desbloquear = Gtk.Button()
        self.b_desbloquear.connect("clicked", lambda *_: self.al_desbloquear())
        fila.pack_end(self.b_desbloquear, False, False, 0)
        self.caja_vol.pack_start(fila, False, False, 0)
        self.k_wifi = Gtk.CheckButton()
        self.caja_vol.pack_start(self.k_wifi, False, False, 0)
        self.l_vol_estado = Gtk.Label(xalign=0)
        self.l_vol_estado.set_line_wrap(True)
        self.caja_vol.pack_start(self.l_vol_estado, False, False, 0)
        self.caja_vol.set_no_show_all(True)
        caja.pack_start(self.caja_vol, False, False, 0)

        # opciones plegadas
        self.exp = Gtk.Expander()
        cj = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        cj.set_margin_start(16)
        self.k_mac = Gtk.CheckButton()
        self.k_mac.set_active(True)
        self.k_soft = Gtk.CheckButton()
        self.k_soft.set_active("privchat.graficos=software" in self.cmd)
        self.k_bloquea = Gtk.CheckButton()
        self.l_bloquea = Gtk.Label(xalign=0)
        self.l_bloquea.set_line_wrap(True)
        self.l_bloquea.set_margin_start(28)
        for w in (self.k_mac, self.k_soft, self.k_bloquea, self.l_bloquea):
            cj.pack_start(w, False, False, 0)
        # actualizar este USB (§10.1)
        cj.pack_start(Gtk.Separator(), False, False, 6)
        self.l_act = Gtk.Label(xalign=0)
        self.l_act_txt = Gtk.Label(xalign=0)
        self.l_act_txt.set_line_wrap(True)
        fila_act = Gtk.Box(spacing=8)
        self.b_act = Gtk.Button()
        self.b_act.connect("clicked", lambda *_: self.al_buscar_version())
        self.b_act_instalar = Gtk.Button()
        self.b_act_instalar.get_style_context().add_class("suggested-action")
        self.b_act_instalar.connect("clicked", lambda *_: self.al_instalar_version())
        self.b_act_instalar.set_no_show_all(True)
        self.b_act_reiniciar = Gtk.Button()
        self.b_act_reiniciar.connect("clicked", lambda *_: subprocess.run(["systemctl", "reboot"], check=False))
        self.b_act_reiniciar.set_no_show_all(True)
        for w in (self.b_act, self.b_act_instalar, self.b_act_reiniciar):
            fila_act.pack_start(w, False, False, 0)
        self.p_act = Gtk.ProgressBar()
        self.p_act.set_no_show_all(True)
        self.l_act_estado = Gtk.Label(xalign=0)
        self.l_act_estado.set_line_wrap(True)
        for w in (self.l_act, self.l_act_txt, fila_act, self.p_act, self.l_act_estado):
            cj.pack_start(w, False, False, 0)
        self.act_estado = None  # (clave del texto, argumentos)
        self.act_nueva = None
        try:
            self.act_disponible = actualizar.disponible()
        except Exception:  # noqa: BLE001
            self.act_disponible = False
        # crear otro PrivChat Live en otro USB (§7.2): solo el sistema, nunca el volumen
        cj.pack_start(Gtk.Separator(), False, False, 6)
        self.l_clon = Gtk.Label(xalign=0)
        self.l_clon_txt = Gtk.Label(xalign=0)
        self.l_clon_txt.set_line_wrap(True)
        fila_clon = Gtk.Box(spacing=8)
        self.b_clon_buscar = Gtk.Button()
        self.b_clon_buscar.connect("clicked", lambda *_: self.al_buscar_clon())
        self.c_clon = Gtk.ComboBoxText()
        self.c_clon.set_no_show_all(True)
        self.b_clon_crear = Gtk.Button()
        self.b_clon_crear.get_style_context().add_class("destructive-action")
        self.b_clon_crear.connect("clicked", lambda *_: self.al_crear_clon())
        self.b_clon_crear.set_no_show_all(True)
        for w in (self.b_clon_buscar, self.c_clon, self.b_clon_crear):
            fila_clon.pack_start(w, False, False, 0)
        self.p_clon = Gtk.ProgressBar()
        self.p_clon.set_no_show_all(True)
        self.l_clon_estado = Gtk.Label(xalign=0)
        self.l_clon_estado.set_line_wrap(True)
        for w in (self.l_clon, self.l_clon_txt, fila_clon, self.p_clon, self.l_clon_estado):
            cj.pack_start(w, False, False, 0)
        self.clon_estado = None
        self.clon_destinos = []
        try:
            self.clon_disponible = clonar.disponible()
        except Exception:  # noqa: BLE001
            self.clon_disponible = False
        self.exp.add(cj)
        caja.pack_start(self.exp, False, False, 0)

        # botones
        fila = Gtk.Box(spacing=12)
        self.b_apagar = Gtk.Button()
        self.b_apagar.connect("clicked", lambda *_: self.apagar())
        self.b_empezar = Gtk.Button()
        self.b_empezar.get_style_context().add_class("suggested-action")
        self.b_empezar.connect("clicked", lambda *_: self.empezar())
        fila.pack_end(self.b_empezar, False, False, 0)
        fila.pack_end(self.b_apagar, False, False, 0)
        fila.set_border_width(16)
        fila.set_margin_end(16)
        exterior.pack_end(fila, False, False, 0)
        exterior.pack_end(Gtk.Separator(), False, False, 0)

        GLib.timeout_add_seconds(1, self.pintar_reloj)
        GLib.timeout_add_seconds(2, self.mirar_wifi)

    def mirar_wifi(self):
        """Cada 2 s. Las tres primeras vueltas no dicen nada: el controlador
        puede estar todavía cargando su firmware."""
        self.wifi_vueltas += 1
        nuevo = estado_wifi()
        if self.forzar_wifi in ("no", "apagada") and os.path.exists(os.path.join(ETC, "depuracion")):
            nuevo = self.forzar_wifi
        if self.wifi_vueltas < 4:
            nuevo = "hay"
        if nuevo != self.wifi:
            self.wifi = nuevo
            self.pintar_wifi()
        return True

    def pintar_wifi(self):
        if self.wifi == "hay":
            self.l_wifi.hide()
            return
        texto = self.t("sin_wifi" if self.wifi == "no" else "wifi_apagada")
        self.l_wifi.set_markup("<span weight='bold' foreground='#8a5a00'>%s</span>" % GLib.markup_escape_text(texto))
        self.l_wifi.show()

    def seccion(self, caja):
        l = Gtk.Label(xalign=0)
        l.set_margin_top(10)
        caja.pack_start(l, False, False, 0)
        return l

    def giro(self, a, b, v):
        s = Gtk.SpinButton.new_with_range(a, b, 1)
        s.set_value(v)
        s.set_numeric(True)
        return s

    def cambiar_idioma(self, cod):
        self.idioma = cod
        _, _, _, teclado, zona = next(i for i in IDIOMAS if i[0] == cod)
        self.l_titulo.set_markup("<span size='xx-large' weight='bold'>%s</span>" % GLib.markup_escape_text(self.t("titulo")))
        if self.arranque_raro:
            self.l_arranque.set_markup("<span size='large' weight='bold' foreground='#b00020'>%s</span>"
                                       % GLib.markup_escape_text(self.t("arranque_raro") % " ".join(self.arranque_raro)[:300]))
            self.l_arranque.show()
        for l, k in ((self.l_idioma, "idioma"), (self.l_teclado, "teclado"), (self.l_hora, "hora"),
                     (self.l_guardar, "guardar")):
            l.set_markup("<b>%s</b>" % GLib.markup_escape_text(self.t(k)))
        self.e_prueba.set_placeholder_text(self.t("prueba"))
        self.l_hora_txt.set_text(self.t("hora_txt"))
        self.l_zona.set_text(self.t("zona"))
        self.b_corregir.set_label(self.t("corregir"))
        self.l_fecha.set_text(self.t("fecha"))
        self.l_pila.set_markup("<span size='large' weight='bold' foreground='#b00020'>%s</span>" % GLib.markup_escape_text(self.t("pila")))
        dia = datetime.datetime.fromtimestamp(fecha_imagen(), datetime.timezone.utc).strftime("%Y-%m-%d") if fecha_imagen() > 0 else "?"
        self.l_vieja.set_markup("<span weight='bold' foreground='#8a5a00'>%s</span>" % GLib.markup_escape_text(self.t("vieja") % dia))
        self.r_amnesica.set_label(self.t("amnesica"))
        self.l_amnesica.set_text(self.t("amnesica_txt"))
        if self.modo_vol == "crear":
            self.r_volumen.set_label(self.t("crear"))
        elif self.modo_vol == "abrir":
            self.r_volumen.set_label(self.t("abrir"))
        elif self.modo_vol == "sin_sitio":
            self.r_volumen.set_label("%s — %s" % (self.t("volumen"), self.t("sin_sitio")))
        else:
            self.r_volumen.set_label("%s — %s" % (self.t("volumen"), self.t("no_disponible")))
        self.l_vol_txt.set_text(self.t("crear_txt") if self.modo_vol == "crear" else self.t("abrir_txt"))
        self.l_frase.set_text(self.t("frase_usb"))
        self.l_repetir.set_text(self.t("repetir"))
        self.b_proponer.set_label(self.t("proponer"))
        self.k_ver.set_label(self.t("ver"))
        self.k_wifi.set_label(self.t("wifi"))
        self.b_desbloquear.set_label(self.t("desbloquear"))
        self.exp.set_label(self.t("opciones"))
        self.k_mac.set_label(self.t("mac"))
        self.k_soft.set_label(self.t("software"))
        self.k_bloquea.set_label(self.t("bloquea"))
        self.l_bloquea.set_text(self.t("bloquea_txt"))
        self.l_act.set_markup("<b>%s</b>" % GLib.markup_escape_text(self.t("act")))
        self.l_act_txt.set_text(self.t("act_txt"))
        self.b_act.set_label(self.t("act_buscar") if self.act_disponible
                             else "%s — %s" % (self.t("act_buscar"), self.t("no_disponible")))
        self.b_act.set_sensitive(self.act_disponible)
        self.b_act_instalar.set_label(self.t("act_instalar"))
        self.b_act_reiniciar.set_label(self.t("act_reiniciar"))
        self.pintar_actualizar()
        self.l_clon.set_markup("<b>%s</b>" % GLib.markup_escape_text(self.t("clon")))
        self.l_clon_txt.set_text(self.t("clon_txt"))
        self.b_clon_buscar.set_label(self.t("clon_buscar") if self.clon_disponible
                                     else "%s — %s" % (self.t("clon_buscar"), self.t("no_disponible")))
        self.b_clon_buscar.set_sensitive(self.clon_disponible)
        self.b_clon_crear.set_label(self.t("clon_crear"))
        self.pintar_clon()
        self.b_empezar.set_label(self.t("empezar"))
        self.b_apagar.set_label(self.t("apagar"))
        self.pintar_wifi()
        if not getattr(self, "ajustes_cargados", False):
            self.c_teclado.set_active_id(teclado + ":")
            self.c_zona.set_active_id(zona)
        self.pintar_reloj()
        self.pintar_volumen()

    def al_elegir_idioma(self, boton, cod):
        if boton.get_active():
            self.cambiar_idioma(cod)

    def teclado_elegido(self):
        tid = self.c_teclado.get_active_id() or "us:"
        return tid.split(":", 1)

    def al_elegir_teclado(self, *_):
        capa, var = self.teclado_elegido()
        subprocess.run(["setxkbmap", "-layout", capa] + (["-variant", var] if var else []), check=False)
        if hasattr(self, "l_teclado_activo"):
            self.pintar_volumen()

    # ---- actualizar este USB (§10.1)
    def pintar_actualizar(self):
        e = self.act_estado
        if not e:
            self.l_act_estado.set_text("")
            return
        clave, args = e
        texto = self.t(clave) % args if args else self.t(clave)
        if clave in ("act_firma", "act_suma", "act_version", "act_sitio", "act_reparar", "act_sin_medio", "act_sin_imagen",
                     "desc_mala", "err_otro"):
            self.l_act_estado.set_markup("<span foreground='#b00020'>%s</span>" % GLib.markup_escape_text(texto))
        else:
            self.l_act_estado.set_text(texto)

    def _act_avance(self, x):
        GLib.idle_add(self.p_act.set_fraction, max(0.0, min(1.0, x)))

    def _act_ocupado(self, si):
        self.ocupado = si
        self.b_act.set_sensitive(self.act_disponible and not si)
        self.b_empezar.set_sensitive(not si)
        self.b_apagar.set_sensitive(not si)
        self.b_act_instalar.set_sensitive(not si)
        self.b_clon_buscar.set_sensitive(self.clon_disponible and not si)
        self.b_clon_crear.set_sensitive(not si)
        if si:
            self.p_act.set_fraction(0)
            self.p_act.show()
        else:
            self.p_act.hide()

    def _act_poner(self, clave, args=None):
        self.act_estado = (clave, args)
        self.pintar_actualizar()

    def al_buscar_version(self):
        if self.ocupado:
            return
        self.desc_origen = False
        self.act_nueva = None
        self.b_act_instalar.hide()
        self._act_ocupado(True)
        self._act_poner("act_comprobando")

        def trabajo():
            resultado = ("act_sin_medio", None)
            try:
                for disp, _, _ in actualizar.medios():
                    try:
                        actualizar.montar_trae(disp)
                        img, sumas, firma = actualizar.buscar()
                    except actualizar.Fallo:
                        resultado = ("act_sin_imagen", None)
                        actualizar.terminar()
                        continue
                    actualizar.verificar(img, sumas, firma, self._act_avance)
                    nueva = actualizar.montar_nueva(img)
                    if not actualizar.mayor(nueva, actualizar.version_en_uso()):
                        actualizar.terminar()
                        resultado = ("act_version", nueva)
                        break
                    resultado = ("act_lista", (nueva, actualizar.version_en_uso()))
                    break
            except actualizar.Fallo as e:
                actualizar.terminar()
                resultado = ({"firma": "act_firma", "suma": "act_suma", "sitio": "act_sitio"}.get(e.clave, "err_otro"),
                             None if e.clave in ("firma", "suma", "sitio") else str(e))
            except Exception as e:  # noqa: BLE001 - que la bienvenida no se caiga
                actualizar.terminar()
                resultado = ("err_otro", str(e))
            GLib.idle_add(self._act_buscado, resultado)

        threading.Thread(target=trabajo, daemon=True).start()

    def _act_buscado(self, resultado):
        self._act_ocupado(False)
        self._act_poner(*resultado)
        if resultado[0] == "act_lista":
            self.act_nueva = resultado[1][0]
            self.b_act_instalar.show()
        return False

    def al_instalar_version(self):
        if self.ocupado or not self.act_nueva:
            return
        self._act_ocupado(True)
        self._act_poner("act_copiando")

        def trabajo():
            try:
                actualizar.instalar(self._act_avance)
                resultado = ("act_hecho", self.act_nueva)
            except actualizar.Fallo as e:
                resultado = {"sitio": ("act_sitio", None), "reparar": ("act_reparar", None)}.get(e.clave, ("err_otro", str(e)))
            except Exception as e:  # noqa: BLE001
                resultado = ("err_otro", str(e))
            finally:
                actualizar.terminar()
            if self.desc_origen and resultado[0] == "act_hecho":
                actualizar.borrar_descargada()
            GLib.idle_add(self._act_instalado, resultado)

        threading.Thread(target=trabajo, daemon=True).start()

    def _act_instalado(self, resultado):
        self._act_ocupado(False)
        self.b_act_instalar.hide()
        self._act_poner(*resultado)
        if resultado[0] == "act_hecho":
            self.b_act.set_sensitive(False)
            self.b_act_reiniciar.show()
            if "privchat.actualizar=si" in self.cmd and os.path.exists(os.path.join(ETC, "depuracion")):
                subprocess.run(["systemctl", "reboot"], check=False)
            elif self.desc_origen:
                # vino de la descarga de la app: nadie está mirando las opciones
                d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.INFO,
                                      buttons=Gtk.ButtonsType.NONE, text=self.t("act_hecho") % self.act_nueva)
                d.add_button(self.t("desc_luego"), Gtk.ResponseType.CANCEL)
                b = d.add_button(self.t("act_reiniciar"), Gtk.ResponseType.OK)
                b.get_style_context().add_class("suggested-action")
                d.set_default_response(Gtk.ResponseType.OK)
                r = d.run()
                d.destroy()
                if r == Gtk.ResponseType.OK:
                    subprocess.run(["systemctl", "reboot"], check=False)
        return False

    # ---- lo que la app descargó por Tor al volumen (P8)
    def comprobar_descargada(self, despues):
        """Con el volumen recién abierto: comprueba firma, suma y versión de lo
        descargado y, si vale, pregunta. Lo que no vale se borra y se dice."""
        self.desc_ofrecida = True
        self.act_nueva = None
        self.b_act_instalar.hide()
        self.exp.set_expanded(True)
        self._act_ocupado(True)
        self._act_poner("desc_comprobando")

        def trabajo():
            try:
                hay = actualizar.descargada()
                if not hay:
                    resultado = (None, None)
                else:
                    img, sumas, firma = hay
                    actualizar.verificar(img, sumas, firma, self._act_avance)
                    nueva = actualizar.montar_nueva(img)
                    if actualizar.mayor(nueva, actualizar.version_en_uso()):
                        resultado = ("act_lista", (nueva, actualizar.version_en_uso()))
                    else:
                        # ya instalada (o más vieja): sobra, y no es un error
                        actualizar.terminar()
                        actualizar.borrar_descargada()
                        resultado = (None, None)
            except actualizar.Fallo as e:
                actualizar.terminar()
                if e.clave in ("firma", "suma"):
                    actualizar.borrar_descargada()
                    resultado = ("desc_mala", None)
                else:
                    resultado = ("err_otro", str(e))
            except Exception as e:  # noqa: BLE001 - que la bienvenida no se caiga
                actualizar.terminar()
                resultado = ("err_otro", str(e))
            GLib.idle_add(self._desc_comprobada, resultado, despues)

        threading.Thread(target=trabajo, daemon=True).start()

    def _desc_comprobada(self, resultado, despues):
        self._act_ocupado(False)
        self.pintar_volumen()
        clave, args = resultado
        if clave is None:
            self.act_estado = None
            self.pintar_actualizar()
            if despues:
                despues()
            return False
        self._act_poner(clave, args)
        if clave != "act_lista":
            # El error se dice en un cuadro (el texto está al final de las
            # opciones, fuera de la vista); «Empezar» sigue como siempre.
            GLib.timeout_add(200, self._al_fondo)
            if not self.auto_modo:
                texto = self.t(clave) % args if args else self.t(clave)
                d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                                      buttons=Gtk.ButtonsType.OK, text=texto)
                d.run()
                d.destroy()
            return False
        self.act_nueva = args[0]
        self.desc_origen = True
        auto = "privchat.actualizar=si" in self.cmd and os.path.exists(os.path.join(ETC, "depuracion"))
        if self.auto_modo and not auto:
            # pruebas automáticas sin pedir la instalación: como «Ahora no»
            self._desc_luego(despues)
            return False
        if not auto:
            d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                  buttons=Gtk.ButtonsType.NONE, text=self.t("desc_preguntar") % args)
            d.add_button(self.t("desc_luego"), Gtk.ResponseType.CANCEL)
            b = d.add_button(self.t("act_instalar"), Gtk.ResponseType.OK)
            b.get_style_context().add_class("suggested-action")
            d.set_default_response(Gtk.ResponseType.OK)
            r = d.run()
            d.destroy()
            if r != Gtk.ResponseType.OK:
                self._desc_luego(despues)
                return False
        self.al_instalar_version()
        # que se vea el avance: está al final de las opciones
        GLib.timeout_add(200, self._al_fondo)
        return False

    def _desc_luego(self, despues):
        """«Ahora no»: lo descargado se queda en el volumen y se vuelve a
        ofrecer en el próximo arranque. La ISO no se deja montada."""
        actualizar.terminar()
        self.act_nueva = None
        self.desc_origen = False
        self.act_estado = None
        self.pintar_actualizar()
        if despues:
            despues()

    def _al_fondo(self):
        adj = self.scroll.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())
        return False

    # ---- crear otro PrivChat Live (§7.2)
    def pintar_clon(self):
        e = self.clon_estado
        if not e:
            self.l_clon_estado.set_text("")
            return
        clave, args = e
        texto = self.t(clave) % args if args else self.t(clave)
        if clave in ("clon_ninguno", "clon_verificar", "clon_montado", "err_otro"):
            self.l_clon_estado.set_markup("<span foreground='#b00020'>%s</span>" % GLib.markup_escape_text(texto))
        else:
            self.l_clon_estado.set_text(texto)

    def _clon_poner(self, clave, args=None):
        self.clon_estado = (clave, args)
        self.pintar_clon()

    def _clon_avance(self, x):
        GLib.idle_add(self.p_clon.set_fraction, max(0.0, min(1.0, x)))

    def _clon_ocupado(self, si):
        self.ocupado = si
        self.b_clon_buscar.set_sensitive(self.clon_disponible and not si)
        self.b_clon_crear.set_sensitive(not si)
        self.c_clon.set_sensitive(not si)
        self.b_empezar.set_sensitive(not si)
        self.b_apagar.set_sensitive(not si)
        self.b_act.set_sensitive(self.act_disponible and not si)
        self.b_act_instalar.set_sensitive(not si)
        if si:
            self.p_clon.set_fraction(0)
            self.p_clon.show()
        else:
            self.p_clon.hide()

    def al_buscar_clon(self):
        if self.ocupado:
            return
        try:
            self.clon_destinos = clonar.destinos()
        except Exception as e:  # noqa: BLE001
            self.clon_destinos = []
            self._clon_poner("err_otro", str(e))
            return
        self.c_clon.remove_all()
        for disp, modelo, tam in self.clon_destinos:
            self.c_clon.append_text("%s — %.1f GB (%s)" % (modelo or "USB", tam / 1e9, disp))
        if not self.clon_destinos:
            self.c_clon.hide()
            self.b_clon_crear.hide()
            self._clon_poner("clon_ninguno")
            return
        self.c_clon.set_active(0)
        self.c_clon.show()
        self.b_clon_crear.show()
        self.clon_estado = None
        self.pintar_clon()

    def al_crear_clon(self):
        if self.ocupado:
            return
        i = self.c_clon.get_active()
        if i < 0 or i >= len(self.clon_destinos):
            return
        disp = self.clon_destinos[i][0]
        nombre = self.c_clon.get_active_text()
        d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                              buttons=Gtk.ButtonsType.NONE, text=self.t("clon_confirmar") % nombre)
        d.add_button(self.t("cancelar"), Gtk.ResponseType.CANCEL)
        b = d.add_button(self.t("clon_borrar"), Gtk.ResponseType.OK)
        b.get_style_context().add_class("destructive-action")
        d.set_default_response(Gtk.ResponseType.CANCEL)
        r = d.run()
        d.destroy()
        if r != Gtk.ResponseType.OK:
            return
        self._clon_ocupado(True)
        self._clon_poner("clon_copiando")

        def trabajo():
            try:
                clonar.crear(disp, self._clon_avance)
                resultado = ("clon_hecho", None)
            except clonar.Fallo as e:
                resultado = {"verificar": ("clon_verificar", None), "montado": ("clon_montado", None),
                             "destino": ("clon_montado", None), "pequeno": ("clon_ninguno", None),
                             "no_disponible": ("no_disponible", None)}.get(e.clave, ("err_otro", str(e)))
            except Exception as e:  # noqa: BLE001
                resultado = ("err_otro", str(e))
            GLib.idle_add(self._clon_hecho, resultado)

        threading.Thread(target=trabajo, daemon=True).start()

    def _clon_hecho(self, resultado):
        self._clon_ocupado(False)
        self.c_clon.hide()
        self.b_clon_crear.hide()
        self.clon_destinos = []
        self._clon_poner(*resultado)
        return False

    # ---- el volumen
    def pintar_volumen(self):
        if not hasattr(self, "caja_vol"):
            return
        ver = self.r_volumen.get_active() and self.modo_vol in ("crear", "abrir")
        self.caja_vol.set_visible(ver)
        if ver:
            mostrar_todo(self.caja_vol)
        crear = self.modo_vol == "crear"
        abierto = volumen.abierto()
        for w in (self.l_repetir, self.e_repetir, self.b_proponer):
            w.set_visible(ver and crear and not abierto)
        self.b_desbloquear.set_visible(ver and not crear and not abierto)
        for w in (self.e_frase, self.e_repetir, self.b_proponer, self.b_desbloquear, self.k_ver):
            w.set_sensitive(not self.ocupado and not abierto)
        self.b_empezar.set_sensitive(not self.ocupado)
        self.r_amnesica.set_sensitive(not self.ocupado)
        nombre = self.c_teclado.get_active_text() or "?"
        self.l_teclado_activo.set_text(self.t("teclado_activo") % nombre)
        if self.ocupado:
            texto = self.t("creando") if crear else self.t("abriendo")
            self.l_vol_estado.set_markup("<b>%s</b>" % GLib.markup_escape_text(texto))
        elif abierto:
            self.l_vol_estado.set_markup("<b>%s</b>" % GLib.markup_escape_text(self.t("abierto")))
        elif self.error_vol:
            clave, detalle = self.error_vol
            if clave == "frase":
                texto = self.t("err_frase")
            elif clave == "corta":
                texto = self.t("err_corta") % volumen.MINIMO
            elif clave == "distinta":
                texto = self.t("err_distinta")
            elif clave == "mas_nuevo":
                texto = self.t("err_mas_nuevo") % detalle
            else:
                texto = self.t("err_otro") % (detalle or clave)
            self.l_vol_estado.set_markup("<span foreground='#b00020' weight='bold'>%s</span>" % GLib.markup_escape_text(texto))
        else:
            self.l_vol_estado.set_text("")

    def al_proponer(self):
        frase = volumen.proponer()
        self.e_frase.set_text(frase)
        self.e_repetir.set_text(frase)
        self.k_ver.set_active(True)

    def al_desbloquear(self, despues=None):
        """Crea o abre el volumen en segundo plano; luego, despues()."""
        if self.ocupado or volumen.abierto():
            return
        frase = self.e_frase.get_text()
        crear = self.modo_vol == "crear"
        if crear and len(frase) < volumen.MINIMO:
            self.error_vol = ("corta", "")
            self.pintar_volumen()
            return
        if crear and frase != self.e_repetir.get_text():
            self.error_vol = ("distinta", "")
            self.pintar_volumen()
            return
        self.ocupado = True
        self.error_vol = None
        self.pintar_volumen()

        def trabajo():
            fallo = None
            try:
                if crear:
                    volumen.crear(self.disco, frase)
                else:
                    volumen.abrir(self.disco, frase)
            except volumen.Fallo as e:
                fallo = (e.clave, e.detalle)
            except Exception as e:  # noqa: BLE001
                fallo = ("error", str(e))
            GLib.idle_add(self.al_terminar_volumen, fallo, despues)

        threading.Thread(target=trabajo, daemon=True).start()

    def al_terminar_volumen(self, fallo, despues):
        self.ocupado = False
        self.error_vol = fallo
        if not fallo:
            self.e_frase.set_text("")
            self.e_repetir.set_text("")
            self.cargar_ajustes()
        self.pintar_volumen()
        if not fallo and self.act_disponible and not self.desc_ofrecida:
            try:
                hay = actualizar.descargada()
            except Exception:  # noqa: BLE001
                hay = None
            if hay:
                self.comprobar_descargada(despues)
                return False
        if not fallo and despues:
            despues()
        return False

    def cargar_ajustes(self):
        a = volumen.leer_ajustes()
        if not a:
            return
        self.ajustes_cargados = True
        for cod, b in self.botones_idioma:
            if cod == a.get("idioma"):
                b.set_active(True)
        if a.get("teclado"):
            self.c_teclado.set_active_id(a["teclado"])
        if a.get("zona") in self.lista_zonas:
            self.c_zona.set_active_id(a["zona"])
        self.k_mac.set_active(bool(a.get("mac", True)))
        self.k_soft.set_active(bool(a.get("software", False)) or "privchat.graficos=software" in self.cmd)
        self.k_wifi.set_active(bool(a.get("wifi", False)))

    def zona_elegida(self):
        z = self.c_zona.get_child().get_text().strip()
        return z if z in self.lista_zonas else "UTC"

    def pintar_reloj(self):
        zona = self.zona_elegida()
        try:
            r = subprocess.run(["date", "+%A %d %B %Y   %H:%M"], env={"TZ": ":" + zona, "LC_TIME": self.locale()},
                               capture_output=True, text=True, check=False)
            texto = r.stdout.strip()
        except OSError:
            texto = "?"
        self.l_reloj.set_markup("<span size='x-large'>%s</span>   <small>(%s)</small>" % (
            GLib.markup_escape_text(texto), GLib.markup_escape_text(zona)))
        ahora = datetime.datetime.now(datetime.timezone.utc).timestamp()
        pila = ahora < fecha_imagen()
        self.l_pila.set_visible(pila)
        # con la pila agotada la hora no vale para medir la edad
        self.l_vieja.set_visible(not pila and fecha_imagen() > 0 and ahora - fecha_imagen() > VIEJA_DIAS * 86400)
        return True

    def locale(self):
        return next(i[2] for i in IDIOMAS if i[0] == self.idioma)

    def al_corregir(self, boton):
        self.fila_corregir.set_visible(boton.get_active())
        if boton.get_active():
            # las casillas se leen en la zona elegida (date -s con TZ): que
            # empiecen en la hora de ahora EN ESA ZONA, no en la del arranque
            # en UTC (medido el 07-12: decían 12:04 con el reloj en 13:07)
            try:
                from zoneinfo import ZoneInfo
                ahora = datetime.datetime.now(ZoneInfo(self.zona_elegida()))
            except Exception:  # zona desconocida: la del sistema
                ahora = datetime.datetime.now()
            for s, v in ((self.s_dia, ahora.day), (self.s_mes, ahora.month), (self.s_anio, max(ahora.year, 2024)),
                         (self.s_h, ahora.hour), (self.s_m, ahora.minute)):
                s.set_value(v)
            mostrar_todo(self.fila_corregir)

    # ---- acciones
    def apagar(self):
        subprocess.run(["systemctl", "poweroff"], check=False)

    def empezar(self):
        if self.ocupado:
            return
        usar_vol = self.r_volumen.get_active() and self.modo_vol in ("crear", "abrir")
        if usar_vol and not volumen.abierto():
            self.al_desbloquear(despues=self.empezar)
            return
        if not usar_vol and volumen.abierto():
            volumen.cerrar()
        zona = self.zona_elegida()
        os.makedirs(RUN, exist_ok=True)
        # zona horaria del sistema (no toca el reloj de hardware)
        try:
            dest = "/usr/share/zoneinfo/" + zona
            if os.path.exists(dest):
                tmp = "/etc/localtime.privchat"
                if os.path.lexists(tmp):
                    os.unlink(tmp)
                os.symlink(dest, tmp)
                os.replace(tmp, "/etc/localtime")
                escribir("/etc/timezone", zona + "\n")
        except OSError:
            pass
        # hora corregida a mano: date -s, nunca hwclock ni timedatectl
        if self.b_corregir.get_active():
            texto = "%04d-%02d-%02d %02d:%02d:00" % (self.s_anio.get_value_as_int(), self.s_mes.get_value_as_int(),
                                                     self.s_dia.get_value_as_int(), self.s_h.get_value_as_int(),
                                                     self.s_m.get_value_as_int())
            r = subprocess.run(["date", "-s", texto], env={"TZ": ":" + zona}, capture_output=True, check=False)
            if r.returncode != 0:
                d = Gtk.MessageDialog(transient_for=self, message_type=Gtk.MessageType.ERROR,
                                      buttons=Gtk.ButtonsType.OK, text=self.t("error_hora"))
                d.run()
                d.destroy()
                return
        # red
        # En /etc y con un numero mayor que 90-privchat-live.conf: NetworkManager
        # lee /run ANTES que /etc, asi que lo de /run lo pisaba el dns=none de
        # serie (medido el 07-12). /etc es la capa de RAM del live: dura la sesion.
        nm = "/etc/NetworkManager/conf.d"
        os.makedirs(nm, exist_ok=True)
        recargar = False
        if not self.k_mac.get_active():
            escribir(nm + "/95-privchat-mac.conf",
                     "[connection]\nwifi.cloned-mac-address=preserve\nethernet.cloned-mac-address=preserve\n"
                     "[device]\nwifi.scan-rand-mac-address=no\n")
            recargar = True
        if self.k_bloquea.get_active():
            escribir(nm + "/95-privchat-dns.conf", "[main]\ndns=default\n")
            subprocess.run(["/usr/lib/privchat-live/dns-abrir"], check=False)
            recargar = True
        if recargar:
            subprocess.run(["systemctl", "reload", "NetworkManager"], check=False)
            if not self.k_mac.get_active():
                subprocess.run(["nmcli", "networking", "off"], check=False)
                subprocess.run(["nmcli", "networking", "on"], check=False)
        # el volumen: ajustes, version y la carpeta de la app (y la wifi) en su sitio
        if usar_vol and volumen.abierto():
            try:
                volumen.guardar_ajustes({
                    "idioma": self.idioma,
                    "teclado": self.c_teclado.get_active_id(),
                    "zona": zona,
                    "mac": self.k_mac.get_active(),
                    "software": self.k_soft.get_active(),
                    "wifi": self.k_wifi.get_active(),
                })
                volumen.poner_en_su_sitio(self.k_wifi.get_active())
            except Exception as e:  # noqa: BLE001
                self.error_vol = ("error", str(e))
                self.pintar_volumen()
                return
        # ajustes de la sesion
        capa, var = self.teclado_elegido()
        capas = capa if capa == "us" else capa + ",us"
        env = [
            "LANG=" + self.locale(),
            "LANGUAGE=" + self.idioma,
            "XKB_CAPAS=" + capas,
            "XKB_VARIANTE=" + (var + "," if var else ""),
            "TZ=:" + zona,
            "PRIVCHAT_LIVE=1",
        ]
        if self.k_soft.get_active():
            env.append("SKIKO_RENDER_API=SOFTWARE")
            env.append("LIBGL_ALWAYS_SOFTWARE=1")
        if self.k_bloquea.get_active():
            env.append("PRIVCHAT_LIVE_DNS=1")
        if usar_vol:
            env.append("PRIVCHAT_LIVE_VOLUMEN=1")
        escribir(os.path.join(RUN, "sesion.env"), "\n".join(env) + "\n")
        # PAM (pam_env) pone el LANG de aqui al abrir la sesion
        try:
            escribir("/etc/default/locale", "LANG=%s\n" % self.locale())
        except OSError:
            pass
        Gtk.main_quit()

    def auto(self, idioma):
        if "privchat.dns=1" in self.cmd:
            self.k_bloquea.set_active(True)
        for cod, b in self.botones_idioma:
            if cod == idioma:
                b.set_active(True)
        # pruebas del volumen (solo depuracion): privchat.volumen=si y privchat.frase=<frase con _ por espacios>
        if "privchat.volumen=si" in self.cmd and self.modo_vol in ("crear", "abrir"):
            frase = next((p.split("=", 1)[1].replace("_", " ") for p in self.cmd if p.startswith("privchat.frase=")), "")
            self.r_volumen.set_active(True)
            self.e_frase.set_text(frase)
            self.e_repetir.set_text(frase)
            self.k_wifi.set_active("privchat.wifi=si" in self.cmd)
        else:
            self.r_amnesica.set_active(True)
        self.empezar()
        return False


def main():
    auto = None
    if os.path.exists(os.path.join(ETC, "depuracion")):
        for p in leer_cmdline():
            if p.startswith("privchat.auto="):
                auto = p.split("=", 1)[1]
    ventana = Bienvenida(auto)
    pantalla = Gdk.Screen.get_default()
    if pantalla is not None:
        ventana.set_default_size(pantalla.get_width(), pantalla.get_height())
        # sin gestor de ventanas los cuadros de aviso no tienen marco: se les pone uno
        css = Gtk.CssProvider()
        css.load_from_data(b"messagedialog { border: 1px solid #8a8a8a; }")
        Gtk.StyleContext.add_provider_for_screen(pantalla, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    ventana.fullscreen()
    ventana.show_all()
    Gtk.main()


if __name__ == "__main__":
    sys.exit(main())
