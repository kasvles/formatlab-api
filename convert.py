"""FormatLab: учебный REST API для конвертации документов и изображений."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from dotenv import load_dotenv


PROJECT_DIR = Path(__file__).resolve().parent
load_dotenv(PROJECT_DIR / ".env")
_storage_setting = Path(os.getenv("FORMATLAB_STORAGE_DIR", "storage/converted"))
STORAGE_DIR = _storage_setting if _storage_setting.is_absolute() else PROJECT_DIR / _storage_setting
MAX_UPLOAD_MB = int(os.getenv("FORMATLAB_MAX_UPLOAD_MB", "15"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024

# Для каждой поддерживаемой операции явно указаны расширения входа и результата.
SUPPORTED_CONVERSIONS = {
    (".docx", "pdf"): ".pdf",
    (".png", "jpeg"): ".jpg",
    (".jpg", "png"): ".png",
    (".jpeg", "png"): ".png",
}

app = FastAPI(
    title="FormatLab API",
    version="1.0.0",
    description=(
        "Учебный сервис для преобразования DOCX в PDF, PNG в JPEG "
        "и JPEG в PNG. После обработки файл доступен по ID."
    ),
)


class ConversionError(Exception):
    """Ошибка, которую можно безопасно показать пользователю API."""


def clean_filename(filename: str | None) -> str:
    """Оставляет только имя файла, убирая пути из Windows и Unix."""
    raw_name = (filename or "uploaded_file").replace("\\", "/")
    name = raw_name.rsplit("/", 1)[-1].strip()
    return name or "uploaded_file"


def is_valid_docx(file_path: Path) -> bool:
    """Проверяет основные элементы DOCX-контейнера (DOCX является ZIP-архивом)."""
    try:
        with ZipFile(file_path) as archive:
            entries = set(archive.namelist())
            return "[Content_Types].xml" in entries and "word/document.xml" in entries
    except (BadZipFile, OSError):
        return False


def find_libreoffice() -> str | None:
    """Находит исполняемый файл LibreOffice в PATH или стандартных папках ОС."""
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found

    candidates = [
        Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
        Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def docx_to_pdf(source: Path, work_dir: Path) -> Path:
    """Преобразует DOCX в PDF при помощи LibreOffice в безоконном режиме."""
    executable = find_libreoffice()
    if not executable:
        raise ConversionError(
            "Для DOCX → PDF нужен LibreOffice. Установите его и перезапустите API."
        )

    try:
        result = subprocess.run(
            [
                executable,
                "--headless",
                "--convert-to",
                "pdf:writer_pdf_Export",
                "--outdir",
                str(work_dir),
                str(source),
            ],
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ConversionError("LibreOffice не завершил конвертацию за отведённое время.") from exc
    except OSError as exc:
        raise ConversionError(f"Не удалось запустить LibreOffice: {exc}") from exc

    result_path = work_dir / f"{source.stem}.pdf"
    if result.returncode != 0 or not result_path.is_file() or result_path.stat().st_size == 0:
        diagnostic = (result.stderr or result.stdout or "Нет подробностей от LibreOffice.").strip()
        raise ConversionError(f"Не удалось преобразовать DOCX в PDF. {diagnostic}")
    return result_path


def image_to_target(source: Path, target_format: str, work_dir: Path) -> Path:
    """Проверяет содержимое изображения и сохраняет его в целевом формате."""
    try:
        with Image.open(source) as check_image:
            actual_format = (check_image.format or "").upper()
            check_image.verify()

        expected_formats = {
            ".png": "PNG",
            ".jpg": "JPEG",
            ".jpeg": "JPEG",
        }
        expected = expected_formats[source.suffix.lower()]
        if actual_format != expected:
            raise ConversionError(
                f"Расширение файла не соответствует его содержимому: ожидался {expected}."
            )

        with Image.open(source) as image:
            if target_format == "jpeg":
                # JPEG не поддерживает прозрачность. Прозрачные области PNG кладём на белый фон.
                rgba = image.convert("RGBA")
                background = Image.new("RGB", rgba.size, "white")
                background.paste(rgba, mask=rgba.getchannel("A"))
                output = work_dir / "converted.jpg"
                background.save(output, format="JPEG", quality=92, optimize=True)
                return output

            output = work_dir / "converted.png"
            image.save(output, format="PNG", optimize=True)
            return output

    except UnidentifiedImageError as exc:
        raise ConversionError("Файл не распознан как изображение PNG или JPEG.") from exc
    except (OSError, ValueError) as exc:
        raise ConversionError("Изображение повреждено или не поддерживается.") from exc


def convert_file(source: Path, target_format: str, work_dir: Path) -> Path:
    """Выбирает нужный конвертер после предварительной проверки расширения."""
    extension = source.suffix.lower()
    if extension == ".docx" and target_format == "pdf":
        if not is_valid_docx(source):
            raise ConversionError("Загруженный файл не является корректным документом DOCX.")
        return docx_to_pdf(source, work_dir)

    if (extension, target_format) in SUPPORTED_CONVERSIONS:
        return image_to_target(source, target_format, work_dir)

    raise ConversionError(
        "Такая конвертация не поддерживается. Доступно: DOCX → PDF, PNG → JPEG, JPEG → PNG."
    )


@app.get("/", tags=["Сервис"])
def service_info() -> dict:
    """Краткая информация о сервисе и адрес интерактивной документации."""
    return {
        "service": "FormatLab API",
        "status": "ready",
        "docs": "/docs",
        "available_conversions": ["DOCX → PDF", "PNG → JPEG", "JPEG → PNG"],
    }


@app.get("/health", tags=["Сервис"])
def health_check() -> dict:
    return {"status": "ok"}


@app.post("/api/v1/convert", status_code=201, tags=["Конвертация"])
async def create_conversion(
    file: UploadFile = File(..., description="Исходный файл DOCX, PNG или JPEG"),
    output_format: str = Form(..., description="Формат результата: pdf, jpeg или png"),
) -> dict:
    """Принимает файл, преобразует его и возвращает ID и ссылку для скачивания."""
    original_name = clean_filename(file.filename)
    extension = Path(original_name).suffix.lower()
    target_format = output_format.lower().strip()

    if not target_format:
        raise HTTPException(status_code=400, detail="Не указан выходной формат.")
    if (extension, target_format) not in SUPPORTED_CONVERSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                "Неподдерживаемая комбинация форматов. "
                "Разрешено: DOCX → PDF, PNG → JPEG, JPEG → PNG."
            ),
        )

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()

    if not content:
        raise HTTPException(status_code=400, detail="Получен пустой файл.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Файл превышает допустимый размер {MAX_UPLOAD_MB} МБ.",
        )

    file_id = uuid4().hex
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    try:
        with tempfile.TemporaryDirectory(prefix="formatlab_") as temporary_folder:
            work_dir = Path(temporary_folder)
            # Не используем имя, переданное клиентом, как путь на диске.
            source = work_dir / f"source{extension}"
            source.write_bytes(content)

            try:
                converted = convert_file(source, target_format, work_dir)
            except ConversionError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            final_extension = SUPPORTED_CONVERSIONS[(extension, target_format)]
            final_path = STORAGE_DIR / f"{file_id}{final_extension}"
            shutil.copy2(converted, final_path)

    except HTTPException:
        raise
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Не удалось сохранить результат конвертации.") from exc

    return {
        "message": "Файл успешно преобразован.",
        "file_id": file_id,
        "source_filename": original_name,
        "source_format": extension.lstrip("."),
        "output_format": target_format,
        "download_url": f"/api/v1/files/{file_id}",
    }


@app.get("/api/v1/files/{file_id}", tags=["Скачивание"])
def download_conversion(file_id: str) -> FileResponse:
    """Возвращает готовый файл по его уникальному ID."""
    if len(file_id) != 32 or any(char not in "0123456789abcdef" for char in file_id.lower()):
        raise HTTPException(status_code=400, detail="Некорректный идентификатор файла.")

    matches = list(STORAGE_DIR.glob(f"{file_id}.*"))
    if not matches:
        raise HTTPException(status_code=404, detail="Результат не найден. Проверьте ID конвертации.")

    result_path = matches[0]
    content_types = {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg",
        ".png": "image/png",
    }
    return FileResponse(
        path=result_path,
        media_type=content_types.get(result_path.suffix.lower(), "application/octet-stream"),
        filename=f"formatlab_result{result_path.suffix.lower()}",
    )
