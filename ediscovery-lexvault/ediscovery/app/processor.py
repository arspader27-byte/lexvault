import os
import hashlib
import logging
import mimetypes
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

# Try to import optional dependencies gracefully
try:
    import magic
    HAS_MAGIC = True
except ImportError:
    HAS_MAGIC = False

try:
    import tika
    from tika import parser as tika_parser
    tika.initVM()
    HAS_TIKA = True
except Exception:
    HAS_TIKA = False

try:
    import pdfplumber
    HAS_PDF = True
except ImportError:
    HAS_PDF = False

try:
    import pytesseract
    from PIL import Image
    HAS_OCR = True
except ImportError:
    HAS_OCR = False

try:
    from docx import Document as DocxDocument
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

try:
    import extract_msg
    HAS_MSG = True
except ImportError:
    HAS_MSG = False

try:
    from striprtf.striprtf import rtf_to_text
    HAS_RTF = True
except ImportError:
    HAS_RTF = False


def compute_hashes(file_path):
    md5 = hashlib.md5()
    sha256 = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            md5.update(chunk)
            sha256.update(chunk)
    return md5.hexdigest(), sha256.hexdigest()


def detect_mime_type(file_path):
    if HAS_MAGIC:
        try:
            return magic.from_file(file_path, mime=True)
        except Exception:
            pass
    mime, _ = mimetypes.guess_type(file_path)
    return mime or 'application/octet-stream'


def get_file_extension(filename):
    return Path(filename).suffix.lower().lstrip('.')


def extract_text_and_metadata(file_path, filename, mime_type=None):
    """
    Extract text and metadata from a file.
    Returns dict with: text, metadata dict, page_count
    """
    result = {
        'text': '',
        'metadata': {},
        'page_count': None,
        'error': None
    }

    ext = get_file_extension(filename)
    if not mime_type:
        mime_type = detect_mime_type(file_path)

    # --- PDF ---
    if ext == 'pdf' or 'pdf' in mime_type:
        result.update(_extract_pdf(file_path))

    # --- Word documents ---
    elif ext in ('docx', 'doc'):
        if ext == 'docx' and HAS_DOCX:
            result.update(_extract_docx(file_path))
        else:
            result.update(_extract_tika(file_path))

    # --- Email MSG ---
    elif ext == 'msg' and HAS_MSG:
        result.update(_extract_msg(file_path))

    # --- RTF ---
    elif ext == 'rtf' and HAS_RTF:
        result.update(_extract_rtf(file_path))

    # --- Plain text ---
    elif ext in ('txt', 'text', 'csv', 'log', 'md'):
        result.update(_extract_text(file_path))

    # --- Images (OCR) ---
    elif ext in ('jpg', 'jpeg', 'png', 'tiff', 'tif', 'bmp') and HAS_OCR:
        result.update(_extract_image_ocr(file_path))

    # --- Excel ---
    elif ext in ('xlsx', 'xls'):
        result.update(_extract_tika(file_path))

    # --- Tika catch-all ---
    elif HAS_TIKA:
        result.update(_extract_tika(file_path))

    else:
        result['error'] = f'Unsupported file type: {ext}'

    return result


def _extract_pdf(file_path):
    result = {'text': '', 'metadata': {}, 'page_count': None}
    if not HAS_PDF:
        return _extract_tika(file_path)
    try:
        with pdfplumber.open(file_path) as pdf:
            result['page_count'] = len(pdf.pages)
            text_parts = []
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text_parts.append(t)
            result['text'] = '\n\n'.join(text_parts)
            if pdf.metadata:
                m = pdf.metadata
                if m.get('Author'):
                    result['metadata']['author'] = m['Author']
                if m.get('CreationDate'):
                    result['metadata']['doc_date'] = _parse_pdf_date(m['CreationDate'])
                if m.get('Title'):
                    result['metadata']['subject'] = m['Title']
        # OCR fallback for scanned PDFs
        if not result['text'].strip() and HAS_OCR:
            result['text'] = _ocr_pdf_fallback(file_path)
    except Exception as e:
        result['error'] = str(e)
        if HAS_TIKA:
            return _extract_tika(file_path)
    return result


def _extract_docx(file_path):
    result = {'text': '', 'metadata': {}}
    try:
        doc = DocxDocument(file_path)
        result['text'] = '\n'.join([p.text for p in doc.paragraphs if p.text])
        core_props = doc.core_properties
        if core_props.author:
            result['metadata']['author'] = core_props.author
        if core_props.created:
            result['metadata']['doc_date'] = core_props.created
        if core_props.title:
            result['metadata']['subject'] = core_props.title
    except Exception as e:
        result['error'] = str(e)
    return result


def _extract_msg(file_path):
    result = {'text': '', 'metadata': {}}
    try:
        msg = extract_msg.Message(file_path)
        parts = []
        if msg.subject:
            parts.append(f"Subject: {msg.subject}")
        if msg.sender:
            parts.append(f"From: {msg.sender}")
        if msg.to:
            parts.append(f"To: {msg.to}")
        if msg.cc:
            parts.append(f"CC: {msg.cc}")
        if msg.date:
            parts.append(f"Date: {msg.date}")
        parts.append("")
        if msg.body:
            parts.append(msg.body)
        result['text'] = '\n'.join(parts)
        result['metadata'] = {
            'email_from': msg.sender,
            'email_to': msg.to,
            'email_cc': msg.cc,
            'subject': msg.subject,
            'doc_date': msg.date if isinstance(msg.date, datetime) else None,
        }
        msg.close()
    except Exception as e:
        result['error'] = str(e)
    return result


def _extract_rtf(file_path):
    result = {'text': '', 'metadata': {}}
    try:
        with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
            rtf = f.read()
        result['text'] = rtf_to_text(rtf)
    except Exception as e:
        result['error'] = str(e)
    return result


def _extract_text(file_path):
    result = {'text': '', 'metadata': {}}
    for enc in ['utf-8', 'latin-1', 'cp1252']:
        try:
            with open(file_path, 'r', encoding=enc, errors='replace') as f:
                result['text'] = f.read()
            break
        except Exception:
            continue
    return result


def _extract_image_ocr(file_path):
    result = {'text': '', 'metadata': {}, 'page_count': 1}
    try:
        img = Image.open(file_path)
        result['text'] = pytesseract.image_to_string(img)
    except Exception as e:
        result['error'] = str(e)
    return result


def _ocr_pdf_fallback(file_path):
    try:
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            subprocess.run(['pdftoppm', '-r', '150', file_path, f'{tmpdir}/page'], 
                         capture_output=True, timeout=120)
            texts = []
            for img_file in sorted(Path(tmpdir).glob('page-*.ppm')):
                img = Image.open(str(img_file))
                texts.append(pytesseract.image_to_string(img))
            return '\n\n'.join(texts)
    except Exception:
        return ''


def _extract_tika(file_path):
    result = {'text': '', 'metadata': {}}
    if not HAS_TIKA:
        return result
    try:
        parsed = tika_parser.from_file(file_path)
        result['text'] = parsed.get('content', '') or ''
        meta = parsed.get('metadata', {})
        if meta:
            author = meta.get('Author') or meta.get('creator') or meta.get('dc:creator')
            if author:
                result['metadata']['author'] = author if isinstance(author, str) else author[0]
            title = meta.get('title') or meta.get('dc:title')
            if title:
                result['metadata']['subject'] = title if isinstance(title, str) else title[0]
            date = meta.get('Creation-Date') or meta.get('created') or meta.get('date')
            if date:
                result['metadata']['doc_date'] = _parse_date_flexible(date if isinstance(date, str) else date[0])
    except Exception as e:
        result['error'] = str(e)
    return result


def _parse_pdf_date(date_str):
    if not date_str:
        return None
    try:
        clean = date_str.replace("D:", "").split("+")[0].split("-")[0].split("Z")[0]
        return datetime.strptime(clean[:14], "%Y%m%d%H%M%S")
    except Exception:
        return None


def _parse_date_flexible(date_str):
    if not date_str:
        return None
    from dateutil import parser as dateutil_parser
    try:
        return dateutil_parser.parse(date_str)
    except Exception:
        return None


def process_document(file_path, filename, custodian=None):
    """
    Full processing pipeline for a single document.
    Returns a dict ready to populate Document model fields.
    """
    stat = os.stat(file_path)
    md5, sha256 = compute_hashes(file_path)
    mime_type = detect_mime_type(file_path)
    ext = get_file_extension(filename)

    extraction = extract_text_and_metadata(file_path, filename, mime_type)

    return {
        'file_size': stat.st_size,
        'file_type': ext,
        'mime_type': mime_type,
        'md5_hash': md5,
        'sha256_hash': sha256,
        'extracted_text': extraction.get('text', ''),
        'page_count': extraction.get('page_count'),
        'processing_status': 'error' if extraction.get('error') and not extraction.get('text') else 'complete',
        'processing_error': extraction.get('error'),
        'custodian': custodian,
        **extraction.get('metadata', {})
    }
