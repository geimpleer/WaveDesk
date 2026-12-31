<div align="center">

<img src="assets/wavedesk.png" alt="WaveDesk Logo" width="110" />

# 🌊 WaveDesk v1.4.0

**Кроссплатформенный open-source помощник для продавцов на Playerok, Funpay и GGSEL с умным складом, автодемпингом, Telegram-уведомлениями, учётом ROI и полноценным доступом с ПК и смартфонов** 🖥️📱⚡

![Version](https://img.shields.io/badge/Version-1.4.0-38bdf8?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)
![Mode](https://img.shields.io/badge/100%25%20Local-127.0.0.1%20%2B%20LAN-ff6161?style=flat-square)
![Platforms](https://img.shields.io/badge/Platforms-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20Android%20%7C%20iOS-0078D6?style=flat-square)

<br/>

**[⬇️ Скачать готовый `WaveDesk.exe` v1.4.0 (Windows)](https://github.com/geimpleer/WaveDesk/releases/latest)**

<br/>

<img src="docs/screenshots/dashboard_obsidian.png" alt="WaveDesk — Монитор продаж и автовыдачи (тема Обсидиан)" width="900" />

</div>

---

## 🗺️ Навигация

- [🆕 Что нового в v1.3.0](#-что-нового-в-v130)
- [🖼️ Скриншоты интерфейса](#️-скриншоты-интерфейса)
- [⚙️ Функциональность](#️-функциональность)
- [🏪 Мультиплощадочность (Playerok, Funpay, GGSEL)](#-мультиплощадочность-playerok-funpay-ggsel)
- [📱 Доступ с Android и iPhone (iOS)](#-доступ-с-android-и-iphone-ios)
- [🎨 4 локальных стиля и режим производительности](#-4-локальных-стиля-и-режим-производительности)
- [⬇️ Установка (Windows, macOS, Linux)](#️-установка-windows-macos-linux)
- [🕹️ Команды запуска и тесты](#️-команды-запуска-и-тесты)
- [📚 Для разработчиков (модули и события)](#-для-разработчиков-модули-и-события)
- [🔒 Безопасность и приватность](#-безопасность-и-приватность)
- [🔗 Ссылки и поддержка](#-ссылки-и-поддержка)

---

## 🆕 Что нового в v1.4.0 (Финальное обновление года)

- 📊 **Единая сводка по всем 3 площадкам сразу** — суммарный баланс Playerok + FunPay + GGSel, счётчик онлайн-подключений и быстрое переключение по плиткам прямо на Мониторе (`/api/marketplaces/overview`).
- 🎯 **Умная автоцена (Автодемпинг с защитой порога)** — автоматически проверяет конкурентов и обновляет цены на `-1 ₽` ниже лидера, никогда не опускаясь ниже минимальной цены (`/api/automation/reprice/*`).
- ✈️ **Уведомления в Telegram-бота** — мгновенные оповещения о новых сделках, автовыдачах, пустых полках склада и сообщениях даже вне домашнего Wi-Fi (токен хранится локально и не попадает в резервные копии).
- ⌨️ **Быстрая палитра команд `Ctrl+K`** — мгновенный поиск разделов, площадок, тем, автоцены, QR-доступа и диагностики с клавиатуры.
- ❄️ **5-я зимняя тема «Арктика» + отключаемый лёгкий снег** — ледяное стекло с северным сиянием и ультралёгким CSS-снегом (автоматически отключается в режиме `Lite`).

---

## 🆕 Основные возможности v1.3.0

- 🏪 **Поддержка Funpay и GGSEL помимо Playerok** — единый переключатель площадок, отдельные/совместные подключения, полный цикл продаж (лоты, заказы, автовыдача с Умного склада, чаты, отзывы, ROI-статистика) и встроенная песочница для всех 3 площадок.
- 📱 **Полноценный доступ с Android и iPhone (iOS) как на ПК** — встроенный LAN-режим (`--lan` или переключатель в интерфейсе), QR-код для быстрого подключения камеры телефона, защита 6-значным PIN-кодом, PWA-установка на домашний экран (`manifest.webmanifest`) и адаптивный мобильный shell (нижняя панель навигации, выдвижное меню, экраны от `360px`).
- 🍎🐧 **Кроссплатформенный запуск на macOS и Linux** — готовые скрипты `install.sh` и `start_app.sh`, генерация системных ярлыков (`WaveDesk.command` для macOS, `.desktop` для Linux), кроссплатформенный поиск Chromium/Edge и сборка без привязки к Windows.
- ⚡ **Плавные анимации и режим производительности (`auto` / `lite` / `full`)** — анимации переходов, кнопок и KPI-счётчиков, плюс автоматический или ручной лёгкий режим (`lite`) для слабых ПК и бюджетных смартфонов с паузой фоновых опросов при сворачивании вкладки.

---

## 🖼️ Скриншоты интерфейса

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/dashboard_obsidian.png" alt="Монитор — Обсидиан" /><br/>
      <sub><b>Монитор и симулятор</b> · стиль «Обсидиан»</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/warehouse_emerald.png" alt="Умный склад — Изумруд" /><br/>
      <sub><b>Умный склад и автовыдача</b> · стиль «Изумруд»</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/market_terminal.png" alt="Шпион рынка — Терминал" /><br/>
      <sub><b>Шпион рынка и подбор цены</b> · стиль «Терминал»</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/reviews_light.png" alt="Отзывы и ROI — Светлая" /><br/>
      <sub><b>Отзывы, прибыль и ROI</b> · стиль «Светлая»</sub>
    </td>
  </tr>
</table>

---

## ⚙️ Функциональность

- 🖥️ **Полноценное десктопное и мобильное приложение** — работает локально на вашем ПК (`127.0.0.1`) и по домашней сети (Wi-Fi / LAN) без сторонних облаков
- 🏭 **Умный склад (Smart Warehouse)** — массовая загрузка ключей/аккаунтов/промокодов, авто-расфасовка по `[полкам]` и `#тегам`, защита от дублей (включая историю выдач), шаблоны выдачи с переменными `{payload}`, `{buyer}`, `{deal_id}`, `{item}`, авто-стоп при пустой полке и экспорт в CSV
- 📊 **Анализ рынка конкурентов (Market Spy)** — цены конкурентов, примерная позиция в выдаче, минимальная/медианная/средняя цена и применение рекомендованной цены в 1 клик
- 💰 **Себестоимость, чистая прибыль и ROI %** — расчёт выручки, затрат, чистой прибыли и ROI по каждой площадке и в целом за 24ч / неделю / месяц / всё время
- 💬 **Чаты с покупателями** — чтение и отправка сообщений, быстрые ответы, отметка прочитанного, отправка изображений (`Ctrl+V` на ПК или файл)
- 📋 **Управление сделками и товарами** — фильтры статусов, подтверждение/возврат, жалобы по шаблонам, экспорт в CSV, создание/редактирование/поднятие/восстановление лотов
- ⚡ **Автоматизация** — автоподнятие, автовосстановление, автоподтверждение, автовывод (СБП / Карта РФ / USDT на Playerok), фильтры `Вкл/Искл`, `!команды`, чёрный список и ночной график работы
- 🩺 **Диагностика и безопасный бэкап** — экспорт и импорт настроек и склада (`wavedesk-backup-v1`) **без секретных ключей, cookie и PIN-кода**

---

## 🏪 Мультиплощадочность (Playerok, Funpay, GGSEL)

В WaveDesk `1.3.0` можно подключать каждую площадку отдельно или все сразу, переключаясь между ними в 1 клик в шапке или меню:

| Площадка | Авторизация в Live-режиме | Демо / Песочница | Поддержка цикла продаж |
|---|---|---|---|
| **Playerok** | `cookies` (`token=...`) + Proxy / UA | ✅ Полная песочница | Лоты, сделки, автовыдача со склада, чаты (+ фото), отзывы, ROI, поднятие/восстановление, шпион рынка, вывод средств |
| **Funpay** | `golden_key` + Proxy / UA | ✅ Полная песочница | Лоты, заказы, автовыдача со склада с защитой от повторной выдачи, чаты, отзывы, ROI, поднятие лотов, шпион рынка |
| **GGSEL / Digiseller** | `seller_id` + `api_key` + Proxy | ✅ Полная песочница | Товары, продажи, автовыдача со склада, диалоги с покупателями, отзывы, ROI, шпион рынка, обновление цен |

> 🎮 Кнопка **«Демо всех площадок»** (или флаг `--demo`) мгновенно запускает песочницы Playerok, Funpay и GGSEL без живых учётных записей — можно проверить автовыдачу, симулятор событий, чаты и отчёты за 10 секунд.

---

## 📱 Доступ с Android и iPhone (iOS)

Смартфон получает **точный паритет функций с ПК** (склад, товары, сделки, чаты, автовыдача, статистика, темы, настройки) по вашей локальной сети Wi-Fi:

1. Запустите WaveDesk с LAN-доступом:
   - Через консоль: `python app.py --lan` (или `./start_app.sh --lan` на macOS/Linux)
   - Либо включите **«Доступ с телефона (LAN)»** прямо в интерфейсе (кнопка **QR / Сеть** в шапке или в «Профиль и система»).
2. На экране появятся адрес `http://<локальный-IP>:<порт>/`, **QR-код** и **6-значный PIN-код**.
3. Наведите камеру **Android** или **iPhone** на QR-код (или введите адрес вручную в Chrome / Safari) и введите PIN-код.
4. **Установка как приложение (PWA) на домашний экран:**
   - **Android (Chrome):** меню `⋮` → **«Добавить на главный экран»** / **«Установить приложение»**.
   - **iPhone / iPad (Safari):** кнопка **«Поделиться»** (`□↑`) → **«На экран «Домой»»**.

> 🔒 Не-локальные подключения по LAN защищены PIN-аутентификацией и `HttpOnly` cookie-сессией. При запуске на `127.0.0.1` без `--lan` сетевой доступ с внешних устройств полностью отключён.

---

## 🎨 4 локальных стиля и режим производительности

### Темы оформления (переключаются в 1 клик, 0 внешних CDN)
| Стиль | Особенности |
|---|---|
| 🔴 **Обсидиан** | Тёмное стекло, тонкие 1px-границы, мягкое алое свечение и контрастные кнопки |
| 🟡 **Терминал** | Графитовый трейдинг-интерфейс с золотым акцентом и точечной сеткой |
| 🔵 **Светлая** | Чистая светлая студийная палитра с мягкими тенями и синим акцентом |
| 🟢 **Изумруд** | Тёмная архитектурная сетка и изумрудный акцент |

### Режим производительности (`auto` / `lite` / `full`)
- **`auto` (по умолчанию):** автоматически включает оптимизированный режим при слабом CPU/RAM (`hardwareConcurrency <= 2`, `deviceMemory <= 2`) или системной настройке `prefers-reduced-motion`.
- **`lite` (лёгкий режим):** отключает `backdrop-filter` blur, фоновые canvas-эффекты и постоянные анимации, снижая нагрузку на GPU/CPU на слабых ноутбуках и смартфонах.
- **`full`:** полный набор плавных анимаций переходов, отклика кнопок, вспышек KPI и фоновых акцентов.

---

## ⬇️ Установка (Windows, macOS, Linux)

### Windows — готовый `WaveDesk.exe` *(без Python)*
1. Скачайте **`WaveDesk.exe`** из раздела **[Releases](https://github.com/geimpleer/WaveDesk/releases/latest)**.
2. Положите файл в отдельную папку (например, `C:\WaveDesk\`) — рядом автоматически создадутся `bot_settings/`, `bot_data/`, `logs/`.
3. Запустите **`WaveDesk.exe`**. При первом запуске Windows SmartScreen нажмите **«Подробнее» → «Выполнить в любом случае»**.

### Windows — из исходного кода
1. Установите **Python 3.11+** (рекомендуется 3.12, с галочкой `Add Python to PATH`).
2. Скачайте репозиторий и запустите **`install.bat`** — создастся `venv`, установятся зависимости и ярлыки `WaveDesk`.
3. Запускайте через ярлык или **`start_app.bat`**.

### macOS и Linux — из исходного кода
1. Убедитесь, что установлен **Python 3.11+** (`python3 --version`; на Linux также пакет `python3-venv`).
2. В корне репозитория выполните:
   ```bash
   chmod +x install.sh start_app.sh
   ./install.sh
   ```
   Скрипт создаст `venv/`, установит `requirements.txt` и создаст системный ярлык (`WaveDesk.command` на macOS или `~/.local/share/applications/wavedesk.desktop` на Linux).
3. Запустите приложение:
   ```bash
   ./start_app.sh
   ```
   Для сразу включённого доступа с Android/iPhone:
   ```bash
   ./start_app.sh --lan
   ```

---

## 🕹️ Команды запуска и тесты

| Команда | Что делает |
|---|---|
| `start_app.bat` / `./start_app.sh` | 🚀 Обычный запуск окна WaveDesk |
| `python app.py --demo` | 🎮 Быстрый запуск сразу в Демо-песочнице (Playerok + Funpay + GGSEL) |
| `python app.py --lan` | 📱 Запуск с привязкой `0.0.0.0`, выводом LAN URL и PIN-кода для телефона |
| `python app.py --no-window` | 🌐 Запуск только локального HTTP-сервера без окна браузера |
| `python app.py --host 127.0.0.1 --port 18420` | 🔌 Запуск на указанном хосте и порту |
| `python build_exe.py` | 📦 Сборка автономного бинарника (PyInstaller: `dist/WaveDesk.exe` на Windows, `dist/WaveDesk` / `WaveDesk.app` на POSIX) |
| `python tests/test_backend.py` | ✅ Базовые автотесты склада, API, ROI, анализа рынка и безопасных бэкапов |
| `python tests/test_v130.py` | ✅ Расширенные автотесты v1.3.0 (мультиплощадочность, Funpay/GGSEL песочницы, LAN PIN, кроссплатформенность) |
| `python -m unittest discover -s tests -p "test_*.py" -v` | 🧪 Полный прогон всех автотестов |

---

## 📚 Для разработчиков (модули и события)

WaveDesk поддерживает модульную систему плагинов. Каждый модуль — это папка внутри `modules/<имя_модуля>/` с файлом `__init__.py`. Подключать и перезагружать модули можно прямо во вкладке **«Профиль и система → Модули»**.

### 📌 Ивенты движка (`BOT_EVENT_HANDLERS`)

| Ивент | Когда вызывается | Аргументы |
|---|---|---|
| `ON_MODULE_CONNECTED` | При загрузке модуля | `Module` |
| `ON_MODULE_ENABLED` | При включении модуля | `Module` |
| `ON_MODULE_DISABLED` | При выключении модуля | `Module` |
| `ON_INIT` | При инициализации движка | `—` |
| `ON_PLAYEROK_BOT_INIT` | При запуске клиента Playerok | `PlayerokBotEngine` |

### 📌 Ивенты площадки (`PLAYEROK_EVENT_HANDLERS`)

| Ивент (`EventTypes`) | Когда вызывается | Аргументы |
|---|---|---|
| `EventTypes.CHAT_INITIALIZED` | Чат инициализирован | `engine, ChatInitializedEvent` |
| `EventTypes.NEW_MESSAGE` | Новое сообщение в чате | `engine, NewMessageEvent` |
| `EventTypes.NEW_DEAL` | Создана новая сделка | `engine, NewDealEvent` |
| `EventTypes.NEW_REVIEW` | Получен новый отзыв | `engine, NewReviewEvent` |
| `EventTypes.DEAL_CONFIRMED` | Сделка подтверждена покупателем | `engine, DealConfirmedEvent` |
| `EventTypes.DEAL_ROLLED_BACK` | Оформлен возврат по сделке | `engine, DealRolledBackEvent` |
| `EventTypes.DEAL_HAS_PROBLEM` | Покупатель сообщил о проблеме | `engine, DealHasProblemEvent` |
| `EventTypes.DEAL_PROBLEM_RESOLVED` | Проблема по сделке решена | `engine, DealProblemResolvedEvent` |
| `EventTypes.DEAL_STATUS_CHANGED` | Статус сделки изменился | `engine, DealStatusChangedEvent` |
| `EventTypes.ITEM_PAID` | Заказ оплачен покупателем | `engine, ItemPaidEvent` |
| `EventTypes.ITEM_SENT` | Продавец подтвердил выдачу | `engine, ItemSentEvent` |

### 📁 Структура модуля и пример кода

Создайте папку `modules/hello_module/` и добавьте два файла:

**`modules/hello_module/meta.py`**
```python
PREFIX = "[hello_module]"
VERSION = "1.0"
NAME = "Hello Module"
DESCRIPTION = "Пример простого плагина для WaveDesk"
AUTHORS = "geimpleer"
LINKS = "https://github.com/geimpleer/WaveDesk"
```

**`modules/hello_module/__init__.py`**
```python
from playerokapi.listener.events import EventTypes
from engine.modules import Module
from .meta import *

_module: Module | None = None


async def on_module_enabled(module: Module):
    global _module
    _module = module
    print(f"{PREFIX} Модуль включён")


async def on_new_message(engine, event):
    text = (getattr(event.message, "text", "") or "").strip().lower()
    if text == "!ping":
        engine.add_log("INFO", f"{PREFIX} Получен !ping в чате {event.chat.id}")


BOT_EVENT_HANDLERS = {
    "ON_MODULE_ENABLED": [on_module_enabled],
}

PLAYEROK_EVENT_HANDLERS = {
    EventTypes.NEW_MESSAGE: [on_new_message],
}
```

### 📝 Хранение настроек и данных модуля (`engine/config.py`)

```python
import os
from engine.config import Settings, SettingsFile, Data, DataFile

MOD_CFG = SettingsFile(
    name="my_mod_cfg",
    path=os.path.join(os.path.dirname(__file__), "config.json"),
    need_restore=True,
    default={"enabled": True, "reply": "Привет!"},
)

cfg = Settings.get("my_mod_cfg", [MOD_CFG])
cfg["reply"] = "Новое сообщение"
Settings.set("my_mod_cfg", cfg, [MOD_CFG])
```

### 🔌 Управление состоянием модуля из кода (`engine/modules.py`)

```python
from engine.modules import enable_module, disable_module, reload_module

await disable_module(_module.uuid)  # выключить модуль
await enable_module(_module.uuid)   # включить модуль
await reload_module(_module.uuid)   # перезагрузить код модуля на лету
```

---

## 🔒 Безопасность и приватность

- **100% локальная работа:** по умолчанию сервер слушает только `127.0.0.1`, внешние CDN и телеметрия не используются.
- **Защита LAN-доступа:** при включении доступа для смартфона не-локальные запросы к `/api/*` защищены PIN-кодом.
- **Защита личных данных:** папки `bot_settings/`, `bot_data/`, `logs/`, `runtime/` и ярлыки исключены через `.gitignore`.
- **Чистые бэкапы:** экспорт `wavedesk-backup-v1` полностью исключает `cookies`, `golden_key`, `api_key`, `password`, `token`, `pin`, `proxy` и `user_agent`.
- **Дисклеймер:** WaveDesk — независимый open-source проект, распространяется «как есть» под лицензией MIT и не аффилирован с Playerok, Funpay или GGSEL.

---

## 🔗 Ссылки и поддержка

- 📦 **GitHub:** [github.com/geimpleer/WaveDesk](https://github.com/geimpleer/WaveDesk)
- 📢 **Telegram-канал с обновлениями:** [t.me/Wawedesk](https://t.me/Wawedesk)
- 💬 **Telegram-чат (вопросы и идеи):** [t.me/wavedesk_chat](https://t.me/wavedesk_chat)
- ❤️ **Поддержать разработку (Boosty):** [boosty.to/imperial_nook](https://boosty.to/imperial_nook)
- 📄 **Лицензия:** [MIT License](LICENSE)
