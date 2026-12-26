# Update Rollback Runbook

## Before update

1. Сделать backup:

```bash
bash scripts/backup.sh
```

2. Зафиксировать текущие images:

```bash
docker compose --env-file .env -f compose/openwebui.compose.yml images
```

Для PRD-0 image должен быть pinned в `.env`, например:

```text
OPENWEBUI_IMAGE=ghcr.io/open-webui/open-webui:v0.9.6
```

Не использовать `:main` для пилота без явного решения: официальный OpenWebUI guidance предупреждает, что `:main` является floating/development-like tag и может принести breaking changes.

3. Проверить текущий smoke и hardening:

```bash
bash scripts/network-hardening-check.sh
bash scripts/smoke-test.sh --strict-tls
```

4. Зафиксировать primary/secondary provider и model ids без секретов.

## Update

```bash
docker compose --env-file .env -f compose/openwebui.compose.yml pull
docker compose --env-file .env -f compose/openwebui.compose.yml up -d
bash scripts/smoke-test.sh --strict-tls
```

После update выполнить smoke, provider check и короткий пользовательский тест.

## Rollback

Для PRD-0 предпочтительно rollback через pinned image tag в `.env`:

```text
OPENWEBUI_IMAGE=ghcr.io/open-webui/open-webui:<previous-tag>
TRAEFIK_IMAGE=traefik:<previous-tag>
```

Затем:

```bash
docker compose --env-file .env -f compose/openwebui.compose.yml up -d
```

Если данные повреждены, восстановить backup по [BACKUP_RESTORE_RUNBOOK.md](BACKUP_RESTORE_RUNBOOK.md).

После rollback проверить:

```bash
bash scripts/network-hardening-check.sh
bash scripts/smoke-test.sh --strict-tls
```

И вручную проверить LLM-ответ хотя бы от одного provider.

## Защищённый маршрут через Gateway и Detector

Выпуск анонимизации и включение на рабочем портале согласуются отдельно.
Для выбранной версии зафиксируйте Git SHA, образы и bind mounts Gateway, WebUI и
Office, селекторы systemd Detector, пакеты, веса и защищённую конфигурацию.
Свяжите результаты сборки и обязательного `active-ci` с этим Git SHA.
Используйте существующие инструкции [Detector](../../deploy/anonymizer/README.md#native-layout-and-installation)
и [поставки Gateway](../../deploy/litellm-anonymizer/README.md#source-delivery-and-post-write-rollback).

1. Перед сменой версии приостановите новые операции на затронутом защищённом
   маршруте. Установите исход активных вызовов и побочных действий, сохраните
   разрешённый частичный ответ и подписанные сохранённые данные. Запрос с
   неизвестным исходом оставьте на сверку по существующему учёту.
2. Сначала обновите Detector штатным systemd и проверьте через фактический
   Gateway аутентифицированный HTTPS и ответ `/analyze` в прежнем режиме.
   Затем обновите Gateway, который запрашивает `public_occurrences` для текста.
   При смене общего формата одновременно выберите совместимые чтение и запись
   в Gateway, WebUI и Office согласно их таблице монтирований. Проверьте
   запрос текста с выдачей публичных диапазонов и прежнюю обработку JSON-ключей.
   До проверки совместимой версии Detector не допускайте запросы с `public_occurrences`.
3. Для безопасной паузы прекратите допуск новых вызовов защищённого маршрута
   у его существующего владельца. Для выделенного Gateway используйте
   `docker compose stop <gateway-service>` в том же проекте и с теми же
   Compose-файлами. Оставьте обязательный Guard и доступ к сохранённой
   истории и готовому Word по прежним ACL. При закрытом маршруте подтвердите
   ноль внешних вызовов на защищённом чате, включая новый alias, retry и
   fallback. Если сохранённый чат должен продолжаться
   во время паузы, ему нужен действующий защищённый маршрут. Сохраните
   полученные снимки и метки для восстановления после возврата сервиса.
4. При откате сначала верните квалифицированные Gateway и связанные читатели,
   которые умеют читать уже записанные receipt и checkpoint. Затем, при
   необходимости, верните прежний Detector через его systemd-селекторы.
   Сохраните актуальные БД, Files, ACL, ключи привязок и историю списаний.
   В ранее сохранённом чате и чате с записями после обновления проверьте
   продолжение после перезапуска, точную версию Word и SHA скачанного
   файла. При несовместимости сохраняйте данные и держите затронутый маршрут
   закрытым до восстановления совместимого читателя.
   [Граница совместимости при откате](../../deploy/litellm-anonymizer/README.md#rollback-boundary-after-post-cutover-writes)

### Что подтвердить на выбранной версии

- Сверьте фактическую цепочку Gateway → HTTPS-вход → Detector и проверку
  сертификата на каждом переходе. Проверка 2 декабря подтвердила TLS из Gateway,
  отказ с неверным CA и восстановление после перезапуска для прежней версии.
  В закрытой операторской записи зафиксируйте проверку TLS на участке вход →
  Detector и до **16.02.2027** укажите ответственного за продление сертификата
  Detector. [TLS и GATE](../../deploy/anonymizer/README.md#tls-gate-and-direct-gateway-requests)
- Сохраните уже принятую проверку изоляции для совпадающих кода и условий.
  На затронутой границе сверяйте фактический вход провайдера и восстановленный
  ответ для разных сотрудников, чатов и веток, двух параллельных субагентов
  в обоих порядках завершения, Knowledge, поздних точных повторов и последней версии среди более 32 файлов.
  Учтите потерю памяти, текущий состав моделей, отказ Detector и продолжение.
- Свяжите usage и однократное закрытие бюджета с записями БД для Chat
  Completions и Responses, с потоком и без, включая отказ, делегирование, Stop,
  повторную отмену и обёрнутый поток. Проверьте единичный внешний вызов,
  разрешённый частичный ответ и сохранение честного неизвестного расхода.
  [Контракт учёта #630](https://github.com/Kwentin3/corp-openweb-ui/issues/630)
- На сравнимых условиях проверьте API p95 ≤2 с на 5 тыс. символов и ≤10 с на
  25 тыс. На HOME с имитатором каждый сотрудник в защищённом режиме 3 × 6
  получает открываемый Word до 4:30. Скачивание подтверждает доступность файла.
  В отдельной браузерной проверке содержательный ответ на короткий вопрос
  приходит до ссылки и за ≤5 с. Сохраните время каждого и всей серии в обоих
  режимах. Время живого сценария с внешней моделью укажите отдельно.
  [Критерии #654](https://github.com/Kwentin3/corp-openweb-ui/issues/654#issuecomment-8093066225) · [Решение владельца](https://github.com/Kwentin3/corp-openweb-ui/issues/654#issuecomment-8093247395)

## Rule

Не обновлять и не откатывать во время пользовательского пилота без backup и понятного окна работ.
