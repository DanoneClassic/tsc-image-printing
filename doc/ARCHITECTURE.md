# Архитектура

Пакет `tsc_label` (`src/tsc_label/`) построен по слоям. Зависимости направлены только внутрь;
это правило проверяет тест `tests/test_architecture.py`.

```
interfaces (cli, web)  ──►  application (service, ports)  ──►  domain (label, tspl, errors)
                                      ▲
                 rendering (Pillow), transport (TCP / COM / Windows) — реализуют ports
```

| Слой | Что знает | Чего не знает |
|---|---|---|
| `domain` | размеры, `Bitmap`, формат TSPL, ошибки | Pillow, сеть, файлы, HTTP |
| `application` | сценарии и порты `Renderer`, `Transport` | Pillow, сокеты, argparse, HTTP |
| `rendering` | Pillow: картинка/текст → `Bitmap` | принтер, CLI, веб |
| `transport` | как доставить байты и спросить модель | Pillow, CLI, веб |
| `interfaces` | разбор ввода, сборка сервиса, вывод | — (корень композиции) |

## Поток данных

```
картинка | текст ──► Renderer.render ──► tspl.build_prn ──► tspl.validate_prn ──► Transport.send ──► принтер
ImageContent          Bitmap 1 bpp,       SIZE/GAP/BITMAP/     проверка            TCP:9100 / COM /
TextContent           размер = мм × DPI   PRINT                структуры           очередь Windows
```

Готовый `.prn` пропускает всё до `Transport.send` и отправляется как есть.

## domain

| Элемент | Назначение |
|---|---|
| `label.LabelSize` | размер в мм; `parse("58x40")`, `dots(dpi)` |
| `label.label_dots`, `mm_to_dots`, `dpi_from_model` | миллиметры → точки; DPI по ответу `~!T` |
| `label.Bitmap` | упакованный 1 bpp растр (бит 0 = чёрный), проверяет свою длину |
| `label.ImageContent`, `TextContent` | что печатаем; валидируют себя при создании |
| `label.RenderedLabel` | `Bitmap` + применённый метод / размер шрифта / `fits` |
| `tspl.build_prn`, `check_prn`, `validate_prn`, `extract_bitmap` | единственный источник правды по формату TSPL |
| `errors.LabelError` → `InvalidInput`, `RenderError`, `ValidationError`, `TransportError` | ошибки, текст которых показывается пользователю |

## application

`LabelService(renderer, transport)` — все сценарии:

| Метод | Действие |
|---|---|
| `check_printer()` | `PrinterInfo(model, dpi)`; при молчании принтера — `FALLBACK_DPI` |
| `build(content, spec)` | `LabelJob`: определить DPI (если не задан) → отрендерить → собрать → провалидировать |
| `preview_png(job)` | PNG для предпросмотра |
| `send(raw)` | отправить собранную метку или готовый `.prn` |

`LabelSpec(size, copies, dpi, emulator)` — как печатать. Порты описаны в `application/ports.py`.

## Инфраструктура

- `rendering/dither.py` — реестр `DITHERERS` (floyd, atkinson, bayer, threshold) и `auto`.
- `rendering/image.py` — нормализация режима/EXIF/прозрачности, вписывание в этикетку.
- `rendering/text.py` — TrueType-шрифт с кириллицей (`FONTS_*`), перенос по словам, автоподбор размера.
- `transport/` — `TcpTransport`, `SerialTransport`, `WindowsSpoolerTransport`; `pyserial` и `pywin32` импортируются лениво.

## interfaces

- `cli.py` — команда `print-label` (флаги — в `README.md`).
- `web/server.py` — команда `print-label-gui`: HTTP-сервер на `127.0.0.1:8765` (при занятом порте — следующий).
  `Handler` отвечает только за HTTP, `LabelController` — за действия, `web/options.py` — за разбор опций,
  страница лежит в `web/static/index.html`.

| Эндпоинт | Действие |
|---|---|
| `GET /` | страница |
| `POST /preview` | JSON `{png (base64), info}` |
| `POST /print` | собирает и отправляет |
| `POST /check` | запрос модели принтера |

Тело запроса — файл или текст (UTF-8), опции — в заголовке `X-Opts` (URL-кодированный JSON:
`conn, ip, port, serial, baud, win, emu, size, copies, dpi, dither, mode, fsize, align, bold`),
имя файла — `X-Filename`. Лимит загрузки — `MAX_BODY`. Запросы с чужим `Host`/`Origin` получают 403.

Ошибки: `LabelError` → 400 с текстом, всё остальное → 500 и трассировка в лог.

## Режим эмулятора
`--emulator` / галка «Эмулятор» меняют формат BITMAP под `tsc-emulator` (CRLF, инверсия битов).
Все отличия живут в `domain/tspl.py`. На реальный принтер — не включать.

## Версия и сборка
Версия берётся из git-тега (`hatch-vcs`). `scripts/build_exe.py` собирает исполняемые файлы PyInstaller
из точек входа в `packaging/`; релизный процесс описан в `README.md`.
