# Fresh n8n 3.4.2 installation and recovery with PostgreSQL and Caddy

On 2 December 2026, we ran the MOTSELL Compose starter with n8n 3.4.2 on a disposable Linux x86-64 GitHub-hosted runner. The [test completed successfully](https://github.com/motsell/n8n-compose-starter/actions/runs/46917783250) in 2 minutes and 46 seconds. The test used PostgreSQL 17.12, Caddy 2.11.9 and synthetic data.

| Test | Result |
| --- | --- |
| Private owner setup | Owner created; editor and webhook URLs matched the bootstrap configuration |
| HTTPS through Caddy | Local certificate validated, untrusted CA rejected, secure HttpOnly cookie, original credential worked |
| Backup | PostgreSQL custom-format dump, three volume archives and original private configuration retained |
| Recreate all three containers | Same owner, encrypted credential, webhook and test file; original Caddy CA retained |
| Restore to four separate volumes | Same owner and credential, working webhook, preserved application file, original CA and configuration |

The valid header authorized the webhook at each HTTPS checkpoint. Requests with a missing or incorrect header were rejected (six checks in total). The test ended after removing its own temporary Compose projects and verifying they were gone.

Two earlier attempts did not complete. The [first](https://github.com/motsell/n8n-compose-starter/actions/runs/46914059896) failed before fine-grained diagnostics were available. The [second](https://github.com/motsell/n8n-compose-starter/actions/runs/46916620560) passed installation, TLS, backup and recreation but stopped when a restore volume was not empty. Docker may seed an empty volume with files from the image at container creation. The successful version prevents that seeding on the three new archive-restore volumes and also prevents it when attaching the backup helper. It still refuses to extract into a nonempty volume. Do not empty an existing application volume to work around this check. See [Docker's volume behavior](https://docs.docker.com/engine/storage/volumes/#mounting-a-volume-over-existing-data).

[Exact test source and image pins](https://github.com/motsell/n8n-compose-starter/blob/91aea281a19cd2037a76d1031a5bbf21d0d3e7c5/qa/full_starter_smoke.py). The rehearsal used the starter's configuration generator and resolved the original private and public Compose models. For runtime testing, it removed host port bindings, used an internal Docker network and Caddy's local CA. It did not test actual SSH tunneling, host port publishing, public DNS or ACME, VM reboot, external integrations, high availability, VPS performance or production data. The starter uses image tags, so future PostgreSQL and Caddy patches need their own checks. Existing n8n users should follow the [separate upgrade and rollback rehearsal](stable-upgrade-restore-20261202.md).

## По-русски

2 декабря проверили новый экземпляр n8n 3.4.2 с PostgreSQL 17.12 и Caddy 2.11.9 на изолированном Linux x86-64 стенде. [Прогон](https://github.com/motsell/n8n-compose-starter/actions/runs/46917783250) занял 2 минуты 46 секунд.

Создали владельца в закрытом режиме, включили HTTPS, проверили защищённую cookie и работу webhook с сохранёнными учётными данными. Затем сделали дамп PostgreSQL, архивы трёх томов приложения и Caddy, сохранили исходную конфигурацию. После пересоздания всех трёх контейнеров и после восстановления на четырёх независимых томах удалось войти под прежним аккаунтом, вызвать webhook с теми же учётными данными и прочитать проверочный файл. Во всех трёх HTTPS-проверках запросы без правильного заголовка отклонялись. После теста стенд удалил только свои временные ресурсы.

Предыдущий прогон остановился на непустом томе восстановления. Docker может скопировать файлы из образа в пустой том при создании контейнера. В финальном тесте запретили такое заполнение для трёх восстанавливаемых томов и вспомогательного контейнера. Защита от восстановления поверх непустого тома осталась. Не очищайте существующие данные ради обхода этой проверки.

Это тест установки и восстановления с синтетическими данными, внутренней сетью и локальным центром сертификации Caddy. Публичные DNS/ACME, SSH-туннель, публикацию портов на хосте, перезагрузку VPS и нагрузку на реальном сервере не проверяли. Для перехода действующего n8n на 3.x используйте отдельный [сценарий обновления и отката](stable-upgrade-restore-20261202.md).
