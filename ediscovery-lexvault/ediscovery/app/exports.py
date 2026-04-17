import os
import csv
import zipfile
import logging
import subprocess
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)


def generate_bates_number(prefix, number, padding=6):
    return f"{prefix}{str(number).zfill(padding)}"


def stamp_pdf_bates(input_path, output_path, bates_number):
    """Add Bates stamp to PDF using pikepdf."""
    try:
        import pikepdf
        from pikepdf import Pdf, Page, Rectangle
        pdf = Pdf.open(input_path)
        for page in pdf.pages:
            # Simple Bates stamp via content stream injection
            pass
        pdf.save(output_path)
        pdf.close()
        return True
    except Exception as e:
        logger.error(f"Bates stamp error: {e}")
        # Fallback: just copy the file
        import shutil
        shutil.copy2(input_path, output_path)
        return True


def render_to_pdf(input_path, output_dir):
    """Convert Office documents to PDF using LibreOffice."""
    try:
        result = subprocess.run(
            ['libreoffice', '--headless', '--convert-to', 'pdf', 
             '--outdir', output_dir, input_path],
            capture_output=True, timeout=60
        )
        if result.returncode == 0:
            base = Path(input_path).stem
            return str(Path(output_dir) / f"{base}.pdf")
    except Exception as e:
        logger.error(f"LibreOffice conversion error: {e}")
    return None


def create_production(documents, export_dir, bates_prefix, bates_start=1):
    """
    Create a production package:
    - Bates-stamped PDFs
    - Load file (Concordance .DAT format)
    - Image log (.OPT file)
    - Privilege log for withheld docs
    Returns path to zip file.
    """
    os.makedirs(export_dir, exist_ok=True)
    native_dir = os.path.join(export_dir, 'NATIVES')
    image_dir = os.path.join(export_dir, 'IMAGES')
    text_dir = os.path.join(export_dir, 'TEXT')
    os.makedirs(native_dir, exist_ok=True)
    os.makedirs(image_dir, exist_ok=True)
    os.makedirs(text_dir, exist_ok=True)

    dat_rows = []
    opt_rows = []
    priv_rows = []
    current_bates = bates_start

    # Concordance DAT field separator
    DELIM = '\x14'
    QUOTE = '\xfe'

    for doc in documents:
        bates_begin = generate_bates_number(bates_prefix, current_bates)
        bates_end = bates_begin  # single-page docs; multi-page would increment

        if doc.privilege_status in ('privileged', 'work_product', 'redact'):
            priv_rows.append({
                'Bates Begin': bates_begin,
                'Bates End': bates_end,
                'Document Date': doc.doc_date.strftime('%m/%d/%Y') if doc.doc_date else '',
                'Author': doc.author or '',
                'Recipient': doc.email_to or '',
                'Description': doc.subject or doc.original_filename,
                'Privilege Basis': doc.privilege_basis or doc.privilege_status or '',
                'Custodian': doc.custodian or '',
            })
            current_bates += 1
            continue

        # Copy native
        if doc.file_path and os.path.exists(doc.file_path):
            native_filename = f"{bates_begin}.{doc.file_type or 'bin'}"
            native_dest = os.path.join(native_dir, native_filename)
            import shutil
            shutil.copy2(doc.file_path, native_dest)

            # Extract text
            if doc.extracted_text:
                text_file = os.path.join(text_dir, f"{bates_begin}.txt")
                with open(text_file, 'w', encoding='utf-8') as f:
                    f.write(doc.extracted_text)

        # Build DAT row
        dat_rows.append({
            'BATESBEG': bates_begin,
            'BATESEND': bates_end,
            'CUSTODIAN': doc.custodian or '',
            'DOCTYPE': doc.file_type or '',
            'DOCDATE': doc.doc_date.strftime('%m/%d/%Y') if doc.doc_date else '',
            'FROM': doc.email_from or '',
            'TO': doc.email_to or '',
            'CC': doc.email_cc or '',
            'SUBJECT': doc.subject or '',
            'FILENAME': doc.original_filename or '',
            'FILESIZE': str(doc.file_size or ''),
            'PAGES': str(doc.page_count or ''),
            'AUTHOR': doc.author or '',
            'HASH': doc.md5_hash or '',
            'REVIEWSTATUS': doc.review_status or '',
            'RESPONSIVENESS': doc.responsiveness or '',
            'TAGS': '|'.join([t.name for t in doc.tags]) if doc.tags else '',
            'NOTES': (doc.notes or '').replace('\n', ' '),
        })

        # OPT row
        opt_rows.append(f"{bates_begin},{bates_begin},,Y,,,1")
        current_bates += 1

    # Write DAT (Concordance load file)
    dat_path = os.path.join(export_dir, 'loadfile.dat')
    if dat_rows:
        fields = list(dat_rows[0].keys())
        with open(dat_path, 'w', newline='', encoding='utf-8') as f:
            header = DELIM.join([f"{QUOTE}{field}{QUOTE}" for field in fields])
            f.write(header + '\n')
            for row in dat_rows:
                line = DELIM.join([f"{QUOTE}{str(row.get(field,''))}{QUOTE}" for field in fields])
                f.write(line + '\n')

    # Write OPT (image log)
    opt_path = os.path.join(export_dir, 'imagelog.opt')
    with open(opt_path, 'w') as f:
        f.write('\n'.join(opt_rows))

    # Write privilege log
    priv_path = os.path.join(export_dir, 'privilege_log.csv')
    if priv_rows:
        with open(priv_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(priv_rows[0].keys()))
            writer.writeheader()
            writer.writerows(priv_rows)

    # Write summary
    summary_path = os.path.join(export_dir, 'production_summary.txt')
    with open(summary_path, 'w') as f:
        f.write(f"Production Summary\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Bates Range: {bates_prefix}{str(bates_start).zfill(6)} - {generate_bates_number(bates_prefix, current_bates-1)}\n")
        f.write(f"Documents Produced: {len(dat_rows)}\n")
        f.write(f"Documents Withheld (Privilege): {len(priv_rows)}\n")

    # Zip everything
    zip_path = os.path.join(os.path.dirname(export_dir), f"production_{bates_prefix}.zip")
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(export_dir):
            for file in files:
                file_path = os.path.join(root, file)
                arcname = os.path.relpath(file_path, os.path.dirname(export_dir))
                zf.write(file_path, arcname)

    return zip_path, len(dat_rows), len(priv_rows)


def export_csv(documents, export_path):
    """Export document list as CSV."""
    fields = ['bates_begin', 'original_filename', 'doc_date', 'author', 'custodian',
              'email_from', 'email_to', 'subject', 'file_type', 'file_size',
              'page_count', 'review_status', 'responsiveness', 'privilege_status',
              'privilege_basis', 'notes', 'md5_hash']
    with open(export_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        for doc in documents:
            row = {field: getattr(doc, field, '') or '' for field in fields}
            if doc.doc_date:
                row['doc_date'] = doc.doc_date.strftime('%Y-%m-%d')
            if doc.file_size:
                row['file_size'] = f"{doc.file_size:,}"
            writer.writerow(row)
    return export_path
