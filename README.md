<div align="center">

<img src="assets/wavedesk.png" alt="WaveDesk Logo" width="110" />

# 🌊 WaveDesk

**Локальный open-source десктоп-помощник для продавцов с умным складом, анализом цен и учётом ROI** 🖥️⚡

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)
![Mode](https://img.shields.io/badge/100%25%20Local-127.0.0.1-ff6161?style=flat-square)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?style=flat-square)

<br/>

**[⬇️ Скачать готовый `WaveDesk.exe` (Windows, без Python)](https://github.com/geimpleer/WaveDesk/releases/latest)**

<br/>

<img src="docs/screenshots/dashboard_obsidian.png" alt="WaveDesk — Монитор продаж и автовыдачи (тема Обсидиан)" width="900" />

</div>

---

## 🗺️ Навигация

- [🖼️ Скриншоты интерфейса](#️-скриншоты-интерфейса)
- [⚙️ Функциональность](#️-функциональность)
- [✨ Уникальные возможности WaveDesk](#-уникальные-возможности-wavedesk)
- [🎨 4 локальных стиля интерфейса](#-4-локальных-стиля-интерфейса)
- [⬇️ Установка (Windows)](#️-установка-windows)
- [🕹️ Команды запуска](#️-команды-запуска)
- [📚 Для разработчиков (модули и события)](#-для-разработчиков-модули-и-события)
- [🔒 Безопасность и приватность](#-безопасность-и-приватность)
- [🔗 Ссылки и поддержка](#-ссылки-и-поддержка)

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

- 🖥️ **Полноценное десктопное приложение** — работает напрямую на вашем ПК (`127.0.0.1`) в отдельном окне без сторонних серверов и обязательного Telegram-бота
- 📡 **Монитор и Bento-дашборд** — живая лента событий, KPI-счётчики, график активности сессии и звуковые оповещения
- 💬 **Чаты с покупателями** — чтение и отправка сообщений, быстрые ответы в 1 клик, отметка прочитанного
- 🖼️ **Отправка скриншотов в чат** — вставка картинок прямо из буфера обмена (**`Ctrl+V`**) или выбор файла
- 📋 **Управление сделками** — фильтры по статусам, подтверждение (`SENT`), возвраты (`ROLLED_BACK`), жалобы по шаблонам и экспорт в CSV
- 🛍️ **Управление товарами** — создание, редактирование, поднятие, восстановление и удаление лотов
- 🌟 **Отзывы и статистика** — фильтрация оценок, выручка, себестоимость, чистая прибыль и ROI % за 24 часа, неделю, месяц и всё время
- ⚡ **Автоматизация** — автоподнятие, автовосстановление проданных/истёкших, автоподтверждение, автовывод (СБП / Карта РФ / USDT), фильтры `Вкл/Искл`, `!команды`, чёрный список и ночной график работы
- 🌐 **Поддержка прокси и мультипрофилей** — быстрое переключение аккаунтов и HTTP-прокси
- 🧩 **Система модулей (плагинов)** — расширяемость через папку `modules/`

---

## ✨ Уникальные возможности WaveDesk

- 🏭 **Умный склад (Smart Warehouse)**
  - Загрузка ключей, аккаунтов (`login:pass`), ссылок/гифтов и промокодов **одной пачкой** (текст или `.txt` / `.csv`).
  - **Авто-расфасовка** по формату строки и тегам `[Название полки]` / `#тег`.
  - 🛡️ **Защита от дублей** — сверка и по полкам склада, и по журналу прошлых выдач (один ключ никогда не уйдёт двум покупателям).
  - ✉️ **Кастомные шаблоны выдачи** для каждой полки с переменными `{payload}`, `{buyer}`, `{deal_id}`, `{item}` и мульти-выдача (`x3`, `5 шт`).
  - 🛑 **Авто-стоп при 0 остатков** — бот не восстановит проданный лот с пустой полкой и может отправить уведомление покупателю.
  - 📥 **Журнал выдач** с живым поиском и экспортом в CSV.

- 📊 **Анализ рынка конкурентов (Market Spy)**
  - Кнопка **«Рынок»** на любом активном товаре показывает цены конкурентов, примерную позицию (`#1`, `#2`, `#3`), минимальную/медианную/среднюю цену и позволяет в **1 клик** применить рекомендованную цену.

- 💰 **Себестоимость, чистая прибыль и ROI %**
  - Для каждой полки склада задаётся себестоимость `1 шт.` — статистика автоматически вычитает затраты из выручки и считает чистую прибыль и **ROI %**.

- 🎮 **Безопасная Демо-песочница + 🎯 Пошаговые задачи**
  - Можно полностью проверить интерфейс, склад, симулятор сделок, чаты и анализ рынка **без ввода своих cookie**.
  - При первом открытии запускается краткий гид с выбором стиля и интерактивный тур, а кнопка **«Задачи»** в шапке предлагает **6 пошаговых практических сценариев** с подсказками **«Что сделать»** и **«Зачем это нужно»** и автоматическим зачётом каждого шага.

- 🩺 **Диагностика системы и 💾 безопасный бэкап**
  - Встроенная проверка папок данных, целостности конфигов/склада и подключения.
  - Экспорт и импорт резервной копии (`wavedesk_backup.json`) **без секретных cookie и токенов** — безопасно переносить настройки или делиться пресетами.

---

## 🎨 4 локальных стиля интерфейса

Переключаются в 1 клик прямо в шапке приложения (и на 2-м слайде первого запуска), без загрузки внешних ресурсов:

| Стиль | Особенности |
|---|---|
| 🔴 **Обсидиан** | Тёмное стекло, тонкие 1px-границы, мягкое алое свечение и контрастные кнопки |
| 🟡 **Терминал** | Графитовый трейдинг-интерфейс с золотым акцентом и точечной сеткой |
| 🔵 **Светлая** | Чистая светлая студийная палитра с мягкими тенями и синим акцентом |
| 🟢 **Изумруд** | Тёмная архитектурная сетка и изумрудный акцент |

---

## ⬇️ Установка (Windows — в 1 клик, без Python)

### Способ 1. Готовый `WaveDesk.exe` *(рекомендуется — ничего докачивать не нужно)*
1. Перейдите в раздел **[Releases](https://github.com/geimpleer/WaveDesk/releases/latest)** и скачайте файл **`WaveDesk.exe`**.
2. Положите его в любую отдельную папку (например, `C:\WaveDesk\`) — рядом с ним программа сама создаст папки настроек и склада (`bot_settings/`, `bot_data/`, `logs/`).
3. Дважды кликните **`WaveDesk.exe`** — откроется окно приложения. Python и дополнительные библиотеки устанавливать **не нужно**.

> 💡 *Примечание:* так как open-source сборка не имеет платной цифровой подписи Microsoft, Windows SmartScreen при первом запуске может показать окно «Система защитила ваш ПК» — нажмите **«Подробнее» → «Выполнить в любом случае»**. Если не доверяете `.exe`, всегда можно запустить открытый исходный код (Способ 2 ниже).

### Способ 2. Запуск из исходного кода *(для разработчиков)*
1. Установите **Python 3.12+** с [официального сайта](https://www.python.org/downloads/release/python-31210/) *(отметьте `Add Python to PATH`)*.
2. Скачайте исходный код (`Code → Download ZIP` или `git clone`) и распакуйте.
3. Запустите **`install.bat`** — создастся `venv`, установятся зависимости и ярлык **`WaveDesk`**.
4. Запускайте через ярлык или **`start_app.bat`**.

> 🎮 При первом открытии вы сможете выбрать стиль интерфейса и сразу попробовать всё в безопасном **Демо-режиме** без подключения аккаунта.

---

## 🕹️ Команды запуска

| Команда | Что делает |
|---|---|
| `start_app.bat` | 🚀 Обычный запуск окна WaveDesk |
| `python app.py` | 🖥️ Запуск приложения из консоли |
| `python app.py --demo` | 🎮 Быстрый запуск сразу в Демо-песочнице |
| `python app.py --no-window` | 🌐 Запуск только локального HTTP-сервера (порт выводится в консоль) |
| `python app.py --port 18420` | 🔌 Запуск на фиксированном локальном порту |
| `python build_exe.py` | 📦 Сборка автономного `dist/WaveDesk.exe` (PyInstaller, работает без Python) |
| `python tests/test_backend.py` | ✅ Запуск автотестов склада, API, ROI, анализа рынка и бэкапов |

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

- **100% локальная работа:** интерфейс обслуживается с `127.0.0.1`, внешние CDN и сторонние серверы не используются.
- **Защита личных данных:** папки `bot_settings/`, `bot_data/`, `logs/`, `runtime/` и ярлыки `*.lnk` исключены через `.gitignore`.
- **Чистые бэкапы:** экспорт `.json` намеренно исключает `cookies`, `proxy` и `user_agent`.
- **Дисклеймер:** WaveDesk — независимый open-source проект, распространяется «как есть» под лицензией MIT и не аффилирован с Playerok.

---

## 🔗 Ссылки и поддержка

- 📦 **GitHub:** [github.com/geimpleer/WaveDesk](https://github.com/geimpleer/WaveDesk)
- 📢 **Telegram-канал с обновлениями:** [t.me/Wawedesk](https://t.me/Wawedesk)
- 💬 **Telegram-чат (вопросы и идеи):** [t.me/wavedesk_chat](https://t.me/wavedesk_chat)
- ❤️ **Поддержать разработку (Boosty):** [boosty.to/imperial_nook](https://boosty.to/imperial_nook)
- 📄 **Лицензия:** [MIT License](LICENSE)
