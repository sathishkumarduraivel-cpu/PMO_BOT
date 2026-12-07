"""LibreOffice conversion (Office -> PDF) and page thumbnails for previews."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from ..config import settings


def soffice_available() -> bool:
    return shutil.which(settings.SOFFICE_BIN) is not None


def to_pdf(src: str, out_dir: Optional[str] = None, timeout: int = 120) -> Optional[str]:
    if not soffice_available():
        return None
    out_dir = out_dir or str(Path(src).parent)
    with tempfile.TemporaryDirectory() as profile:
        cmd = [settings.SOFFICE_BIN, f"-env:UserInstallation=file://{profile}", "--headless",
               "--convert-to", "pdf", "--outdir", out_dir, src]
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=timeout)
        except (subprocess.SubprocessError, OSError):
            return None
    pdf = Path(out_dir) / (Path(src).stem + ".pdf")
    return str(pdf) if pdf.exists() else None


def thumbnails(pdf_path: str, out_dir: str, width: int = 640, max_pages: int = 40) -> list[str]:
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return []
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(pdf_path)
    out = []
    for i in range(min(len(doc), max_pages)):
        page = doc[i]
        scale = width / page.get_width()
        img = page.render(scale=scale).to_pil()
        p = Path(out_dir) / f"page_{i + 1:02d}.png"
        img.save(p)
        out.append(str(p))
    return out
