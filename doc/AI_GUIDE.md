# Руководство для ИИ-агентов

Прочитай `doc/ARCHITECTURE.md`, затем это.

## Карта файлов
- `src/tsc_label/domain/` — чистые правила. `tspl.py` — единственный источник правды по TSPL.
- `src/tsc_label/application/` — `LabelService` и порты `Renderer` / `Transport`.
- `src/tsc_label/rendering/`, `transport/` — реализации портов (Pillow; TCP / COM / Windows).
- `src/tsc_label/interfaces/` — `cli.py` и `web/` (сервер, разбор опций, `static/index.html`).
- `src/tsc_label/config.py` — дефолты подключения.
- `tests/` — pytest; `conftest.py` даёт `FakeTransport`.

## Инварианты (не ломать)
1. Правило зависимостей: `domain` ← `application` ← `interfaces`; `domain` и `application` не импортируют Pillow, сокеты, HTTP. Проверяется `tests/test_architecture.py`.
2. Метка — это `Bitmap` размером `LabelSize.dots(dpi)`.
3. Формат TSPL (`build_prn`) и `validate_prn` менять только вместе с тестом (`tests/test_domain.py`).
4. `emulator=True` в `domain/tspl.py` — единственное место для отличий эмулятора от прибора.
5. Дефолты в `config.py` (`PRINTER_IP`, `PRINTER_PORT`) и `FALLBACK_DPI` — не менять без запроса.
6. Опции GUI передаются в `X-Opts`; новое поле добавляется и в `opts()` (`static/index.html`), и в `web/options.py`.
7. Ошибки для пользователя — только подклассы `LabelError`. Никаких `sys.exit` и `print` вне `interfaces/`.

## Как проверять
- `make test` — без принтера и сети.
- `make dry TEXT="..."` или `print-label ... --dry-run --dpi 203` — собрать и провалидировать, не печатая.
- Никогда не печатай на реальный принтер и не трогай `172.16.88.x` без прямой просьбы. В тестах — `FakeTransport`.

## Как добавить
- Новый способ подключения: класс в `transport/` с методами `describe`, `send`, `query_model`; выбор — в `cli.make_transport` и `web/options.make_transport`.
- Новый метод растрирования: функция в `rendering/dither.py`, запись в `DITHERERS`, имя в `domain.label.DITHER_METHODS`, пункт в `<select id="dither">`.
- Новый вид содержимого (например, штрихкод): класс в `domain/label.py`, ветка в `PillowRenderer.render`, разбор в интерфейсах.
- Новый флаг CLI: `build_parser()` в `interfaces/cli.py` + тест в `tests/test_cli.py`.

## Стиль
Python ≥ 3.10, аннотации типов, без новых зависимостей (только `pillow`, `pyserial`, `pywin32` на Windows). Комментарии — коротко, «почему». Артефакты (`*.prn`, `preview-*.png`) не коммитить.
