"""Convert PPTX independently; verify one exact slide-sized PDF page per slide."""
from decimal import Decimal
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from pptx import Presentation
from pypdf import PdfReader, PdfWriter
from pypdf.generic import FloatObject, RectangleObject

from ppb.modular.prerequisites import office_backend, office_problem

EMU_PER_POINT = Decimal(12700)
MAX_ROUNDING_PT = Decimal('0.15')
EXACT_BOX_TOLERANCE_PT = Decimal('0.0001')


def _convert(source, directory):
    if problem := office_problem():
        raise RuntimeError(problem + " Your PPTX was not changed.")
    helper, engine = office_backend()
    if helper:
        command = [sys.executable, helper, str(source), 'pdf', str(directory)]
    else:
        command = [engine, f'-env:UserInstallation={(directory / "profile").as_uri()}', '--headless', '--norestore', '--convert-to', 'pdf:impress_pdf_Export', '--outdir', str(directory), str(source)]
    try:
        result = subprocess.run(command, shell=False, capture_output=True, text=True, errors='replace', timeout=180)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError('PDF conversion timed out. Your PPTX was not changed.') from exc
    pdf = directory / f'{source.stem}.pdf'
    if result.returncode or not pdf.is_file():
        raise RuntimeError(f'LibreOffice PDF conversion failed: {(result.stderr or result.stdout).strip()}')
    return pdf


def _dimensions(box):
    return tuple(Decimal(str(v)) for v in box)


def _check(reader, count, expected, tolerance):
    if len(reader.pages) != count:
        raise ValueError(f'PDF page count mismatch: expected {count}, got {len(reader.pages)}')
    for i, page in enumerate(reader.pages, 1):
        if page.rotation % 360 or page.user_unit != 1:
            raise ValueError(f'PDF page {i} has an unsupported rotation or user unit')
        for box in (page.mediabox, page.cropbox):
            if any(abs(a-b) > tolerance for a, b in zip(_dimensions(box), expected)):
                raise ValueError(f'PDF page {i} is not slide-sized; expected {expected[2]} × {expected[3]} pt. No PDF replaced.')


def export_pdf(pptx, output, *, converter=None):
    source, target = Path(pptx).resolve(), Path(output).resolve()
    if source.suffix.lower() != '.pptx' or target.suffix.lower() != '.pdf' or source == target:
        raise ValueError('Choose a PPTX source and a separate .pdf destination')
    if not source.is_file():
        raise FileNotFoundError(f"PPTX source not found: {source}. Build it before exporting PDF.")
    deck = Presentation(source)
    expected = (Decimal(0), Decimal(0), Decimal(deck.slide_width) / EMU_PER_POINT, Decimal(deck.slide_height) / EMU_PER_POINT)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='ppb-pdf-', dir=target.parent) as work:
        directory = Path(work)
        from ppb.rendering.native_show import remove_panels_for_static_export
        if remove_panels_for_static_export(deck):
            source = directory / 'static-original-content.pptx'
            deck.save(source)
        converted = (converter or _convert)(source, directory)
        reader = PdfReader(converted)
        _check(reader, len(deck.slides), expected, MAX_ROUNDING_PT)
        writer = PdfWriter(clone_from=reader)
        for page in writer.pages:
            page.mediabox = RectangleObject([FloatObject(str(v)) for v in expected])
            page.cropbox = RectangleObject([FloatObject(str(v)) for v in expected])
        verified = directory / 'verified-output.pdf'
        writer.write(verified)
        _check(PdfReader(verified), len(deck.slides), expected, EXACT_BOX_TOLERANCE_PT)
        os.replace(verified, target)
    return Path(output)
