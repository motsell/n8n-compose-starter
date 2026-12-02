# n8n 2.49.9 to 3.4.2: upgrade and independent restore

2 December 2026 · MOTSELL Engineering · [Russian version](#по-русски)

Can the same n8n owner still sign in after a major upgrade, and can an
encrypted credential still authorize its original webhook? We tested both
on a disposable Linux x86-64 runner with PostgreSQL 17 and synthetic data.
The [workflow run](https://github.com/motsell/n8n-compose-starter/actions/runs/46902403629)
finished successfully in 2m 23s.

| Checkpoint | n8n | Owner login | Original credential and webhook | Missing/wrong header | Application-volume file |
| --- | --- | --- | --- | --- | --- |
| Before backup | 2.49.9 | Pass | Pass | Both denied | Preserved |
| After upgrade | 3.4.2 | Pass | Pass | Both denied | Preserved |
| After container recreation | 3.4.2 | Pass | Pass | Both denied | Preserved |
| Independent restore | 2.49.9 | Pass | Pass | Both denied | Preserved |

We stopped n8n before taking a custom-format PostgreSQL dump and archiving
the entire `.n8n` volume. The upgrade ran against the original volumes.
For recovery, we restored the unchanged pre-upgrade backup, with the same
encryption key, into two new volumes and started the original n8n version.
The owner kept the same ID. The stored credential was not recreated; it
continued to work, and the test rejected eight missing or incorrect header
requests across the four checkpoints. The lab removed its own resources
after completion.

Before upgrading your own deployment, retain the original images, database,
application data, encryption key, configuration and any external storage.
Test the restored instance separately while production automations and
webhooks remain isolated. Changing the image tag back after a major database
migration does not restore the previous database state.

The rehearsal used fixed image digests, an internal Docker network and no
published ports. It verifies a synthetic owner, one header-authenticated
workflow and one application-volume marker. It did not test Caddy, an upgrade
of the complete starter, existing binary execution files or production
workloads. The [28 November rehearsal](major-upgrade-rehearsal-20261128.md)
covered existing execution files separately, on 3.4.1 prerelease.

The [exact test source](https://github.com/motsell/n8n-compose-starter/blob/d40084b9c431c8d83047d52ddd45f3e4880f257d/qa/stable_restore_smoke.py)
and public run logs are available. The runner also passed nine local contract
tests. The manual workflow is intentionally restricted to MOTSELL's public
repository on a disposable hosted runner; it is not an installer or an
upgrade command for your live server.

## По-русски

2 декабря 2026 года. Проверили на отдельном Linux x86-64 экземпляре с
PostgreSQL 17, сохранится ли вход владельца n8n и будет ли работать его
старый credential после перехода с 2.49.9 на стабильную 3.4.2.
[Публичный прогон](https://github.com/motsell/n8n-compose-starter/actions/runs/46902403629)
завершился успешно за 2 минуты 23 секунды.

| Этап | Версия | Вход владельца | Credential и webhook | Запрос без заголовка или с неверным значением | Файл в томе приложения |
| --- | --- | --- | --- | --- | --- |
| До резервного копирования | 2.49.9 | Работает | Работают | Оба отклонены | Сохранён |
| После обновления | 3.4.2 | Работает | Работают | Оба отклонены | Сохранён |
| После пересоздания контейнера | 3.4.2 | Работает | Работают | Оба отклонены | Сохранён |
| Восстановление в новые тома | 2.49.9 | Работает | Работают | Оба отклонены | Сохранён |

Перед обновлением остановили n8n, сделали дамп PostgreSQL в формате custom
и архив всего тома `.n8n`. Обновили приложение на исходных томах. Для
отката восстановили неизменную резервную копию в два новых тома, сохранили
ключ шифрования и запустили 2.49.9. Идентификатор владельца остался прежним.
Credential не создавали заново: он работал на всех четырёх этапах, а восемь
запросов без правильного заголовка были отклонены. После проверки удалены
только ресурсы этого стенда.

Перед своим обновлением сохраните исходные образы, БД, данные приложения,
ключ шифрования, конфигурацию и внешнее хранилище, если оно используется.
Проверьте восстановление отдельно от рабочего экземпляра, без запуска
дублирующих автоматизаций и доступа производственных webhook к копии.
Простая смена тега образа после миграции базы не вернёт её прежнее состояние.

Эксперимент проверяет синтетическую учётную запись, один защищённый webhook
и файл в томе приложения. Caddy, весь конфигурационный комплект, бинарные
данные старых выполнений и рабочая нагрузка в этот тест не входили.
Старые файлы выполнений проверяли отдельно [28 ноября](major-upgrade-rehearsal-20261128.md)
на 3.4.1 prerelease. В текущем стенде закреплены digest образов, порты не
публикуются, сеть Docker внутренняя.

[Исходник проверки](https://github.com/motsell/n8n-compose-starter/blob/d40084b9c431c8d83047d52ddd45f3e4880f257d/qa/stable_restore_smoke.py)
и журнал прогона открыты. Девять контрактных тестов тоже прошли. Запуск CI
предусмотрен только в публичном репозитории MOTSELL на отдельном hosted runner;
это лабораторный тест, а не команда для обновления рабочего сервера.
