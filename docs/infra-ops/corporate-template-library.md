# Корпоративные DOCX-шаблоны через native Skills и Knowledge

Инструкция сохраняет evidence пилота OpenWebUI 0.12.2 из
[PR #581](https://github.com/Kwentin3/corp-openweb-ui/pull/581) и описывает кандидат
единого native-маршрута от 07.11.2026. Кандидат должен работать из обычного чата
с любой квалифицированной для целевой роли текстовой моделью, сохраняя выбранный lead.
Профили **«Корпоративные документы»** и **«Подготовка корпоративных шаблонов»**
становятся необязательными presets. Новая сквозная приёмка актуального каталога
моделей и ролей ещё не завершена; прежний пилот не доказывает этот охват.

Обычный DOCX/XLSX/PPTX или приложенная форма использует общий Office workflow.
Корпоративный сценарий отдельно проходит подготовку DOCX, согласование полей,
явную административную публикацию, обнаружение другим пользователем и заполнение
копии по опубликованному Skill. Само слово «шаблон» не выбирает этот сценарий.

Целевая конфигурация: постоянная библиотека доступна на чтение всем сотрудникам;
публиковать в неё могут только администраторы. Роли и группы технической QA-проверки
не определяют бизнес-права библиотеки.

С 16.11.2026 сотрудникам разрешена подготовка собственных корпоративных шаблонов:
`corporate-template-authoring` получает native `user:*` READ, а штатное разрешение
`workspace.skills` включено для создания личных инструкций. Черновик DOCX и Skill
остаются частными; `sharing.skills`, `sharing.public_skills`, публикационный Tool
и WRITE общей библиотеки этим изменением не открываются. Администратор проверяет
черновик и отдельно публикует его. Отсутствие публикационного Tool у сотрудника
не должно останавливать подготовку и выдачу личного черновика.

## Проверенный срез на 30 октября 2026

Принят один DOCX-шаблон договора разовых работ с одной позицией спецификации:
71 поле, 42 группы входных данных, 27 групп с повторениями. Проверены подготовка
и явная публикация из авторского чата, поиск другим пользователем без вложения
или выбора Skill, сбор данных, передача полного Skill и фактов Terra/OfficeCLI
и скачивание заполненной копии через обычный UI. Точные скачанные байты прошли
сверку XML, всех значений и оформления; Microsoft Word сохранил значения после
обновления полей. Все четыре страницы проверены визуально.

Полное заполнение проверялось на отдельных QA-пользователях. После переноса в
постоянную библиотеку **«Корпоративные шаблоны»** проверены идентичность оригинала
и настроек, штатные права и поиск из обычного чата сотрудника. Полное заполнение
на постоянном alias повторно не запускалось. Чтение доступно сотрудникам,
публикация и изменение библиотеки — администраторам; неавторизованный доступ
отклоняется. 32 тестовых ресурса удалены, capture выключен, все 24 референса
сохранены без изменений. Частные документы и диагностические payloads в Git
не включены.

Ограничение: индивидуальные страницы предпросмотра OfficeCLI могут расходиться
с его монтажом и Microsoft Word по пагинации и колонтитулам. Renderer не
исправлялся; принята именно скачанная копия, проверенная в Word оператором.
У worker нет Word runtime. Другие шаблоны, несколько позиций спецификации
и юридическая корректность этой проверкой не принимаются.

## Кандидат #623: штатная история дочернего Office-чата

В `officecli_auto_attach_filter.py` предусмотрена valve
`native_corporate_delegation=false`. Она **выключена по умолчанию**; изменение
исходника не переключает портал. Включённый кандидат сохраняет существующий
корпоративный Tool `corporate_document_delegation`, его `run_sub_agent` schema,
проверку Tasks и выбор одного прочитанного опубликованного шаблона, но передаёт
исполнение штатному `open_webui.utils.subagents.delegate(background=False)`.
Community loop в этой ветке не вызывается. Новый патч ядра, provider client,
цикл инструментов или писатель истории для этого не требуются.

Граница владельцев: существующая valve Tool `DEFAULT_MODEL` выбирает worker;
native Workspace Model владеет его инструкциями, параметрами, Tools и default
features; native Skills/ACL загружают полный проверенный snapshot выбранного
шаблона; штатные `delegate` и `main` создают дочерние chat/user/assistant IDs,
исполняют инструменты и сохраняют историю в Chats/SQLite. Существующий
`employee_budget_cost` заново проверяет native child и подписанный root capsule;
адаптер не выбирает плательщика и не переносит финансовый token родителя.

Родительские собранные инструкции, params, Tools и клиентские tool servers не
становятся настройками worker. Передаются task с согласованными фактами,
выбранный Skill ID и его прочитанная версия, явные доступные вложения, variables
и подписанный root capsule. Native main заново применяет инструкции/params
worker и native проверки доступа. Полный текст Skill в `prompt` отклоняется:
передавать его ID и факты; полный snapshot один раз загружает native Skills.
При включённой существующей `anonymizer_workflow` тот же Office Filter передаёт
свою инструкцию обезличенного макета и локальной финализации дочернему чату.
Наличие этой инструкции само по себе не доказывает gateway/Office E2E.

Read-only срез 03.12.2026 подтвердил активный `corporate-office-worker` на
`gpt-6.1-terra`, его системную инструкцию OfficeCLI, `max_tokens=6000`,
`toolIds=["server:officecli"]`, `filterIds=["employee_budget_cost"]` и native
default feature `web_search`. `corporate-template-author` сохраняет отдельный
авторский маршрут и публикационные права. В native Config этого среза
`subagents.max_iterations=30`, `max_concurrent=20`, `max_output=30000`,
background выключен; прежний community `MAX_ITERATIONS=12` не переносится в
новый loop. При rollout лимиты согласуют обычной native Config отдельно,
временных глобальных переключений на время запроса нет.

Проверки адаптации находятся в
`deploy/openwebui-functions/tests/test_officecli_auto_attach_filter.py`.
`prove_native_office_delegate.py` предназначен только для изолированного
закреплённого образа с отдельной SQLite: реальны Filter/Models/Skills/ACL/
подпись/root/native child/main/history, provider и Office IO фиксированы.
04.12.2026 этот изолированный proof прошёл 40 проверок на образе
`sha256:6dc14aa93b9438195352ccd78b90391f45c540a319539f599abdf7fd16d602ab`.
Native selector воспроизводит актуальный для `gpt-6.1-terra` Responses API,
`stream=true`; проверен фактический provider payload после штатного conversion:
инструкции worker в `input` с ролью `developer`, полный pinned Skill один раз,
только разрешённый профильный Office Tool и `max_output_tokens=6000`.
Обычный `role=user` прошёл native Model/connection ACL; foreground child получил
отдельные IDs, сохранил принятый tool result в Chats и SQLite и вернул результат
родителю. Отдельный фиксированный HTTP 503 сохранил terminal child error в SQLite,
вернул штатную ошибку родителю и не выполнил Office effect. Проверены одинаковый
actor/root, pin, вложения, отсутствие родительских overrides и закрытие streams.
Runtime main SHA-256 совпал с read-only source-срезом:
`72b5a4e804ea01930df40e56fa75b904c93601d952f197508ceb70b81feadbf3`.
Контейнер и его staging удалены, адресная проверка остатков пуста.
Это не проверка gateway receipts, платной модели, содержимого DOCX, скачивания
файла или браузерная приёмка. До включения остаётся квалификация всего
пользовательского Office-сценария и защиты на действительном gateway.

Удалить адаптацию можно, когда штатный builtin `delegate_task` поддержит
административно выбранный профиль worker и эквивалентную ограниченную передачу
проверенного контекста. Откат candidate valve возвращает прежний community
путь только для новых вызовов; созданные дочерние Chats остаются у native owner.

## Владельцы и поставляемые компоненты

- Native Skill хранит назначение шаблона, описание для поиска, группы входных
  данных, карту полей, правила заполнения и проверки. В нём только `SKILL.md`.
- Native Files/Storage хранит отдельный оригинальный DOCX. Knowledge связывает
  его точный File ID с читателями через штатные access grants.
- [Авторский Skill](../../deploy/openwebui-skills/corporate-template-authoring.md)
  описывает подготовку и согласование документа средствами OfficeCLI.
- [Publication Tool](../../deploy/openwebui-tools/corporate_templates.py) имеет
  одну операцию `publish_template(skill_id, file_id)`: связывает существующий
  файл с настроенной Knowledge и публикует инструкцию для её READ-аудитории.
  Он не копирует бинарный файл и не хранит собственный реестр.
- [Native model export](../../deploy/openwebui-tools/corporate_template_models.json)
  сохраняет необязательные авторский/ведущий presets и фиксированный Terra worker
  для OfficeCLI. Эти три записи используют существующий `gpt-6.1-terra`, но обычный
  чат сохраняет выбранную пользователем квалифицированную ведущую модель;
  публикация не создаёт клиента провайдера или собственного исполнителя.
- [Общий Skill](../../deploy/openwebui-skills/artifact-workflow.md) владеет
  выбором обычного или опубликованного корпоративного сценария, планом lead,
  сбором фактов, полным пакетом делегирования и приёмкой результата.
  Presets ссылаются на этот Skill, не хранят вторую копию его методики.

Эта capability использует native Tools, Skills, Knowledge, Files и ACL; новых
изменений ядра для неё нет. Существующие адаптации конкретного выпуска описаны
в [инструкции 0.12.2](openwebui-0122-cutover.md). Рабочий OfficeCLI-маршрут и
его владельцы описаны в [OfficeCLI runbook](officecli-openapi-docx-release.md).

## Установка и предварительная конфигурация

Пользовательская инструкция находится в
[docs/commercial/CORPORATE_DOCUMENTS_USER_GUIDE.md](../commercial/CORPORATE_DOCUMENTS_USER_GUIDE.md).
Её источник — этот файл в Git. Для помощи в чате публикуется native Skill
`corporate-documents-help` с названием «Помощь: корпоративные документы»:
содержимое `SKILL.md` в точности повторяет пользовательскую инструкцию,
description описывает вопросы о пользовании, профилях, библиотеке и публикации.
Skill активен, admin-owned, имеет только `user:*` READ; отдельный DOCX или
запись Knowledge для текстовой справки не нужны.

При изменении инструкции обновить её опубликованную копию штатным редактором
или API Skills с проверкой текущей версии. После публикации перечитать содержимое
и сравнить его с источником; путь исходника, сохранённую версию Skill и SHA-256
UTF-8-текста зафиксировать в квитанции обновления. Произвольные поля
`source_path` и `source_sha256` в native metadata этого выпуска не сохраняются.
Нового сервиса синхронизации нет. Проверка справки:
обычный пользователь спрашивает, как пользоваться шаблонами; агент читает
справочный Skill, объясняет порядок работы и ограничения без делегирования
или создания файла. Запрос на заполнение проверяется отдельно: он должен
по-прежнему выбирать инструкцию самого шаблона и собирать реквизиты.

При выпуске единого маршрута синхронизировать `corporate-documents-help` с
изменённым пользовательским guide тем же native update/readback и version check.
Правка файлов Git сама по себе не обновляет опубликованную справку.

1. Сверить установленную версию, образ и исходники с принятым выпуском.
   Контракты публикации проверялись на upstream 0.12.2, commit
   `6a18585ff4c2e5f6805f682222cfbc46dc669ef8`; один номер версии не доказывает
   идентичность установленного образа.
2. Создать обычную внутреннюю Knowledge для библиотеки. Дать всем сотрудникам
   READ, WRITE оставить только администраторам. Если все authenticated users
   инстанса являются сотрудниками, использовать native `user:*` READ; если есть
   внешние пользователи, использовать штатную группу сотрудников. Не использовать
   внешнюю read-only Knowledge.
   Зафиксировать её ID и проверить сохранённые grants обычными пользователями.
3. Администратору импортировать точный source `corporate_templates.py` как
   Workspace Tool. Ограничить его использование администраторами, без общего
   READ-grant сотрудникам; при необходимости явно назначить штатную группу
   администраторов. Подключить к административному авторскому модельному маршруту
   через штатные настройки. Сверить сохранённые
   source/hash, схему единственной операции и access grants.
4. В Valves указать `knowledge_id` этой библиотеки и `openwebui_base_url` —
   доверенный внутренний origin именно этого OpenWebUI, доступный из процесса
   Tool. Default `http://127.0.0.1:8080` требует проверки в целевой среде.
   Не подставлять внешний произвольный URL: Tool передаёт текущую пользовательскую
   сессию. Отдельного административного токена в Valves нет.
5. Установить авторский Skill из указанного Markdown через штатный импорт или
   редактор Skills, сохранив name/description и текст. Сделать его активным,
   выдать `user:*` READ и проверить, что он содержит только `SKILL.md`.
   В штатных правах сотрудников включить `workspace.skills` для личных инструкций;
   права sharing и общую библиотеку на запись не расширять.
6. Проверить административный доступ к native `create_skill`, изменение Skill
   и Knowledge и доступ к исходному File. Native API отдельно регулирует
   `workspace.skills`, `workspace.knowledge`, `access_grants.allow_users`,
   `access_grants.allow_groups`, `sharing.public_skills` и
   `sharing.public_knowledge` для неадминистративных ролей. Это не повод выдавать
   сотрудникам права публикации. Проверять сохранённые grants, а не только
   HTTP 200; у библиотечных Skills READ-аудитория должна совпадать с Knowledge.
7. Проверить текущий фиксированный worker, доступ читателя к нему и к OfficeCLI,
   native function calling, допустимые лимиты и сохранение результата в Files.
   Не считать наличие модели или административную видимость квалификацией
   рабочего маршрута обычного пользователя.

### Обычный чат, необязательные presets и фиксированный worker

В кандидате существующий OfficeCLI Filter активирует полный `artifact-workflow`
на квалифицированных прямых моделях и совместимых presets. Native resolver
разрешает существующие Tools по их READ-grants: `corporate_document_delegation`
для читателей и `corporate_template_publication` только для администраторов.
Авторский `corporate-template-authoring` доступен сотрудникам на чтение; общая методика
требует прочитать его до авторской правки. Не добавлять собственную проверку роли
в Filter и не подменять `body.model`. Общий OfficeCLI путь и native Skills/Tasks
сохраняют своих владельцев. Точный allowlist сверять с обычным UI каталогом каждой
целевой группы; исторические defaults или административный список его не заменяют.

Для установки фиксированного worker и при необходимости готовых presets
администратору импортировать
[corporate_template_models.json](../../deploy/openwebui-tools/corporate_template_models.json)
через Workspace Models. Файл имеет native export-форму: массив трёх моделей.
Для штатного `POST /api/v1/models/import` передать этот массив в поле `models`
объекта JSON. Импорт назначает владельцем текущего администратора; исходный
`user_id`, QA IDs и данные конкретного шаблона в файле отсутствуют. До импорта
проверить совпадения ID: native import может обновлять существующие записи.

- `corporate-template-author`: admin-owned, `access_grants=[]`; Tools
  `corporate_template_publication` и `server:officecli`.
- `corporate-documents`: READ для `user:*`; только
  `corporate_document_delegation` и native Skills/Files/Knowledge.
- `corporate-office-worker`: READ для `user:*`; только `server:officecli`.

У всех `function_calling=native`; у автора и worker `max_tokens=6000`,
у ведущей модели `max_tokens=12000` для полного пакета делегирования. Legacy
`reasoning_effort` не задаётся. В кандидате автор и lead включают native Tasks
и ссылаются на общую методику; worker сохраняет `tasks=false` и только
ограниченное OfficeCLI-задание. Это новые настройки кандидата, не утверждение
об уже пройденной межмодельной приёмке. Для нового Skill требуется уникальный понятный slug.
Оригинал и инструкции конкретного шаблона публикуются отдельно. Readable active
Skills обнаруживаются штатно, explicit `skillIds` в профилях не нужны.

Publication Tool импортировать с ID `corporate_template_publication`.
Community Tool импортировать с ID `corporate_document_delegation` из
[Skyzi000/open-webui-extensions](https://github.com/Skyzi000/open-webui-extensions),
commit `63310704483845c46b9ddbb65885f70938ac909e`, файл
[`tools/sub_agent.py`](https://github.com/Skyzi000/open-webui-extensions/blob/63310704483845c46b9ddbb65885f70938ac909e/tools/sub_agent.py).
SHA-256 точного файла:
`790de1a09eea5467ad7f87568f20c00099f7ca8c8ef1b946e55799d742c45fbe`.
Исходник community Tool в этой поставке не дублируется. Выдать ему READ для
`user:*`; публикацию оставить admin-only.

В Valves community Tool сохранить параметры проверенного маршрута:

```json
{
  "DEFAULT_MODEL": "corporate-office-worker",
  "AVAILABLE_TOOL_IDS": "server:officecli",
  "EXCLUDED_TOOL_IDS": "",
  "MAX_ITERATIONS": 12,
  "MAX_PARALLEL_AGENTS": 1,
  "APPLY_INLET_FILTERS": true,
  "ENABLE_CONTEXT_COMPACTION": false,
  "LARGE_TOOL_RESULT_MODE": "raw",
  "ITERATION_NOTE_ROLE": "user",
  "DEBUG": false,
  "ENABLE_FILE_TOOLS": true,
  "ENABLE_KNOWLEDGE_TOOLS": true,
  "ENABLE_SKILLS_TOOLS": true
}
```

Все остальные `ENABLE_*_TOOLS` выключить, включая `ENABLE_SKILLS_WRITE_TOOLS`
и `ENABLE_SUBAGENT_TOOLS`. Не включать глобальные native subagents, не менять
провайдеры и выбранный lead. Подключение существующих Tools и общего Skill
выполняется существующим Filter, без переноса туда профильных prompts. Worker
должен получить все согласованные факты, требования и полный прочитанный текст
Skill, включая карту полей и exact paths. В `prompt` указываются точный Skill ID
и подтверждённый native File ID. Filter 2.2.2 на границе corporate-owned
`run_sub_agent` читает закреплённый snapshot штатным Skill owner с проверкой ACL
и передаёт полный native `<skill>` только во временной копии `__messages__`
этого вызова. Существующий community transfer переносит блок в child; parent
history и публичный prompt не переписываются. Пересказ ведущей модели не
становится владельцем инструкции. При нескольких прочитанных шаблонах нужен
один явный Skill ID; отсутствие pin требует `view_skill` перед делегированием.
Неполный snapshot или конфликтующие копии не передаются как полный контекст.
На consumer-пути direct `apply_office_batch` к явному Original File ID из
прочитанного pinned опубликованного Skill останавливается до записи и направляет
к `run_sub_agent`. Обычные файлы и последние заполненные копии продолжают
редактироваться напрямую. Авторский путь определяется текущим прочитанным
`corporate-template-authoring` через native ACL, active state и pinned snapshot;
он сохраняет прямую правку копии шаблона. Роль admin или название профиля сами
по себе не заменяют этот авторский контекст. Недоступные посторонние pins не
дают прав и не используются для угадывания принадлежности обычного файла.
Native Skill tools у child могут отсутствовать. Проверенную карту exact XPath
из Skill можно использовать после сверки её привязки к точному оригиналу и SHA,
без повторного извлечения всего raw XML при каждом заполнении. Manifest в
контексте ведущей модели сам по себе не доказывает наличие инструкции у child.
Community Tool также переносит system `<skill>` ведущей модели в child.
Поэтому общий root явно ограничивает планирование, выбор сценария и делегирование
ведущей моделью. Worker с системным заданием специалиста исполняет готовый пакет,
не требует недоступных Tasks/Skills и не делегирует повторно. Правила сохранности,
проверок и возврата native File ID продолжают действовать. Проверить фактический
child context, включая перенесённые Skills, системную роль и его инструменты;
одного корректного root или system prompt в исходниках недостаточно.
Недоступность отдельной внешней проверки Word нужно честно указать при возврате
изготовленной копии; нельзя объявлять такую проверку пройденной или только из-за
её недоступности прекращать заполнение. После настройки
прочитать обратно профили, grants и Valves. JSON и успешный импорт не доказывают
работоспособность постоянного маршрута: его проверяют обычным пользовательским
чатом, фактическим контекстом worker и скачанным DOCX.

Личный черновик сотрудник готовит от своего пользователя. После проверки оригинал
для общей библиотеки публикует администратор: native обработка
файла проверяет WRITE, даже если внешний add-file endpoint допускает READ.
Сотрудникам WRITE на библиотеку, исходный файл и опубликованный Skill не нужен,
а publishing Tool им недоступен. Ограничение публикации задаёт native ACL Tool
и Knowledge; исходный код адаптера не вводит собственную ролевую модель.
Владелец и администратор остаются исключениями ACL; проверочный запрещённый
пользователь должен быть обычным пользователем без других путей доступа.

## Автор: подготовка и явная публикация

1. В обычном сохранённом чате загрузить исходный DOCX. По авторскому Skill
   исследовать весь документ и согласовать поля, повторы, константы и изменения.
   Сохранить работоспособные Word form fields; неизвестные факты не заполнять
   предположениями.
2. OfficeCLI создаёт новую копию; продолжение правок использует предыдущий
   `result_file_id`. Проверить смысл, поля и вид всех страниц относительно
   источника. Успешный batch/validate не доказывает сохранность оформления.
3. Создать private text-only Skill через native `create_skill`. Description
   должен объяснять, для каких обычных запросов подходит шаблон. Текст содержит
   фактическую карту полей, обязательные и необязательные данные, правила
   сохранения фиксированных частей и финальные проверки. DOCX/base64 туда
   не помещать.
4. Сотрудник скачивает проверенный DOCX и получает полный текст `SKILL.md`,
   затем явно передаёт оба администратору по принятому в компании каналу.
   Ссылка на частный чат и native ID сами по себе не предоставляют доступ.
   Администратор загружает DOCX в свой сохранённый чат и создаёт собственный
   private Skill из полученного текста. Проверить идентичность байтов и
   актуальные File ID/SHA-256 привязки в инструкции; старый ID частного файла
   не переносить как доступный оригинал. Автоматической очереди согласования нет.
5. Администратору после проверки копии и явного согласия пользователя вызвать
   `publish_template` с точными ID согласованных Skill и подготовленного File.
   Tool использует текущую native сессию; вспомогательные tasks и отсутствие
   контекста основного сохранённого хода отклоняются.

Tool при необходимости вызывает native обработку оригинала, затем добавляет
тот же File ID в Knowledge, дописывает ссылку на него в инструкцию и сохраняет
для Skill только READ-grants библиотеки. Существующие WRITE-grants библиотеки
не становятся WRITE-grants инструкции. Обработка Knowledge включает штатную
индексацию; отдельного storage-only режима Tool не вводит. Глобальный native
`rag.bypass_embedding_and_retrieval` может отключать embedding, но не является
переключателем одной публикации и здесь не меняется.

`status=published` означает успешный readback текста, активного text-only Skill,
его READ-grants и точной связи File–Knowledge. Receipt содержит сохранённые ID,
версию Skill и ссылку `/api/v1/files/{file_id}/content`. Это ещё не доказывает,
что другой пользователь нашёл инструкцию и правильно заполнил документ.

При `blocked` исправить причину предварительной проверки. При `partial`
сначала прочитать `attempted_step`/`completed_steps` и текущее native состояние:
файл мог уже стать доступен аудитории библиотеки, а Skill ещё остаться private.
Автоматического rollback или повтора нет. После версии-конфликта перечитать
Skill и согласовать актуальную инструкцию; не затирать чужие изменения.

## Читатель: обнаружение и заполнение

В обычном UI native function calling должен быть включён; у модели разрешены
`capabilities.builtin_tools` и `builtinTools.skills`. OpenWebUI автоматически
включает ID, name и description всех активных readable Skills в
`available_skills`, затем предоставляет `view_skill`. Явный выбор Skill,
его model binding или повторная загрузка DOCX для этого не требуются.
API-запрос без native UI session metadata не эквивалентен этому маршруту;
явный `tools`, включая `tools: []`, отключает штатное разрешение builtin tools.

Получив обычное описание задачи, агент выбирает подходящий Skill, читает его,
собирает недостающие данные и указывает фиксированному Terra worker точный
исходный File ID, native Skill ID, все факты и ограничения. Полный текст
прочитанной закреплённой версии Skill материализуется native owner на границе
передачи, без зависимости от пересказа ведущей модели. На затронутой границе
проверяется полнота переданного контекста, включая результаты инструментов;
один удачный вызов worker этого не доказывает.

Выбранная пользователем модель остаётся lead: она ведёт диалог и native Tasks,
а worker выполняет только согласованное заполнение. Обычный приложенный DOCX
или запрос на XLSX/PPTX не направляется этому специалисту автоматически.

OfficeCLI скачивает оригинальные байты через native Files content endpoint с
сессией вызывающего пользователя. Knowledge READ даёт этот доступ; извлечённый
текст Knowledge не заменяет оригинальный DOCX. Worker заполняет новую копию,
проверяет её и возвращает native `result_file_id` и скачиваемый файл.

## Одинаковый текст и обслуживание оригиналов

У старых Word FORMTEXT обновление полей может восстановить служебные defaults
вместо заполненных значений. Это проверяется на конкретном шаблоне, а не по
успешному XML validate. Для проверенного случая штатный `w:fldLock=true` только
на begin-полях с `ffData` фиксирует готовый экземпляр; исходный шаблон, defaults,
стили, закладки и поля PAGE сохраняются. Карту и проверенную операцию хранить в
Skill конкретного шаблона. Не требовать от worker отсутствующий Word: вернуть
созданный файл с реальным статусом проверки; совместимый Word проверить отдельно
при квалификации. Фиксация полей не является парольной защитой документа.

Native Knowledge отвергает разные File ID с одинаковым хешем извлечённого
текста в одной коллекции. Изменение только Word field metadata или оформления
не делает текст уникальным. Повторная индексация того же File ID допускается.
При таком отказе File может сохранить оригинал и извлечённый текст, но получить
`data.status=failed`, duplicate-content error и пустой `hash`; связь с Knowledge
ещё не создана. Общий HTTP 400 сам по себе не устанавливает эту причину.

Проверить сохранённую ошибку, точное членство в KB и равенство извлечённого
текста/его хеша без публикации частного содержания. Для столкновения с устаревшим
репетиционным оригиналом владелец решает, убрать ли его членство или использовать
другую чистую библиотеку. Не менять текст ради обхода dedup.

Только после решения владельца штатный remove endpoint с
`delete_file=false` снимает связь и векторы библиотеки, сохраняя оригинал:
`POST /api/v1/knowledge/{knowledge_id}/file/remove?delete_file=false`, тело
`{"file_id":"<obsolete_file_id>"}`. Проверить readback членства и сохранность
оригинала до нового запуска публикации. Default удаления зависит от
`ENABLE_KNOWLEDGE_FILE_RETENTION`; не полагаться на него. Удаление или замена
оригинала может сломать File ID, записанный в Skill; жизненный цикл обеих
native сущностей требует согласованного решения владельца.

## Приёмка, диагностика и обновление

### Stock community response candidate

Приёмка09.12 использует community loop из закреплённого6331070; предыдущий
native-delegate кандидат ниже остаётся отдельной выключенной ветвью.
Непатченный stock Tool790de1a0 вызывает utility completion с bypass_filter
и не запускает #630 provider_response перед чтением choices/tool calls.
Поэтому рабочую защиту для этого пути включать до квалификации нельзя.

Минимальный [maintained-source patch](../../deploy/openwebui-tools/sub-agent-provider-response.patch)
вызывает существующий native response consumer после utility response и до
возврата choices. Receipt/checkpoint/terminal и SQL admission принадлежат прежнему
Cost Filter/native owner; Tool не подписывает и не разбирает квитанцию самостоятельно.
Saved checkpoint включается только для квалифицированного cached callable/code
с активной привязкой тех же Request/metadata/send-function/async Task.
Привязка существует во время send и снимается finally; наличие Tool в cache
само по себе не даёт допуска. Клиентский флаг полномочий не добавляет.
OFF возвращает прежний response object.
Ошибка/чужой producer/отсутствующий consumer/SQL failure должны остановить текущие
команды; прежний принятый progress сохраняется. Streaming этой адаптацией не
квалифицирован.

Патч относится к maintained src/owui_ext/tools/sub_agent.py, а generated
tools/sub_agent.py создаёт штатный upstream scripts/build_release.py. Не править
generated файл вручную и не накатывать patch на другой upstream revision.
Закреплённый upstream commit указан выше; patch SHA-256
`ee209f5025b9d068e98561fb0135b3c61b68225e5f8ae44ced9dcdaa4888f226`,
результат maintained source в Git LF —
`650478c24806a394f3e5baf52498e827b72d2ffc370dd450856727e46b60422f`.
В отдельном checkout6331070 использовать штатные команды из корня upstream:

```bash
git apply --unidiff-zero --check /path/to/sub-agent-provider-response.patch
git apply --unidiff-zero /path/to/sub-agent-provider-response.patch
uv run python scripts/build_release.py --target sub_agent
```

Шесть route units используют exact rebuilt Tool через
`GOAL623_DELEGATE_SOURCE=/path/to/tools/sub_agent.py`; без этой переменной они
явно пропускаются. Запускать в изолированной среде закреплённого OpenWebUI
с временным DATA_DIR и синтетическим WEBUI_SECRET_KEY, network=none;
`PYTHONPATH=deploy/openwebui-budgets/tests:deploy/openwebui-budgets:deploy/litellm-anonymizer
python -m unittest -v test_native_delegate_response.NativeDelegateResponse`.
Это real UserModel/helper/Cost/HMAC code с Chats storage fixture; полноценную
SQL/Office/пользовательскую приёмку этот запуск не заменяет.

Импорт candidate и обновление native helper выполняются согласованным комплектом
только после проверки точных source/result pins; baseline import790de1a0 выше
не объявляется обновлённым. Откат сохраняет прежний Tool и helper вместе.
Full worker→OfficeCLI→пригодный DOCX/PNG ещё не принят; production privacy OFF.
Патч подлежит удалению после upstream native response-hook support и проверки
того же actor/root/terminal/checkpoint/SQL-before-effects контракта.

### Generic native child candidate

Кандидат остаётся выключен: существующий Filter valve
`native_corporate_delegation=false`. При включении strict corporate handoff
сохраняет шаблонные проверки. Вне этого scope тот же Filter выбирает только
фактические cached bound методы `run_sub_agent` и `run_parallel_sub_agents`
existing Tool `corporate_document_delegation`. Оба используют foreground
`open_webui.utils.subagents.delegate`; parallel добавляет только `asyncio.gather`.
Новых loops, сервиса, реестра mappings, core-правок и владельца concurrency нет.

Для будущего rollout оператор сначала задаёт через существующий native Config
`subagents.max_iterations=12` и `subagents.max_output=30000`, проверяет readback,
затем квалифицирует согласованный worker и включает existing Filter valve.
Также явно задаёт scoped concurrency и `background=false`, сохраняя global
`enable=false`: direct internal delegate не требует включения builtin-инструмента.
Это Config всей native child subsystem, а не per-request/per-child override;
существующие native callers также получат этот предел. Production/default Config
сейчас не изменяется. Штатный default iterations равен 30; тихо переходить с
community 12 на 30 нельзя. `MAX_PARALLEL_AGENTS` existing Tool сохраняет прежнюю
валидацию размера batch, native Config владеет фактической concurrency.

После квалификации существующий оператор
`deploy/openwebui-tools/office_workflow_release.py apply --native-corporate-delegation`
обновляет поддерживаемый Filter и явно задаёт его valve. Он использует прежние
backup/readback/rollback; без флага сохраняется предыдущее значение valve.
Оператор сам не меняет общий native Config. Source/valve readback подтверждает
применение, но не заменяет фактический child/Office сценарий и приёмку файла.

Native Workspace worker profile — единственный владелец builtin settings и
своих инструкций/параметров; legacy `ENABLE_*` Tool valves native ветвью не
управляют. На активации согласовать native profile с разрешёнными возможностями.
В сохранённой конфигурации `DEFAULT_MODEL=corporate-office-worker`, у которого
`capabilities.builtin_tools=false`, включая skills-write/subagents; расширения
прав этой ветвью нет. Generic fallback selector сохраняет порядок
`DEFAULT_MODEL` → `metadata.model.id` → injected `__model__.id`, native model ACL
проверяется перед dispatch. Другие manual callers только exposed; их фактическое
использование не установлено.

Generic задания не требуют корпоративного шаблона. На 0.12.2 сохраняется прежний
fresh-context Tool: необходимые факты передают в prompt; child не наследует
историю или параметры lead. Сохраняются UserValves instructions, selected Tool
IDs с AVAILABLE/EXCLUDED (self Tool исключён), Skill IDs/versions, Files,
features, terminal и server-owned signed parent. На 0.14.0 stock async delegate
сохраняет metadata lead для его последующего resume; менять там tool IDs,
инструкции или параметры нельзя. При заданном `DEFAULT_MODEL` инструменты child
берутся из `toolIds` указанного native Workspace profile. При пустом
`DEFAULT_MODEL` сохраняется штатное наследование tool IDs lead.

Перед dispatch на 0.14.0 legacy ограничения должны совпадать с native profile:
непустой `AVAILABLE_TOOL_IDS` задаёт полный набор после вычета `EXCLUDED_TOOL_IDS`
и self Tool; при одном `EXCLUDED_TOOL_IDS` профиль не должен содержать запрещённые
ID. При пустом `DEFAULT_MODEL` проверяется фактически наследуемый набор tools:
совместимый набор допускается, несовпадение даёт ошибку конфигурации до создания
child. Тогда оператор согласует `toolIds` существующего native worker profile
и явно связывает его через `DEFAULT_MODEL`. Адаптер не меняет профиль, parent
metadata или scope посторонних builtin children и не применяет второй набор
scope. Direct base model с совместимыми или пустыми legacy ограничениями
сохраняет штатное наследование tools.
Native main повторно разрешает доступ;
child получает реальные собственные Chat/message IDs. Request-local API без
saved parent этим адаптером в saved history не превращается. Saved API/1C вызов
не обязан иметь websocket `session_id`: stock delegate сам выбирает native SID
нового child. При candidate ON exact bound Tool на unsaved/direct/auxiliary
маршруте получает явный отказ до старого RAM loop; actor/root/saved IDs всё ещё
обязательны. OFF-контракт этим не меняется.

Single сохраняет прежний note/result envelope, parallel — note/results,
порядок description/result/error и исходный нормализатор tasks установленного
Tool. В result остаётся штатная foreground summary/error string delegate.
Foreground не возвращает child ID: реальные IDs и parent links принадлежат
native Chats. JSON с child ID — другой, background режим, здесь он не используется.
`tasks[].description` — локальная human label для status/ordered result;
подписанная операция допускает её восстановление вместе с prompt. В child
inference передаётся только prompt; model/files/tools не выбираются label.
Stock delegate ограничивает summary 30000 символами и явно добавляет
`[output truncated]`; этот marker сохраняется. Такой parent summary не является
полным child output: полный результат остаётся в native child Chat.

Phase 1 принята: corporate, parallel, parallel503 и genuine saved API/no-SID
прошли native gateway→child consumer/root/checkpoint→Chats→parent на 15 fixed
provider calls (174+55 наблюдений; 48+14 независимых SQL reads). LLM, detector,
financial row IO и Office IO здесь — fixed leaves. Реальный OfficeCLI документ,
native Files transport и human/subagent file auth остаются phase 2 до активации.
Исходный run с SINGLE403 сохранён как FAIL; принят только отдельный focused
SINGLE/HTTP200. Подробности: [scoped report](../reports/2026-12-04/GOAL623_NATIVE_GENERIC_CHILD.md).

На новом выпуске проверить согласованный пилотный документ через обычный UI
на актуальных квалифицируемых моделях и целевых ролях. Зафиксировать точные ID
и исключения, не распространять результат одной модели на остальные:

- Автор подготовил проверенную копию и явно опубликовал точные ID; readback
  подтверждает инструкцию, версию, grants и членство оригинала.
- Сотрудник получает тот же оригинал с совпадающим SHA-256, но не получает
  publishing Tool или WRITE на библиотеку и опубликованную инструкцию.
  При `user:*` READ любой authenticated сотрудник является разрешённым читателем;
  отрицательная проверка чтения использует неавторизованный запрос. Пользователь
  вне разрешённой группы проверяется отдельно на ограниченной QA-библиотеке
  либо при выбранной групповой аудитории постоянной библиотеки.
- Читатель задаёт общий запрос без Skill ID, mentions, binding или вложенного
  оригинала. Подтверждены manifest, `view_skill`, сбор данных, фактическая передача
  полного задания worker и использование OfficeCLI исходного File ID.
- Автор и читатель начинают с обычной выбранной модели без обязательного preset;
  lead не меняется. Полный общий root присутствует до первой записи; автор
  прочитал authoring Skill, а child получил полный шаблонный Skill и факты.
  Native Tasks у lead содержат входы, части источников, выходы и проверки,
  отражают прогресс и завершаются после выдачи; child не создаёт второй план.
- Обычная приложенная форма и общие DOCX/XLSX/PPTX продолжают общий маршрут;
  отсутствие publisher у сотрудника, недоступный оригинал, version conflict
  и partial publication обрабатываются с сохранением native ACL и состояния.
- Финальный результат скачан, сопоставлен с источником по содержанию и
  оформлению; оригинал неизменён, отсутствуют незаполненные обязательные поля.

Для ограниченной диагностики использовать существующий
[final-request debugger](../../deploy/openwebui-patches/provider-context-v0.12.2/README.md):
один saved chat, TTL/лимит запросов, только необходимые child/task scopes.
Сверять фактические инструкции, историю, tools/results, изображения и итоговую
модель после alias resolution. Отключить capture после воспроизведения и
подтвердить status; завершение наблюдателя не означает завершения модели.
Тела capture могут содержать частные документы: хранить вне Git, в публичную
поставку выносить только безопасные выводы и идентичности артефактов.

Перед обновлением сохранить текущие source, Valves, grants и версии Skills;
обновлять существующих владельцев без дублирующих Tools/регистров. После смены
runtime перепроверить затронутые контракты Skill/CAS, Knowledge/pagination,
Files/ACL, native discovery и worker context. Компонентные HTTP-тесты проверяют
поведение адаптера; они не доказывают native ACL или качество DOCX. Новую версию
не объявлять принятой до повторения применимых пользовательских проверок.
