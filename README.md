# tsc-image-printing

Печать картинок и текста (включая кириллицу) на термопринтерах TSC (TSPL2) через CLI или локальный веб-интерфейс.

## Быстрый старт

**Без установки** — скачать готовый файл со страницы [Releases](../../releases) и запустить:
`print-label-gui-…-windows.exe` (GUI) или `print-label-…` (CLI). Python не нужен.

**Из исходников** — одна команда, окружение создаётся само:

| Система | Команда |
|---|---|
| Windows | двойной клик по `start.bat` |
| Linux / macOS | `./start.sh` или `make gui` |

Откроется http://127.0.0.1:8765. Нужен [uv](https://docs.astral.sh/uv/) (сам поставит Python) либо Python ≥ 3.10.

```
make          # список команд
make gui      # веб-интерфейс
make test     # тесты, без принтера и сети
make dry TEXT="Привет"   # собрать метку без печати
make build    # исполняемые файлы в dist/
```

## CLI
```
print-label picture.jpg                 # печать (DPI определяется сам)
print-label picture.jpg --dry-run       # собрать и проверить, не печатать
print-label --text "Привет\nмир" --bold --align left --font-size 6
print-label label.prn                   # готовый .prn как есть
print-label --check                     # модель и DPI принтера
```
Из исходников команды запускаются как `uv run print-label …` (или `.venv/bin/print-label …`).

| Флаг | Смысл |
|---|---|
| `--size 58x40` | размер этикетки, мм (по умолчанию 40x40) |
| `--copies N` | число копий |
| `--dpi 203/300` | пропустить автоопределение |
| `--method auto/floyd/atkinson/bayer/threshold` | преобразование в 1-bit |
| `--text`, `--font-size MM`, `--align`, `--bold` | печать текста |
| `--ip`, `--port` | подключение по TCP (по умолчанию) |
| `--serial COM3`, `--baud` | подключение по COM |
| `--windows-printer ИМЯ`, `--list-printers` | USB-принтер через очередь Windows |
| `--out-dir ПАПКА` | куда писать `.prn` и превью (по умолчанию текущая папка) |
| `--emulator` | режим tsc-emulator, не для реальных принтеров |

## GUI
Выбор подключения (TCP / COM / Windows-принтер), режим «Картинка» или «Текст», точный предпросмотр 1-bit, печать.
Картинку можно перетащить в окно или вставить через Ctrl+V.

Логи пишутся в консоль (INFO); `print-label-gui --debug` — подробнее, `--log-file gui.log` — ещё и в файл.
Сервер слушает только `127.0.0.1` и отклоняет запросы с чужих сайтов.

## Релиз

```
make release VERSION=1.2.0
```

Команда проверяет, что рабочая копия чистая и совпадает с `origin/main`, ставит тег `v1.2.0` и пушит его.
Дальше всё делает GitHub Actions (`.github/workflows/release.yml`):

1. прогоняет тесты;
2. собирает `print-label-gui` и `print-label` под Windows, Linux и macOS;
3. создаёт GitHub Release с этими файлами и списком изменений.

Номер версии нигде править не нужно — он берётся из тега. Без `make` то же самое вручную:
`git tag -a v1.2.0 -m "Release v1.2.0" && git push origin v1.2.0`.
Ход сборки — вкладка **Actions**, результат — вкладка **Releases**.

## Структура
| Путь | Что |
|---|---|
| `src/tsc_label/domain/` | правила: размеры, bitmap, формат TSPL |
| `src/tsc_label/application/` | сценарии (собрать, проверить, отправить) и порты |
| `src/tsc_label/rendering/` | картинка/текст → 1-bit (Pillow) |
| `src/tsc_label/transport/` | TCP, COM, очередь Windows |
| `src/tsc_label/interfaces/` | CLI и веб-GUI |
| `tests/` | pytest |
| `scripts/`, `packaging/` | сборка исполняемых файлов и релиз |
| `doc/ARCHITECTURE.md` | устройство и контракты |
| `doc/AI_GUIDE.md` | правила для ИИ-агентов |

## Безопасность
Репозиторий приватный; доступ выдаётся приглашением (Settings → Collaborators). Не коммитить `*.prn`, сборки (`dist/`, `build/`) и секреты.
