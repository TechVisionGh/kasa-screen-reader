"""Local reading of text files and Word Open XML documents."""

from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

MAX_DOCUMENT_BYTES = 8 * 1024 * 1024
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def word_paragraph(paragraph: ElementTree.Element) -> str:
    kinds = {WORD + "tab": "\t", WORD + "br": "\n", WORD + "cr": "\n"}
    return "".join((node.text or "") if node.tag == WORD + "t" else kinds.get(node.tag, "")
                   for node in paragraph.iter())


def read_typed_file(path: Path) -> list[str]:
    if path.suffix.casefold() == ".docx":
        try:
            with ZipFile(path) as archive:
                member = archive.getinfo("word/document.xml")
                if member.file_size > MAX_DOCUMENT_BYTES:
                    raise ValueError("The Word document is too large for this reader.")
                root = ElementTree.fromstring(archive.read(member))
        except (BadZipFile, KeyError, ElementTree.ParseError) as exc:
            raise ValueError("The file is not a readable Word document.") from exc
        body = root.find(WORD + "body")
        if body is None:
            return []
        lines = []
        for item in body:
            if item.tag == WORD + "p":
                lines.extend(word_paragraph(item).split("\n"))
            elif item.tag == WORD + "tbl":
                for row in item.findall(WORD + "tr"):
                    cells = [" ".join(word_paragraph(p) for p in cell.iter(WORD + "p")).strip() or "blank"
                             for cell in row.findall(WORD + "tc")]
                    if cells:
                        lines.append(", ".join(cells))
        return lines
    with path.open("rb") as file:
        data = file.read(MAX_DOCUMENT_BYTES + 1)
    if len(data) > MAX_DOCUMENT_BYTES:
        raise ValueError("The text file is too large for this reader.")
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    return data.decode(encoding).splitlines()
