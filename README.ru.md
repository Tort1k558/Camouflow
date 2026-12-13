<p align="center">
  <img src="images/logo.svg" width="84" alt="CamouFlow" />
</p>

<h1 align="center">CamouFlow</h1>

<p align="center"><a href="README.md">English</a> · <b>Русский</b></p>

<p align="center">
  <b>Опишите задачу в браузере один раз. Проверьте. Повторяйте на всех профилях.</b><br/>
  Открытое desktop-приложение: изолированные браузерные профили со встроенным
  AI-агентом, записью действий, визуальным редактором сценариев и очередью запусков.
</p>

<p align="center">
  <a href="https://github.com/Tort1k558/Camouflow/releases/latest"><img alt="Последний релиз" src="https://img.shields.io/github/v/release/Tort1k558/Camouflow?label=release&color=202820&labelColor=d1f366" /></a>
  <a href="https://github.com/Tort1k558/Camouflow/releases"><img alt="Скачивания" src="https://img.shields.io/github/downloads/Tort1k558/Camouflow/total?color=202820&labelColor=d1f366" /></a>
  <img alt="Windows" src="https://img.shields.io/badge/platform-Windows-202820?labelColor=d1f366" />
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-202820?labelColor=d1f366" /></a>
</p>

<p align="center">
  <a href="https://github.com/Tort1k558/Camouflow/releases/latest"><b>Скачать для Windows</b></a> ·
  <a href="https://camouflow.site/docs">Документация</a> ·
  <a href="docs/AI_WORKFLOWS.ru.md">Быстрый старт AI</a> ·
  <a href="CHANGELOG.md">Изменения</a>
</p>

![AI-задача извлекла каталог, результат проверен и сохранён как повторяемый сценарий](images/ai-workflow-demo.png)

## Как это работает

| 1. Описать | 2. Проверить | 3. Повторять |
| --- | --- | --- |
| Напишите задачу словами или нажмите **Record** и выполните её один раз вручную. | Посмотрите каждое действие, извлечённую таблицу и её источники; поправьте шаги на холсте. | Запускайте сохранённый сценарий на выбранных профилях из очереди — без нового обращения к модели. |

AI-агент работает с любым OpenAI-совместимым провайдером, включая локальную модель
в Ollama. Сценарий, сохранённый из AI-задачи, — это обычные шаги: он каждый раз
выполняется одинаково и не тратит токены.

[Запись UI-демо](images/ai-workflow-demo.gif) · [Быстрый старт AI](docs/AI_WORKFLOWS.ru.md) ·
[CLI / MCP / n8n](docs/AI_WORKFLOWS.md#local-cli)

> Успех от модели не равен проверенному replay. Содержимое страниц передаётся
> выбранному AI-провайдеру; исключение редактируемых полей не скрывает все секреты.

## Что внутри

| Работа с профилями | Визуальные сценарии |
| :---: | :---: |
| ![Постоянные профили, теги и настройки](images/profiles.png) | ![Визуальный редактор сценариев](images/scenarios.png) |
| Отдельные сессии, настройки движка и назначения прокси. | Действия со связями «успех / ошибка». |

| Возможность | Что вы получаете |
| --- | --- |
| **AI-задача → сценарий** | Опишите извлечение или навигацию, подтвердите действия, сохраните результат как сценарий с параметрами. |
| **Запись действий** | Клики, ввод и переходы в профиле Camoufox записываются как редактируемые шаги. |
| **Визуальный редактор** | Холст с узлами, ветками «успех / ошибка», переменными, вкладками, выводом в файл и шагом Python. |
| **Очередь и отладка** | От 1 до 8 параллельных запусков, по одному на профиль; пошаговый разбор ошибки; скриншоты и Playwright traces. |
| **Профили** | Постоянные сессии, теги, настройки движка для каждого профиля; без лимита, хранятся на вашем диске. |
| **Пулы прокси** | Импорт, проверка здоровья, назначение пула; недоступный прокси останавливает запуск, а не переключает на прямую сеть. |
| **Backup & restore** | Архивы профилей с контрольными суммами; восстановление с новой идентичностью. |
| **Командный сервер — опционально** | Поручения, связанные запуски и общие пулы через приватный сервер. Локальный режим работает без аккаунта. |

## Чем это отличается от менеджера профилей

Большинство открытых антидетект-инструментов управляют профилями и отдают API или
MCP-сервер внешнему скрипту или агенту. В CamouFlow автоматизация находится внутри
приложения.

| | Типичный менеджер профилей | CamouFlow |
| --- | --- | --- |
| Профили, прокси, отпечатки | Есть | Есть, на Camoufox и CloakBrowser |
| AI | Внешний агент через MCP | Встроенный агент; результат сохраняется как повторяемый сценарий |
| Автоматизация без кода | Редко | Запись действий и холст с узлами |
| Запуск на многих профилях | Свой скрипт | Встроенная очередь с историей, скриншотами и traces |
| Платформы | Часто Windows, macOS, Linux | **Пока только Windows** |

Собственный движок отпечатков в стабильном приложении CamouFlow не делает: профили
работают на [Camoufox](https://github.com/daijro/camoucat) и
[CloakBrowser](https://github.com/CloakHQ/CloakBrowser). Подробности о движках и об
экспериментальном форке Glint — в [docs/ENGINES.ru.md](docs/ENGINES.ru.md).

## Начать работу

**[Скачать Windows-приложение](https://github.com/Tort1k558/Camouflow/releases/latest)** →
распаковать → запустить `CamouFlow.exe`. Движки загружаются при первом запуске.
Локальный режим не требует входа на сервер.

<details>
<summary>Запуск из исходников · Windows, Python 3.12</summary>

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

Сборка приложения: `build.bat`.
Результат: `dist\<build-id>\CamouFlow\CamouFlow.exe`.
Для Glint есть отдельная [инструкция сборки Chromium](native/BUILDING.md).

</details>

## Подробнее

[Справочник приложения](docs/DESKTOP_REFERENCE.ru.md) ·
[Облачные задачи](docs-site/docs/hosted-tasks.md) ·
[Командный центр](docs-site/docs/team-center.md) ·
[Python-сценарии](docs-site/docs/python-scripting.md) ·
[API](https://camouflow.site/api) · [Изменения](CHANGELOG.md)

<details>
<summary>Управление прокси и обзор рабочего пространства</summary>

| Пулы прокси | Обзор |
| :---: | :---: |
| ![Пулы прокси и проверки здоровья](images/proxies.png) | ![Обзор рабочего пространства](images/dashboard.png) |

</details>

**Local-first, не sandbox:** профили и данные хранятся локально; облачные функции
и выбранные AI-провайдеры имеют отдельные потоки данных. Архивы, traces и файлы
сессий храните приватно. Опциональный сервер не входит в этот репозиторий.

[Участие в разработке](CONTRIBUTING.ru.md) · [Сообщить о баге](https://github.com/Tort1k558/Camouflow/issues/new/choose) ·
[Правила сообщества](CODE_OF_CONDUCT.md) · [Безопасность](SECURITY.md) · [Лицензия MIT](LICENSE)
