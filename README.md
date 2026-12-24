# FormatLab API

Сервис принимает документы и изображения, преобразует их в выбранный формат и возвращает ссылку для скачивания результата.

Поддерживаются три операции:

DOCX в PDF;
PNG в JPEG;
JPEG в PNG.

Для DOCX используется LibreOffice. Для изображений используется Pillow.

Состав проекта

text
formatlab_api/
convert.py
requirements.txt
README.md
.env.example
.gitignore
samples/
demo_request.docx
equipment_card.png


Каталог storage/converted создаётся автоматически после первой успешной конвертации. В нём хранятся готовые файлы.

Требования

Python 3.10 или новее.
LibreOffice для преобразования DOCX в PDF.
Windows, macOS или Linux.

Ссылки на программы:

Python: https://www.python.org/downloads/
LibreOffice: https://www.libreoffice.org/download/download-libreoffice/

Установка на Windows

Установите Python и LibreOffice. При установке Python включите параметр Add Python to PATH`.

Откройте папку проекта в Visual Studio Code и выберите Terminal → New Terminal.

Создайте виртуальное окружение:

powershell
py -m venv .venv


Активируйте его:

powershell
.venv\Scripts\Activate.ps1

Если PowerShell блокирует активацию, откройте терминал Command Prompt и выполните:

cmd
.venv\Scripts\activate.bat

Установите библиотеки:

powershell
python -m pip install --upgrade pip
pip install -r requirements.txt


Настройки

По умолчанию максимальный размер загружаемого файла составляет 15 МБ. Результаты сохраняются в storage/converted.


powershell
Copy-Item .env.example .env


В .env можно изменить параметры:

ini
FORMATLAB_MAX_UPLOAD_MB=15
FORMATLAB_STORAGE_DIR=storage/converted


Создавать .env необязательно. Без него используются значения по умолчанию.

## Запуск

В активированном виртуальном окружении выполните:

powershell
python -m uvicorn convert:app --reload


После запуска доступны следующие адреса:



http://127.0.0.1:8000/  Информация о сервисе 
http://127.0.0.1:8000/health  Проверка состояния 
http://127.0.0.1:8000/docs  Swagger UI 

Чтобы остановить приложение, нажмите Ctrl+C в терминале.

Проверка через Swagger UI

Откройте http://127.0.0.1:8000/docs.

DOCX в PDF

1. Раскройте POST /api/v1/convert.
2. Нажмите Try it out.
3. В поле file выберите samples/demo_request.docx.
4. В поле output_format укажите pdf.
5. Нажмите Execute.
6. В ответе найдите file_id.
7. Откройте GET /api/v1/files/{file_id}, вставьте идентификатор и выполните запрос. Ниже браузер получит ссылку на PDF-файл.

Для этой операции LibreOffice должен быть установлен на компьютере.

PNG в JPEG

В POST /api/v1/convert выберите samples/equipment_card.png, укажите jpeg в поле output_format и нажмите Execute. Скачайте результат через GET /api/v1/files/{file_id}.

JPEG в PNG

Загрузите JPEG-файл, полученный на предыдущем шаге, в POST /api/v1/convert. В поле output_format укажите png. Результат можно скачать по идентификатору из ответа.

Проверка ошибки

Создайте файл notes.txt с произвольным текстом. Загрузите его в POST /api/v1/convert и укажите pdf в поле output_format.

Сервис должен вернуть HTTP 400 и сообщение о неподдерживаемой комбинации форматов.

Методы API


GET | / | Информация о сервисе |
| GET | /health | Проверка состояния |
| POST | /api/v1/convert | Загрузка и преобразование файла |
| GET | /api/v1/files/{file_id} | Скачивание результата |

POST /api/v1/convert

Запрос отправляется в формате multipart/form-data.

Поля запроса:

- file — исходный файл;
- output_format — формат результата: pdf, jpeg или png.

Разрешённые сочетания:


| DOCX | PDF |
| PNG | JPEG |
| JPEG | PNG |

Пример успешного ответа:

json
{
  "message": "Файл успешно преобразован.",
  "file_id": "0123456789abcdef0123456789abcdef",
  "source_filename": "demo_request.docx",
  "source_format": "docx",
  "output_format": "pdf",
  "download_url": "/api/v1/files/0123456789abcdef0123456789abcdef"
}


 GET /api/v1/files/{file_id}

Метод возвращает готовый файл. Значение file_id берётся из ответа на запрос конвертации.

Коды ошибок


| 400 | Пустой файл, неподдерживаемый формат или повреждённый файл |
| 413 | Размер файла превышает установленный предел |
| 404 | Файл с указанным идентификатором не найден |
| 500 | Не удалось сохранить результат |

Примечания

Максимальный размер файла по умолчанию — 15 МБ.
Для DOCX в PDF требуется установленный LibreOffice.
PNG с прозрачными областями при преобразовании в JPEG сохраняется на белом фоне.
Результаты сохраняются в `storage/converted`. Каталог не очищается автоматически.

