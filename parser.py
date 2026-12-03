import os
import subprocess
from docx import Document as DocxDocument
from PyPDF2 import PdfReader
from odf.opendocument import load
from odf.text import P


def extract_text_with_textutil(path, extension_label):
    if os.uname().sysname != "Darwin":
        raise ValueError(f"Los archivos {extension_label} solo están soportados de forma nativa en macOS.")

    try:
        result = subprocess.run(
            ["textutil", "-convert", "txt", "-stdout", "-encoding", "UTF-8", path],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise ValueError(f"No se encontró la utilidad textutil de macOS para leer archivos {extension_label}.") from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"No se pudo convertir el archivo {extension_label} a texto.") from exc

    return result.stdout.strip()


def extract_text_from_file(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".txt":
        with open(path, "r", encoding="utf-8", errors="ignore") as file:
            return file.read()
    if ext == ".pdf":
        reader = PdfReader(path)
        text_parts = []
        for page in reader.pages:
            text_parts.append(page.extract_text() or "")
        return "\n\n".join(text_parts)
    if ext == ".doc":
        return extract_text_with_textutil(path, "DOC")
    if ext == ".rtf":
        return extract_text_with_textutil(path, "RTF")
    if ext == ".docx":
        doc = DocxDocument(path)
        return "\n\n".join(paragraph.text for paragraph in doc.paragraphs)
    if ext == ".odt":
        document = load(path)
        paragraphs = document.getElementsByType(P)

        def extract_text(node):
            text = []
            if node.nodeType == node.TEXT_NODE:
                text.append(node.data)
            for child in getattr(node, "childNodes", []):
                text.extend(extract_text(child))
            return text

        text_parts = ["".join(extract_text(paragraph)).strip() for paragraph in paragraphs]
        return "\n\n".join(part for part in text_parts if part)
    raise ValueError("Formato no compatible. Usa TXT, PDF, DOC, DOCX, RTF u ODT.")
