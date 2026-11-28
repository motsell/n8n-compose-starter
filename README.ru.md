# n8n на VPS: Docker Compose, PostgreSQL и HTTPS

Комплект MOTSELL для самостоятельной установки обычного n8n на новый Linux VPS.
Внутри — конфигурация, а не предустановленная услуга. Подписка n8n Cloud,
сопровождение приложения и сторонние API в комплект не входят.

## До запуска

Нужны Linux VPS с Docker Engine и Compose v2, Python 3.9+, SSH-доступ, свой домен
и свободные TCP-порты 80/443. Не применяйте комплект поверх существующего n8n.
Исходная версия n8n — 2.48.4, проверенная по документации 17 ноября 2026 года.
Перед установкой проверьте актуальный stable-релиз и его требования.
PostgreSQL и Caddy закреплены на основных ветках 17 и 2; pull может обновить
их патч-версии. AI Assistant, его песочница и queue mode сюда не входят.

Если подходящий Linux VPS уже есть, покупать другой не нужно. Если выбираете
сервер, сравните [текущие тарифы VPS для n8n](https://motsell.com/ru/n8n-vps?utm_source=github&utm_medium=referral&utm_campaign=n8n_starter_20261119&utm_content=install_readme_ru#order)
и [ежемесячные расходы на самостоятельное размещение](https://motsell.com/ru/n8n-vps?utm_source=github&utm_medium=referral&utm_campaign=n8n_starter_20261119&utm_content=install_calculator_ru#calculator).
На момент подготовки стартовый тариф MOTSELL: 2 CPU / 4 ГБ RAM / 40 ГБ SSD —
$10.90 за месяц. Это ориентир для выбора, а не обещание производительности
workflow. Итоговая сумма будет показана до оплаты.

## 1. Распакуйте в отдельную папку на новом VPS

Установите Docker по официальной инструкции для своей ОС. Проверьте:

```sh
docker --version
docker compose version
python3 --version
```

В папке комплекта укажите свой домен и действующую почту:

```sh
python3 configure.py --domain n8n.your-domain.tld --email admin@your-domain.tld
docker compose config --quiet
```

Скрипт только создаёт `.env` с тремя разными случайными секретами и правами 600.
Существующий `.env` он не заменяет. Не публикуйте этот файл и не теряйте ключ
шифрования: он нужен для восстановления сохранённых учётных данных n8n.

## 2. Создайте владельца через закрытый SSH-туннель

Первый запуск не открывает редактор в интернет. На VPS:

```sh
docker compose -f compose.yaml -f compose.bootstrap.yaml up -d postgres n8n
docker compose -f compose.yaml -f compose.bootstrap.yaml ps
```

На своём компьютере откройте отдельный терминал, заменив `SERVER_IP` и SSH-логин:

```sh
ssh -N -o ExitOnForwardFailure=yes -L localhost:15678:127.0.0.1:5678 root@SERVER_IP
```

Откройте http://localhost:15678 и создайте владельца n8n с собственным паролем.
Закройте доступ посторонним к своему компьютеру во время настройки. Bootstrap
использует HTTP только за loopback и SSH-туннелем; для публичного режима он не нужен.
Не переходите к следующему шагу, пока владелец не создан.

## 3. Включите публичный HTTPS

Направьте A-запись своего домена на IPv4 VPS. Если есть AAAA-запись, она также
должна вести на этот сервер; неправильную запись сначала исправьте у своего DNS-
провайдера. Проверьте доступность TCP 80/443. Затем на VPS:

```sh
docker compose --profile public up -d
docker compose --profile public ps
docker compose logs --tail=40 caddy
```

Здесь намеренно нет `-f compose.bootstrap.yaml`: обычная конфигурация включает
HTTPS URL и защищённые cookie. Caddy получает сертификат для вашего домена;
его выдача зависит от DNS и доступности сервера. Откройте https://ВАШ_ДОМЕН,
войдите созданным владельцем и проверьте URL webhook в n8n.
Наружу опубликованы только 80/443 Caddy. PostgreSQL не публикует порт, а 5678
остаётся привязан к 127.0.0.1. После проверки закройте SSH-туннель.

## Проверка, данные и обновления

```sh
docker compose exec -T n8n node -e "fetch('http://127.0.0.1:5678/healthz/readiness').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
docker compose logs --tail=40 n8n
```

Создайте небольшой workflow с Webhook и Respond to Webhook, вызовите его тестовый
URL, затем проверьте опубликованный production URL. Доступность редактора сама
по себе не подтверждает работу внешних интеграций.

Данные находятся в томах `postgres_data`, `n8n_data`, `caddy_data`, `caddy_config`.
Резервная копия должна включать БД, данные приложения и `.env`; проверьте
восстановление на отдельном экземпляре. Выгрузка одной БД не является полной
копией. `docker compose down -v` удаляет тома — для обычного перезапуска эта
команда не нужна. Смена пароля в `.env` не меняет пароль уже созданной роли БД.

Перед обновлением сохраните копию, прочитайте release notes, измените
`N8N_VERSION` в своём `.env`, затем выполните `docker compose --profile public pull`
и `docker compose --profile public up -d`. Автообновления не настраиваются.
История выполнений очищается по возрасту 168 часов, логи контейнеров ограничены.
Для рабочих данных подберите собственные политику хранения, защиту и мониторинг.

## Первоисточники

- https://docs.n8n.io/deploy/host-n8n/install-options/use-a-cloud-provider/use-docker-compose
- https://docs.n8n.io/hosting/configuration/configuration-examples/webhook-url/
- https://docs.docker.com/engine/install/ubuntu/
- https://caddyserver.com/docs/automatic-https
