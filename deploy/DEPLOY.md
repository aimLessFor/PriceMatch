# Развёртывание PriceMatch

В корне репозитория нужен render.yaml из feature/migrate-to-django. Если получен ZIP с Git bundle, распакуйте архив в отдельную папку, откройте в ней PowerShell и выполните команды ниже. Публикуется только новая ветка без перезаписи main. Если ветка уже опубликована, пропустите этот шаг.

~~~powershell
git clone -b feature/migrate-to-django ./PriceMatch.bundle PriceMatch-Git
Set-Location PriceMatch-Git
git remote set-url origin https://github.com/aimLessFor/PriceMatch.git
git push -u origin feature/migrate-to-django
~~~

1. Откройте https://dashboard.render.com/ и выберите New → Blueprint. Подключите aimLessFor/PriceMatch и выберите feature/migrate-to-django, путь render.yaml.
2. Проверьте два ресурса в регионе Frankfurt и итоговую стоимость. Конфигурация запрашивает бесплатные планы. Если доступен только платный тариф, остановитесь перед оплатой. База будет пустой, перенос локальных записей в неё выполняется отдельно. Проверяйте срок действия бесплатной базы и сохраняйте резервные копии.
3. Подтвердите создание. DATABASE_URL поступает от PostgreSQL. SECRET_KEY генерирует Render. Контейнер собирает React, устанавливает Python и Chromium, применяет Alembic и запускает Gunicorn. Для собственного домена укажите ALLOWED_HOSTS через запятую. Не публикуйте .env.
4. После статуса Live откройте /ready на выданном домене. Ожидается {"status":"ok"}. Проверьте регистрацию, вход и /compare?demo=true. Если при сборке недоступен Chromium, проверьте журнал Playwright и доступность его CDN. При ошибке сборки не удаляйте базу.
5. Из корня проекта запустите python deploy/extension.py и введите адрес https://имя.onrender.com. Распакуйте созданный в домашней папке ZIP и загрузите папку через chrome://extensions в режиме разработчика. Сборка расширения доверяет только указанному домену. Проверьте получение реальных карточек отдельно.

Для локальной проверки образа выполните docker build -f deploy/Dockerfile -t pricematch . из корня. При запуске контейнера DATABASE_URL должен указывать на доступную из него базу. Адрес 127.0.0.1 внутри контейнера относится к самому контейнеру.
