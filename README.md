**Описание проекта:**
Программное средство для комплексного мониторинга сетевой доступности веб-ресурсов.
Инструмент предназначен для автоматической проверки работоспособности сайтов на разных уровнях сетевого взаимодействия.

**Запускаем только с root правами**

**Запуск с docker из корня проекта**
```bash
sudo docker build -t url-checker .
sudo docker run --rm -it -v "${PWD}/app":/code/app url-checker
```

**Запуск с docker из корня проекта с .env**
```bash
sudo docker build -t url-checker .
sudo docker run --rm -it --env-file .env -v "${PWD}/app":/code/app url-checker
```

**Запуск ТГ-Бота с docker из корня проекта с .env**
```bash
sudo docker build -t url-checker .
sudo docker run --rm -it --env-file .env -v "${PWD}/app":/code/app url-checker python3 -m app.tg
```

**Запуск воркера с docker из корня проекта с .env**
```bash
sudo docker build -f worker_Dockerfile -t url-checker .
sudo docker run --rm -d --env-file .env -v "${PWD}/app":/code/app -p 8000:8000 url-checker 
```
**Пример .env файла**
```bash
MAX_RETRIES=3
TIMEOUT=10.0
SITES_FILE=app/sites.txt
```
**Для тг-бота нужно добавить ещё это в .env**
```
BOT_TOKEN=ВАШ_ТОКЕН
PROXY_URL=http://IP_ВАШЕГО_PROXY:ПОРТ_ПРОКСИ
```
Прокси нужен пока тг заблочен

**Формат входного файла sites.txt**
Для корректной работы макета необходимо подготовить файл sites.txt в /app.
Программа считывает адреса построчно, игнорируя пустые строки и комментарии.

Правила заполнения:
    Синтаксис: Каждый новый ресурс указывается с новой строки.
    Протоколы: Указывайте http:// или https://.  Если протокол не указан, проверка будет по https.

Пример структуры файла:

```bash
# --- Доступные (ожидается 200 OK) ---
https://google.com
https://yandex.ru

# --- Ресурсы с потенциальными блокировками ---
https://telegram.me
http://rutracker.org

# --- Проверка обработки DNS-ошибок (L4) ---
https://this-site-does-not-exist-12345.com

# --- Проверка валидации SSL-сертификатов ---
https://self-signed.badssl.com
expired.badssl.com
```

#Capybilies лучше рута в моём случае не забыть поменять
