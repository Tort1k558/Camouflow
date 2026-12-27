<p align="center"><a href="README.md">English</a> · <b>Русский</b></p>

<a href="https://camouflow.site/ru"><img src="images/hero-ru.webp" alt="CamouFlow: один раз показали задачу в браузере, дальше она повторяется на всех профилях" /></a>

<p align="center">
  <a href="https://github.com/Tort1k558/Camouflow/releases/latest"><img alt="Последний релиз" src="https://img.shields.io/github/v/release/Tort1k558/Camouflow?label=release&style=for-the-badge&color=18231c&labelColor=d1f366" /></a>
  <a href="https://github.com/Tort1k558/Camouflow/releases"><img alt="Скачивания" src="https://img.shields.io/github/downloads/Tort1k558/Camouflow/total?style=for-the-badge&color=18231c&labelColor=d1f366" /></a>
  <a href="LICENSE"><img alt="Лицензия MIT" src="https://img.shields.io/badge/license-MIT-18231c?style=for-the-badge&labelColor=d1f366" /></a>
</p>

<h3 align="center">
  <a href="https://github.com/Tort1k558/Camouflow/releases/latest">Скачать для Windows</a> ·
  <a href="https://camouflow.site/ru#try">Попробовать в браузере</a> ·
  <a href="https://camouflow.site/ru/docs">Документация</a> ·
  <a href="https://camouflow.site/ru/changelog">Что нового</a>
</h3>

CamouFlow — бесплатная программа, которая открывает отдельные браузерные профили и
повторяет в них ваши действия. Опишите задачу словами или запишите её мышкой, проверьте
шаги и запускайте на любом числе профилей. Модель нужна один раз, а не при каждом запуске.

## Три способа создать задачу

| Сказать | Показать | Собрать |
| --- | --- | --- |
| Напишите «собери названия и цены». Агент сделает это в браузере и сохранит ответ отдельным шагом. | Нажмите **Запись** и сделайте один раз. Клики, текст и выбор станут шагами, пароли — нет. | Расставьте шаги на карте: открыть, прочитать, сравнить, записать в файл. Для сложного есть шаг Python. |

![Сценарий слежения за ценой: открыть каталог, прочитать цену, сравнить со 100 и записать в файл](images/scenarios.webp)

CSS-селекторы писать не нужно: нажмите **Показать на странице** и щёлкните по нужному элементу.
Таблицы со страниц сохраняются в файлы, которые открывает Excel.

![Щёлкните по цене в браузере, и CamouFlow будет за ней следить](images/demo-price-ru.gif)

## Одна задача на всех профилях

![Одна задача выполнена на трёх профилях, повторяется каждые три часа и даёт одну таблицу](images/many-ru.webp)

- **Заполните один раз.** Отметьте профили и запустите. Ответы всех придут одной таблицей, Excel не нужен.
- **Пусть повторяется сама,** от раза в 15 минут до раза в сутки. CamouFlow скажет, когда ответ изменится: цена упала или в профиле вылетел вход.
- **Идёт ночью и после перезагрузки.** Переключатель не даёт компьютеру уснуть, а если пропадёт ваш интернет, задача дождётся его без ложной тревоги.

## Профили, которые не путаются

![Профили с метками, браузерами, прокси и состоянием](images/profiles.webp)

- **Всё возвращается.** Вкладки, cookies и вход на сайты остаются после закрытия и после сбоя.
- **Один и тот же посетитель.** Отпечаток, язык и часовой пояс не меняются и подходят стране прокси.
- **Сразу много.** Выделите профили, чтобы открыть, пометить, удалить или дать каждому свой прокси.
- **Случайно не потеряете.** Удалённый профиль можно восстановить 30 дней.
- **Расширения** из магазинов Chrome и Firefox, для всех профилей или для одного.
- **Переехать легко.** Один файл из AdsPower приносит имена, вход на сайты и прокси всех профилей; cookies из других браузеров берутся в JSON или cookies.txt.

Браузер выбирается для каждого профиля и при первом запуске скачивается сам:

| Браузер | Внутри | Что стоит знать |
| --- | --- | --- |
| **Glint** | Chromium 159 | Наша собственная сборка, самая свежая из трёх. Пока проверена на одном компьютере, с видеокартой AMD. Не для арендованного сервера без видеокарты: сайты это увидят |
| [Camoufox](https://github.com/daijro/camoucat) | Firefox 152 | Выбран для новых профилей |
| [CloakBrowser](https://github.com/CloakHQ/CloakBrowser) | Chromium 146 | Лучший выбор для сервера без видеокарты |

<table>
  <tr>
    <td width="50%"><img src="images/runs.webp" alt="Очередь запусков с результатами и ошибкой" /><br/><b>Очередь запусков.</b> До восьми браузеров сразу. Для неудачного шага сохраняются снимок экрана и причина.</td>
    <td width="50%"><img src="images/proxies.webp" alt="Список прокси со странами, скоростью и ошибками" /><br/><b>Прокси.</b> Страна, скорость и причина сбоя. Если прокси не работает, запуск остановится и не покажет ваш адрес.</td>
  </tr>
</table>

## Запуск за три минуты

1. [Скачайте](https://github.com/Tort1k558/Camouflow/releases/latest) файл с окончанием `-setup.exe` и запустите. Windows может предупредить, что программа не подписана: **Подробнее → Выполнить в любом случае**.
2. Нажмите **Далее**. Права администратора не нужны. Удобнее архив? Возьмите `-windows.zip` и распакуйте его до запуска.
3. Выберите, что хотите сделать: вести несколько аккаунтов или автоматизировать задачу. Браузер скачается один раз.

Не знаете, с чего начать? Установите [готовый сценарий](https://camouflow.site/ru/scenarios):
следить за ценой, сохранить таблицу, проверить сайт, найти фразу или узнать IP каждого профиля.

Программа на русском и английском, язык меняется в первом окне и в настройках.

## Из своего кода

Включите **Настройки → AI-агенты и локальный API**, и профиль откроется для Playwright или Puppeteer:

```python
import httpx
from playwright.sync_api import sync_playwright

api = httpx.Client(base_url="http://127.0.0.1:36120", headers={"Authorization": "Bearer KEY"}, timeout=180)
opened = api.post("/v1/profiles/open", json={"name": "Shop"}).json()

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp(opened["cdp"])
    page = browser.contexts[0].new_page()
    page.goto("https://example.com")
```

Так открываются профили на Chromium; профили Camoufox выполняют сценарии. Подробнее:
[Local API](docs/LOCAL_API.md), [CLI, MCP и n8n](docs/AI_WORKFLOWS.md#local-cli).

## Что важно знать

- **Пока только Windows.**
- **Незаметность не обещаем.** Каждый сайт проверяет по-своему. [Посмотрите, что видят сайты](https://camouflow.site/ru/check), в любом браузере и в своих профилях.
- **Данные остаются у вас.** Профили и cookies лежат на вашем диске. Содержимое страниц получает только выбранный вами AI-провайдер и только во время AI-задачи. Архивы профилей и traces не зашифрованы, храните их у себя.
- **Сервер необязателен** и нужен только командам. В этом репозитории его нет.

## Документация

[Справочник программы](docs/DESKTOP_REFERENCE.ru.md) · [AI-задачи](docs/AI_WORKFLOWS.ru.md) ·
[Шаги на Python](docs-site/docs/python-scripting.md) · [Движки](docs/ENGINES.ru.md) ·
[Облачные задачи](docs-site/docs/hosted-tasks.md) · [Командный центр](docs-site/docs/team-center.md)

<details>
<summary><b>Запустить или собрать из исходников</b></summary>

Windows, Python 3.12:

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

`build.bat` собирает программу в `dist\<build-id>\CamouFlow`. Для нашего движка Glint на
основе Chromium есть отдельная [инструкция](native/BUILDING.md).

</details>

## Участвовать

Расскажите, [что сломалось](https://github.com/Tort1k558/Camouflow/issues/new/choose), поделитесь
сценарием в [обсуждениях](https://github.com/Tort1k558/Camouflow/discussions) или почитайте,
[как помочь с кодом](CONTRIBUTING.ru.md). Если CamouFlow сэкономил вам время, звезда поможет другим его найти.

[Изменения](CHANGELOG.md) · [Безопасность](SECURITY.md) · [Правила сообщества](CODE_OF_CONDUCT.md) · [Лицензия MIT](LICENSE)
