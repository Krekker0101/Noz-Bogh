<div align="center">
  <img src="assets/bogi_noz_photo.png" width="150" alt="Боғи Ноз POS logo">
  <h1>Боғи Ноз POS</h1>
  <p><strong>Fast, offline restaurant point-of-sale software built with Python, PySide6, SQLite, and Excel.</strong></p>
  <p>
    Desktop POS for restaurant hall operations, kitchen workflow, payments, bilingual menus,<br>
    administration, backups, and live business reporting — with no browser or cloud dependency.
  </p>
  <br>
  <a href="#english"><strong>🇬🇧 &nbsp;English</strong></a>
  &nbsp;&nbsp;•&nbsp;&nbsp;
  <a href="#русская-версия"><strong>🇷🇺 &nbsp;Русский</strong></a>
  <br><br>
  <code>Python</code> · <code>PySide6 / Qt</code> · <code>SQLite</code> ·
  <code>Excel</code> · <code>Windows</code> · <code>Offline-first</code>
</div>

---

<a id="english"></a>

## English

### Overview

**Боғи Ноз POS** is a fast, fully local desktop restaurant POS system for Windows. It combines table management, order processing, a persistent kitchen workflow, cash and card payments, administration, and operational reporting in one native application.

The application is designed for restaurants, cafés, canteens, food courts, and other hospitality businesses that need reliable point-of-sale software without a permanent internet connection, browser, subscription, or external server. Tajik is the default interface language, with a complete Russian interface available instantly.

> **Deployment model:** one local workstation and one local SQLite database. The current version is not a cloud service or a multi-terminal synchronization server.

### Why Боғи Ноз POS

| Capability | What it provides |
|---|---|
| Offline-first operation | The hall, kitchen, payments, reports, and administration work without internet access. |
| Native desktop interface | A responsive Qt interface with a modern emerald visual system and lightweight transitions. |
| Bilingual workflow | Tajik by default, with a full Russian interface and bilingual menu data. |
| Reliable order lifecycle | An order stays attached to its table until payment closes it. |
| Persistent kitchen state | Items stop at **Ready / Омода** and remain there until the order is paid. |
| Exact financial calculations | Monetary values use scaled integers and decimal-safe conversion instead of binary `float` arithmetic. |
| Live reporting | Reports refresh immediately after relevant sales or data changes. |
| Excel interoperability | Menu data can be imported from Excel; reports are exported as structured `.xlsx` workbooks. |
| Local ownership of data | The database, backups, branding, and generated reports remain on the workstation. |

### Product capabilities

#### Hall and table management

- visual table grid with free and occupied states;
- configurable table names, order, and active state;
- one active order per table;
- tables with no paid orders are excluded from table reports and Excel exports;
- no misleading zero-value report rows.

#### Takeaway and delivery

- separate **Takeaway / Бо худ** and **Delivery / Расонидан** order types;
- multiple takeaway and delivery orders can remain active simultaneously;
- optional customer name, phone number, and order notes;
- a required delivery address for delivery orders;
- customer and delivery details are visible in the order, kitchen, history, reports, and Excel;
- external orders do not receive the dine-in service charge;
- incorrect or abandoned orders can be cancelled safely.

#### Menu and ordering

- Tajik and Russian dish names;
- category-based menu navigation;
- a built-in bilingual **Нӯшокиҳо / Drinks** category for water and other beverages;
- pinned items and a favorites filter;
- fast search in both supported languages;
- configurable price, unit, category, availability, and pinned state;
- support for portions, pieces, and weight-based quantities;
- smart weight ordering with 100–500 g presets, exact 10 g input, price per 100 g, and a live amount preview;
- duplicate-safe Excel re-import using the original item number.

#### Kitchen workflow

```text
New → Cooking → Ready → waiting for payment
```

- kitchen items are presented separately from the hall workflow;
- status changes are explicit and persistent;
- **Ready** is a terminal kitchen state and does not reset automatically;
- a ready card disappears only after the associated order is paid.
- when every item is ready, the hall table turns green, gently pulses and sways, and Windows announces the ready order once.

#### Payments and reports

- cash and card payment methods;
- configurable service percentage;
- responsive dashboard with KPI cards, revenue trend, order-type distribution, and recent orders;
- one period selector for today, the last 7 days, the last 30 days, or all time;
- the selected period is applied consistently to KPIs, charts, detail tables, history, and Excel export;
- breakdown by day, table, and order type;
- clickable order counts that open the complete order history;
- order opening time, payment time, table, payment method, amount, and item composition;
- immediate refresh after payment or relevant data changes;
- native Qt charts drawn only when needed, with no web view, polling loop, or heavyweight chart dependency;
- four-sheet Excel export:
  1. daily summary;
  2. table summary;
  3. summary by service type;
  4. detailed orders with customer and delivery data.

#### Administration and security

- normal POS operation does not require a code or password;
- the administration panel requires a username and password;
- administrators can change their own credentials;
- multiple administrator accounts can be created or disabled;
- the last active administrator cannot be disabled;
- passwords are stored as salted `scrypt` hashes and compared safely;
- administrative changes are recorded in a local audit log;
- configurable menu, categories, tables, service percentage, language, and branding;
- PNG, JPG, BMP, ICO, and WebP branding images are normalized and applied across the application;
- local SQLite backups can be created from the administration panel.

### Architecture

```text
┌─────────────────────────────────────────────────────────┐
│                 Native PySide6 / Qt UI                  │
│ Hall · Order · Kitchen · Reports · Settings · Admin    │
└───────────────────────────┬─────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────┐
│                    Service layer                        │
│ Orders · Pricing · Kitchen states · Reports · Import   │
└───────────────────────────┬─────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────┐
│                       SQLite                            │
│ WAL · foreign keys · transactions · indexes · backups  │
└─────────────────────────────────────────────────────────┘
```

The codebase separates presentation, business rules, persistence, localization, styling, and branding. SQLite runs with foreign-key enforcement, write-ahead logging, bounded busy waiting, explicit transactions, and indexed operational queries.

### Technology stack

| Area | Technology |
|---|---|
| Language | Python |
| Desktop UI | PySide6 / Qt 6 |
| Database | SQLite |
| Spreadsheet import/export | openpyxl |
| Password derivation | `hashlib.scrypt` |
| Windows packaging | PyInstaller |
| Automated verification | `unittest` |

### Quick start

#### 1. Clone and enter the project

```powershell
git clone <repository-url>
cd boghy_noz
```

#### 2. Create an isolated environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

#### 3. Run the application

```powershell
python run.py
```

On first launch, the application creates `data/bogi_noz.db`, initializes 12 tables, imports the supported menu workbook found in the project root, and opens in Tajik.

### Initial administrator

| Field | Initial value |
|---|---|
| Username | `admin` |
| Password | `admin` |

> **Security requirement:** change both values immediately after the first successful login. Open **Settings → Admin panel → Accounts**.

### Excel menu import

Place a compatible workbook containing the `База` sheet in the project root. The application detects it automatically on first launch. To run an explicit repeat import:

```powershell
python seed_menu.py "Боғи ноз (2).xlsx"
```

Existing items are updated by source number, so repeated imports do not create duplicates. The source workbook is not modified.

### Tests

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -q
```

The test suite covers money conversion, repeatable Excel import, categories and pinned items, order totals, immediate reporting, order history, per-table aggregation, empty-table filtering, kitchen state persistence, administrator accounts, backups, database integrity, and report export.

### Build a standalone Windows application

Install PyInstaller, then run:

```powershell
python -m pip install pyinstaller
python build.py
```

The distributable application is created at:

```text
dist/BogiNozPOS/BogiNozPOS.exe
```

The generated build runs locally without a separately installed Python interpreter. Keep the complete `BogiNozPOS` directory together when distributing the application.

To build the production Windows installer (NSIS 3 is required), run:

```powershell
python build_installer.py
```

The versioned installer is written to `dist/BogiNozPOS-1.2.3-Setup.exe`. It installs the application to `C:\BogiNozPOS` by default, creates Desktop and Start menu shortcuts for all users, and registers a safe uninstaller.

### Data and backups

| Path | Purpose |
|---|---|
| `data/bogi_noz.db` | Active local SQLite database |
| `data/backups/` | Timestamped database backups |
| `data/branding/logo.png` | Administrator-selected active logo |
| `assets/bogi_noz_photo.png` | Built-in transparent default logo |

Back up the complete `data` directory before moving an installation to another computer. Do not overwrite an active database with an older copy while the application is running.

Installed builds keep mutable data in `%ProgramData%\BogiNozPOS`; source and portable development runs keep it in the project `data` directory. The installer never packages an existing database or backup and the uninstaller preserves business data by default.

### Project structure

```text
boghy_noz/
├── app/
│   ├── __main__.py       # application bootstrap
│   ├── main_window.py    # shell, navigation, transitions
│   ├── pages.py          # hall, order, kitchen, reports, settings
│   ├── dialogs.py        # administration and order-history dialogs
│   ├── services.py       # business rules, reports, Excel workflows
│   ├── database.py       # schema, transactions, backups, security
│   ├── i18n.py           # Tajik and Russian localization
│   ├── branding.py       # default and administrator-defined branding
│   ├── style.py          # optimized Qt visual theme
│   └── menu_data.py      # menu normalization helpers
├── assets/               # bundled visual assets
├── tests/                # automated service and database tests
├── build.py              # Windows packaging entry point
├── build_installer.py    # clean, versioned NSIS installer build
├── build_installer.nsi   # Windows installation and uninstall rules
├── seed_menu.py          # explicit Excel menu import
├── run.py                # development entry point
└── requirements.txt      # runtime dependencies
```

### Operational notes

- This version is intended for a trusted local workstation.
- Regular hall, kitchen, and payment work is intentionally available without staff login.
- Administration remains credential-protected.
- The application does not send restaurant data to an external service.
- For multi-terminal operation, centralized inventory, fiscal hardware, cloud synchronization, or remote management, an additional server integration layer would be required.

<div align="right">
  <a href="#русская-версия"><strong>Read in Russian →</strong></a>
</div>

---

<a id="русская-версия"></a>

## Русская версия

### О проекте

**Боғи Ноз POS** — быстрая полностью локальная ресторанная POS-система для Windows. В одном нативном приложении объединены управление столами, оформление заказов, стабильный рабочий процесс кухни, оплата, администрирование и оперативная отчётность.

Система подходит ресторанам, кафе, столовым, фуд-кортам и другим заведениям общественного питания, которым нужна надёжная кассовая программа без постоянного интернета, браузера, подписки и внешнего сервера. По умолчанию используется таджикский язык; полный русский интерфейс включается одним нажатием.

> **Модель развёртывания:** один локальный компьютер и одна локальная база SQLite. Текущая версия не является облачным сервисом или сервером синхронизации нескольких терминалов.

### Почему Боғи Ноз POS

| Возможность | Что она даёт |
|---|---|
| Полностью локальная работа | Зал, кухня, оплата, отчёты и администрирование работают без интернета. |
| Нативный интерфейс | Быстрый Qt-интерфейс с современной изумрудной темой и лёгкими переходами. |
| Два языка | Таджикский по умолчанию, полный русский интерфейс и двуязычное меню. |
| Надёжный жизненный цикл заказа | Заказ остаётся связан со столом до завершения оплаты. |
| Стабильный статус кухни | Позиция останавливается на статусе **Омода / Готово** и ждёт оплаты. |
| Точные денежные расчёты | Суммы рассчитываются целыми минимальными единицами без ошибок двоичного `float`. |
| Живые отчёты | Показатели обновляются сразу после оплаты или значимого изменения данных. |
| Работа с Excel | Меню импортируется из Excel, а отчёты экспортируются в структурированный `.xlsx`. |
| Владение своими данными | База, резервные копии, логотип и отчёты остаются на компьютере заведения. |

### Возможности продукта

#### Зал и столы

- визуальная сетка столов со статусами «свободен» и «занят»;
- настройка названий, порядка и активности столов;
- один активный заказ на каждый стол;
- столы без оплаченных заказов не попадают в отчёты и Excel;
- отсутствие бесполезных строк с нулевыми показателями.

#### Заказы с собой и доставка

- отдельные типы заказов **Бо худ / С собой** и **Расонидан / Доставка**;
- одновременно может быть открыто несколько заказов каждого типа;
- имя клиента, телефон и комментарий к заказу;
- обязательный адрес для доставки;
- данные клиента и доставки видны в заказе, на кухне, в истории, отчётах и Excel;
- для внешних заказов не начисляется обслуживание стола;
- ошибочный или оставленный заказ можно безопасно отменить.

#### Меню и заказы

- названия блюд на таджикском и русском языках;
- разделение меню по категориям;
- встроенная двуязычная категория **Нӯшокиҳо / Напитки** для воды и других напитков;
- закреплённые позиции и фильтр избранного;
- быстрый поиск на обоих языках;
- настройка цены, единицы измерения, категории, доступности и закрепления;
- поддержка порций, штук и весовых позиций;
- умный ввод веса: пресеты 100–500 г, точное изменение с шагом 10 г, цена за 100 г и мгновенный расчёт суммы;
- безопасный повторный импорт Excel по исходному номеру позиции.

#### Кухня

```text
Новый → Готовится → Готов → ожидание оплаты
```

- кухонные позиции вынесены в отдельный рабочий экран;
- каждое изменение статуса выполняется явно и сохраняется;
- статус **Готово** является конечным кухонным статусом и самопроизвольно не сбрасывается;
- готовая карточка исчезает только после оплаты связанного заказа.
- когда готовы все позиции, карточка стола в зале становится зелёной, мягко пульсирует и покачивается, а Windows один раз озвучивает готовность заказа.

#### Оплата и отчётность

- наличная и безналичная оплата;
- настраиваемый процент обслуживания;
- адаптивный дашборд с KPI-карточками, динамикой выручки, распределением типов заказов и последними заказами;
- единый выбор периода: сегодня, последние 7 дней, последние 30 дней или всё время;
- выбранный период одинаково применяется к KPI, графикам, подробным таблицам, истории и экспорту Excel;
- сводки по дням, столам и типам заказов;
- нажатие на количество заказов открывает полную историю;
- время открытия и оплаты, стол, способ оплаты, сумма и состав заказа;
- моментальное обновление после оплаты или изменения данных;
- нативные графики Qt перерисовываются только при необходимости — без WebView, циклического опроса и тяжёлых библиотек;
- экспорт Excel с четырьмя листами:
  1. сводка по дням;
  2. сводка по столам;
  3. сводка по типам обслуживания;
  4. подробные заказы с данными клиента и доставки.

#### Администрирование и безопасность

- обычная работа в POS не требует кода или пароля;
- вход в админ-панель защищён логином и паролем;
- администратор может изменить собственные данные входа;
- можно создавать и отключать дополнительные аккаунты;
- последний активный администратор защищён от отключения;
- пароли хранятся как `scrypt`-хеши с индивидуальной солью и безопасным сравнением;
- административные изменения записываются в локальный журнал аудита;
- настройка меню, категорий, столов, процента обслуживания, языка и оформления;
- изображения PNG, JPG, BMP, ICO и WebP нормализуются и применяются во всём приложении;
- резервная копия SQLite создаётся прямо из админ-панели.

### Архитектура

```text
┌─────────────────────────────────────────────────────────┐
│              Нативный интерфейс PySide6 / Qt           │
│ Зал · Заказ · Кухня · Отчёты · Настройки · Админка    │
└───────────────────────────┬─────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────┐
│                    Сервисный слой                       │
│ Заказы · Расчёты · Статусы кухни · Отчёты · Импорт    │
└───────────────────────────┬─────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────┐
│                       SQLite                            │
│ WAL · внешние ключи · транзакции · индексы · бэкапы   │
└─────────────────────────────────────────────────────────┘
```

Код разделяет интерфейс, бизнес-правила, хранение данных, локализацию, оформление и брендинг. SQLite работает с контролем внешних ключей, журналом WAL, ограниченным ожиданием блокировки, явными транзакциями и индексами для рабочих запросов.

### Технологии

| Область | Технология |
|---|---|
| Язык | Python |
| Интерфейс | PySide6 / Qt 6 |
| База данных | SQLite |
| Импорт и экспорт таблиц | openpyxl |
| Защита паролей | `hashlib.scrypt` |
| Сборка для Windows | PyInstaller |
| Автоматическая проверка | `unittest` |

### Быстрый запуск

#### 1. Клонируйте репозиторий

```powershell
git clone <repository-url>
cd boghy_noz
```

#### 2. Создайте виртуальное окружение

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

#### 3. Запустите приложение

```powershell
python run.py
```

При первом запуске программа создаёт `data/bogi_noz.db`, добавляет 12 столов, импортирует поддерживаемый файл меню из корня проекта и открывается на таджикском языке.

### Начальный администратор

| Поле | Начальное значение |
|---|---|
| Логин | `admin` |
| Пароль | `admin` |

> **Требование безопасности:** сразу после первого успешного входа измените логин и пароль в разделе **Настройки → Админ-панель → Аккаунты**.

### Импорт меню из Excel

Поместите совместимый файл с листом `База` в корень проекта. При первом запуске приложение найдёт его автоматически. Для явного повторного импорта выполните:

```powershell
python seed_menu.py "Боғи ноз (2).xlsx"
```

Существующие позиции обновляются по исходному номеру, поэтому повторный импорт не создаёт дубликаты. Исходный файл Excel не изменяется.

### Тестирование

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -q
```

Тесты проверяют денежные расчёты, повторный импорт Excel, категории и закреплённые позиции, суммы заказов, моментальное появление продаж в отчётах, историю заказов, агрегацию по столам, исключение пустых столов, сохранение кухонного статуса, аккаунты администраторов, резервное копирование, целостность базы и экспорт отчётов.

### Автономная сборка для Windows

Установите PyInstaller и запустите сборку:

```powershell
python -m pip install pyinstaller
python build.py
```

Готовое приложение появится по адресу:

```text
dist/BogiNozPOS/BogiNozPOS.exe
```

Сборка работает без отдельно установленного Python. При переносе сохраняйте весь каталог `BogiNozPOS`, а не только `.exe`.

Для создания готового установщика Windows (требуется NSIS 3) выполните:

```powershell
python build_installer.py
```

Версионный установщик будет создан в `dist/BogiNozPOS-1.2.3-Setup.exe`. По умолчанию он устанавливает программу в `C:\BogiNozPOS`, создаёт ярлыки на рабочем столе и в меню «Пуск» для всех пользователей и регистрирует безопасное удаление.

### Данные и резервные копии

| Путь | Назначение |
|---|---|
| `data/bogi_noz.db` | Рабочая локальная база SQLite |
| `data/backups/` | Резервные копии базы с отметкой времени |
| `data/branding/logo.png` | Логотип, выбранный администратором |
| `assets/bogi_noz_photo.png` | Встроенный стандартный логотип с прозрачным фоном |

Перед переносом установки на другой компьютер сохраните весь каталог `data`. Не заменяйте рабочую базу старой копией, пока приложение запущено.

Установленная версия хранит изменяемые данные в `%ProgramData%\BogiNozPOS`; запуск из исходников и portable-сборка используют каталог `data` проекта. Установщик никогда не включает существующую рабочую базу или резервные копии, а удаление программы по умолчанию сохраняет бизнес-данные.

### Структура проекта

```text
boghy_noz/
├── app/
│   ├── __main__.py       # запуск приложения
│   ├── main_window.py    # оболочка, навигация и переходы
│   ├── pages.py          # зал, заказ, кухня, отчёты и настройки
│   ├── dialogs.py        # админ-панель и история заказов
│   ├── services.py       # бизнес-правила, отчёты и Excel
│   ├── database.py       # схема, транзакции, бэкапы и безопасность
│   ├── i18n.py           # таджикская и русская локализация
│   ├── branding.py       # стандартное и пользовательское оформление
│   ├── style.py          # оптимизированная визуальная тема Qt
│   └── menu_data.py      # нормализация данных меню
├── assets/               # встроенные графические ресурсы
├── tests/                # автоматические тесты сервисов и базы
├── build.py              # сборка Windows-приложения
├── build_installer.py    # чистая версионная сборка NSIS-установщика
├── build_installer.nsi   # правила установки и удаления Windows
├── seed_menu.py          # явный импорт меню из Excel
├── run.py                # запуск из исходного кода
└── requirements.txt      # зависимости приложения
```

### Эксплуатационные ограничения

- Текущая версия рассчитана на доверенный локальный компьютер.
- Работа с залом, кухней и оплатой намеренно доступна без входа сотрудника.
- Административные функции защищены отдельной авторизацией.
- Приложение не отправляет данные ресторана во внешние сервисы.
- Для нескольких терминалов, централизованного склада, фискального оборудования, облачной синхронизации или удалённого управления потребуется дополнительный серверный интеграционный слой.

<div align="right">
  <a href="#english"><strong>← Read in English</strong></a>
</div>
