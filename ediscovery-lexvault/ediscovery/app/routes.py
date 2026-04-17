import os
import uuid
import logging
import threading
from pathlib import Path
from datetime import datetime
from flask import (Blueprint, render_template, request, jsonify,
                   redirect, url_for, send_file, flash, current_app)
from werkzeug.utils import secure_filename
from .database import db, Matter, Document, Tag, ReviewHistory, Production
from .processor import process_document, compute_hashes, detect_mime_type
from .search import index_document, search_documents, delete_document as search_delete, delete_matter_documents
from .exports import create_production, export_csv

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {
    'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx',
    'txt', 'rtf', 'msg', 'eml', 'htm', 'html',
    'jpg', 'jpeg', 'png', 'tiff', 'tif', 'bmp',
    'csv', 'zip'
}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def register_routes(app):
    # ── PAGES ──────────────────────────────────────────────────────────────────

    @app.route('/')
    def index():
        matters = Matter.query.order_by(Matter.created_at.desc()).all()
        return render_template('index.html', matters=matters)

    @app.route('/matter/<matter_id>')
    def matter_view(matter_id):
        matter = Matter.query.get_or_404(matter_id)
        tags = Tag.query.filter_by(matter_id=matter_id).all()
        return render_template('matter.html', matter=matter, tags=tags)

    @app.route('/matter/<matter_id>/review/<doc_id>')
    def review_view(matter_id, doc_id):
        matter = Matter.query.get_or_404(matter_id)
        doc = Document.query.get_or_404(doc_id)
        tags = Tag.query.filter_by(matter_id=matter_id).all()
        # Get prev/next for navigation
        all_ids = [str(d.id) for d in Document.query.filter_by(matter_id=matter_id)
                   .order_by(Document.created_at).all()]
        current_idx = all_ids.index(doc_id) if doc_id in all_ids else 0
        prev_id = all_ids[current_idx - 1] if current_idx > 0 else None
        next_id = all_ids[current_idx + 1] if current_idx < len(all_ids) - 1 else None
        return render_template('review.html', matter=matter, doc=doc, tags=tags,
                               prev_id=prev_id, next_id=next_id,
                               position=current_idx + 1, total=len(all_ids))

    # ── MATTERS API ────────────────────────────────────────────────────────────

    @app.route('/api/matters', methods=['GET'])
    def list_matters():
        matters = Matter.query.order_by(Matter.created_at.desc()).all()
        return jsonify([m.to_dict() for m in matters])

    @app.route('/api/matters', methods=['POST'])
    def create_matter():
        data = request.json
        if not data or not data.get('name'):
            return jsonify({'error': 'Name required'}), 400
        matter = Matter(
            name=data['name'],
            description=data.get('description', ''),
            client_name=data.get('client_name', ''),
            matter_number=data.get('matter_number', f"M-{datetime.now().strftime('%Y%m%d%H%M%S')}"),
        )
        db.session.add(matter)
        db.session.commit()
        return jsonify(matter.to_dict()), 201

    @app.route('/api/matters/<matter_id>', methods=['DELETE'])
    def delete_matter(matter_id):
        matter = Matter.query.get_or_404(matter_id)
        delete_matter_documents(matter_id)
        db.session.delete(matter)
        db.session.commit()
        return jsonify({'ok': True})

    # ── DOCUMENTS API ──────────────────────────────────────────────────────────

    @app.route('/api/matters/<matter_id>/documents', methods=['GET'])
    def list_documents(matter_id):
        matter = Matter.query.get_or_404(matter_id)
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 50))
        query = request.args.get('q', '').strip()
        filters = {
            'review_status': request.args.get('review_status'),
            'responsiveness': request.args.get('responsiveness'),
            'privilege_status': request.args.get('privilege_status'),
            'file_type': request.args.get('file_type'),
            'custodian': request.args.get('custodian'),
            'date_from': request.args.get('date_from'),
            'date_to': request.args.get('date_to'),
            'exclude_duplicates': request.args.get('exclude_duplicates') == 'true',
        }
        filters = {k: v for k, v in filters.items() if v}

        result = search_documents(matter_id, query=query, filters=filters,
                                  page=page, per_page=per_page)

        # If OpenSearch has no results and no query, fall back to DB
        if result['total'] == 0 and not query and not filters:
            q = Document.query.filter_by(matter_id=matter_id)
            total = q.count()
            docs = q.order_by(Document.created_at.desc())\
                    .offset((page-1)*per_page).limit(per_page).all()
            return jsonify({
                'documents': [d.to_dict() for d in docs],
                'total': total,
                'page': page,
                'per_page': per_page,
                'aggregations': {}
            })

        # Enrich search hits with DB data (for tags etc)
        doc_ids = [h['document_id'] for h in result['hits']]
        db_docs = {str(d.id): d for d in Document.query.filter(Document.id.in_(doc_ids)).all()}
        enriched = []
        for hit in result['hits']:
            db_doc = db_docs.get(hit['document_id'])
            if db_doc:
                d = db_doc.to_dict()
                d['_highlights'] = hit.get('_highlights', {})
                enriched.append(d)

        return jsonify({
            'documents': enriched,
            'total': result['total'],
            'page': page,
            'per_page': per_page,
            'aggregations': result.get('aggregations', {})
        })

    @app.route('/api/matters/<matter_id>/documents/<doc_id>', methods=['GET'])
    def get_document(matter_id, doc_id):
        doc = Document.query.filter_by(id=doc_id, matter_id=matter_id).first_or_404()
        return jsonify(doc.to_dict(include_text=True))

    @app.route('/api/matters/<matter_id>/upload', methods=['POST'])
    def upload_documents(matter_id):
        matter = Matter.query.get_or_404(matter_id)
        if 'files' not in request.files:
            return jsonify({'error': 'No files provided'}), 400

        files = request.files.getlist('files')
        custodian = request.form.get('custodian', '')
        results = []

        for file in files:
            if not file or not file.filename:
                continue
            if not allowed_file(file.filename):
                results.append({'filename': file.filename, 'status': 'rejected', 'reason': 'File type not allowed'})
                continue

            original_filename = file.filename
            safe_name = secure_filename(original_filename)
            file_id = str(uuid.uuid4())
            file_ext = Path(safe_name).suffix
            stored_filename = f"{file_id}{file_ext}"
            file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], stored_filename)

            file.save(file_path)

            # Check for duplicate
            md5, sha256 = compute_hashes(file_path)
            existing = Document.query.filter_by(matter_id=matter_id, md5_hash=md5).first()

            doc = Document(
                id=uuid.UUID(file_id),
                matter_id=matter_id,
                filename=stored_filename,
                original_filename=original_filename,
                file_path=file_path,
                md5_hash=md5,
                sha256_hash=sha256,
                custodian=custodian,
                processing_status='pending',
                is_duplicate=existing is not None,
                duplicate_of=existing.id if existing else None
            )
            db.session.add(doc)
            db.session.commit()

            # Process in background thread
            doc_id_str = str(doc.id)
            app_context = current_app._get_current_object()
            thread = threading.Thread(
                target=_process_document_bg,
                args=(app_context, doc_id_str, file_path, original_filename, custodian, matter_id)
            )
            thread.daemon = True
            thread.start()

            results.append({
                'filename': original_filename,
                'id': doc_id_str,
                'status': 'processing',
                'is_duplicate': doc.is_duplicate
            })

        return jsonify({'results': results, 'count': len(results)})

    @app.route('/api/matters/<matter_id>/documents/<doc_id>', methods=['PATCH'])
    def update_document(matter_id, doc_id):
        doc = Document.query.filter_by(id=doc_id, matter_id=matter_id).first_or_404()
        data = request.json
        updatable = ['review_status', 'responsiveness', 'privilege_status',
                     'privilege_basis', 'notes', 'custodian', 'author',
                     'doc_date', 'subject', 'bates_begin', 'bates_end']
        for field in updatable:
            if field in data:
                old_val = getattr(doc, field)
                new_val = data[field]
                if field == 'doc_date' and new_val:
                    try:
                        new_val = datetime.fromisoformat(new_val.replace('Z',''))
                    except Exception:
                        pass
                if str(old_val) != str(new_val):
                    history = ReviewHistory(document_id=doc.id, field_changed=field,
                                           old_value=str(old_val), new_value=str(new_val))
                    db.session.add(history)
                setattr(doc, field, new_val)
        db.session.commit()
        # Re-index
        _index_doc(doc)
        return jsonify(doc.to_dict())

    @app.route('/api/matters/<matter_id>/documents/<doc_id>', methods=['DELETE'])
    def delete_document_route(matter_id, doc_id):
        doc = Document.query.filter_by(id=doc_id, matter_id=matter_id).first_or_404()
        search_delete(doc_id)
        db.session.delete(doc)
        db.session.commit()
        return jsonify({'ok': True})

    @app.route('/api/matters/<matter_id>/documents/<doc_id>/tags', methods=['POST'])
    def add_tag(matter_id, doc_id):
        doc = Document.query.filter_by(id=doc_id, matter_id=matter_id).first_or_404()
        data = request.json
        tag_id = data.get('tag_id')
        tag = Tag.query.filter_by(id=tag_id, matter_id=matter_id).first_or_404()
        if tag not in doc.tags:
            doc.tags.append(tag)
            db.session.commit()
            _index_doc(doc)
        return jsonify(doc.to_dict())

    @app.route('/api/matters/<matter_id>/documents/<doc_id>/tags/<tag_id>', methods=['DELETE'])
    def remove_tag(matter_id, doc_id, tag_id):
        doc = Document.query.filter_by(id=doc_id, matter_id=matter_id).first_or_404()
        tag = Tag.query.filter_by(id=tag_id, matter_id=matter_id).first_or_404()
        if tag in doc.tags:
            doc.tags.remove(tag)
            db.session.commit()
            _index_doc(doc)
        return jsonify(doc.to_dict())

    @app.route('/api/matters/<matter_id>/documents/<doc_id>/file')
    def serve_file(matter_id, doc_id):
        doc = Document.query.filter_by(id=doc_id, matter_id=matter_id).first_or_404()
        if not doc.file_path or not os.path.exists(doc.file_path):
            return jsonify({'error': 'File not found'}), 404
        return send_file(doc.file_path, as_attachment=False,
                         download_name=doc.original_filename,
                         mimetype=doc.mime_type or 'application/octet-stream')

    @app.route('/api/matters/<matter_id>/documents/<doc_id>/status')
    def document_status(matter_id, doc_id):
        doc = Document.query.filter_by(id=doc_id, matter_id=matter_id).first_or_404()
        return jsonify({'status': doc.processing_status, 'error': doc.processing_error})

    # ── TAGS API ───────────────────────────────────────────────────────────────

    @app.route('/api/matters/<matter_id>/tags', methods=['GET'])
    def list_tags(matter_id):
        tags = Tag.query.filter_by(matter_id=matter_id).all()
        return jsonify([t.to_dict() for t in tags])

    @app.route('/api/matters/<matter_id>/tags', methods=['POST'])
    def create_tag(matter_id):
        data = request.json
        tag = Tag(matter_id=matter_id, name=data['name'], color=data.get('color', '#4A90D9'))
        db.session.add(tag)
        db.session.commit()
        return jsonify(tag.to_dict()), 201

    @app.route('/api/matters/<matter_id>/tags/<tag_id>', methods=['DELETE'])
    def delete_tag(matter_id, tag_id):
        tag = Tag.query.filter_by(id=tag_id, matter_id=matter_id).first_or_404()
        db.session.delete(tag)
        db.session.commit()
        return jsonify({'ok': True})

    # ── BULK ACTIONS ───────────────────────────────────────────────────────────

    @app.route('/api/matters/<matter_id>/bulk', methods=['POST'])
    def bulk_update(matter_id):
        data = request.json
        doc_ids = data.get('doc_ids', [])
        action = data.get('action')
        value = data.get('value')

        docs = Document.query.filter(
            Document.matter_id == matter_id,
            Document.id.in_(doc_ids)
        ).all()

        for doc in docs:
            if action == 'set_review_status':
                doc.review_status = value
            elif action == 'set_responsiveness':
                doc.responsiveness = value
            elif action == 'set_privilege':
                doc.privilege_status = value
            elif action == 'add_tag':
                tag = Tag.query.filter_by(id=value, matter_id=matter_id).first()
                if tag and tag not in doc.tags:
                    doc.tags.append(tag)

        db.session.commit()
        for doc in docs:
            _index_doc(doc)
        return jsonify({'updated': len(docs)})

    # ── EXPORTS ────────────────────────────────────────────────────────────────

    @app.route('/api/matters/<matter_id>/export/csv')
    def export_matter_csv(matter_id):
        matter = Matter.query.get_or_404(matter_id)
        docs = Document.query.filter_by(matter_id=matter_id).all()
        export_dir = current_app.config['EXPORT_FOLDER']
        filename = f"{matter.matter_number or matter_id}_documents.csv"
        path = os.path.join(export_dir, filename)
        export_csv(docs, path)
        return send_file(path, as_attachment=True, download_name=filename)

    @app.route('/api/matters/<matter_id>/produce', methods=['POST'])
    def produce_matter(matter_id):
        matter = Matter.query.get_or_404(matter_id)
        data = request.json or {}
        bates_prefix = data.get('bates_prefix', 'PROD')
        bates_start = int(data.get('bates_start', 1))
        production_name = data.get('name', f"Production {datetime.now().strftime('%Y%m%d')}")
        scope = data.get('scope', 'responsive')

        q = Document.query.filter_by(matter_id=matter_id)
        if scope == 'responsive':
            q = q.filter(Document.responsiveness == 'responsive')
        elif scope == 'reviewed':
            q = q.filter(Document.review_status == 'reviewed')
        docs = q.all()

        if not docs:
            return jsonify({'error': 'No documents match the production criteria'}), 400

        export_dir = os.path.join(current_app.config['EXPORT_FOLDER'], f"prod_{uuid.uuid4().hex[:8]}")
        zip_path, produced, withheld = create_production(docs, export_dir, bates_prefix, bates_start)

        production = Production(
            matter_id=matter_id,
            name=production_name,
            bates_prefix=bates_prefix,
            bates_start=bates_start,
            document_count=produced,
            export_path=zip_path,
            status='complete'
        )
        db.session.add(production)
        db.session.commit()

        return send_file(zip_path, as_attachment=True,
                         download_name=f"production_{bates_prefix}.zip",
                         mimetype='application/zip')

    # ── STATS ──────────────────────────────────────────────────────────────────

    @app.route('/api/matters/<matter_id>/stats')
    def matter_stats(matter_id):
        total = Document.query.filter_by(matter_id=matter_id).count()
        reviewed = Document.query.filter_by(matter_id=matter_id, review_status='reviewed').count()
        responsive = Document.query.filter_by(matter_id=matter_id, responsiveness='responsive').count()
        privileged = Document.query.filter(
            Document.matter_id == matter_id,
            Document.privilege_status.in_(['privileged', 'work_product'])
        ).count()
        duplicates = Document.query.filter_by(matter_id=matter_id, is_duplicate=True).count()
        unreviewed = Document.query.filter_by(matter_id=matter_id, review_status='unreviewed').count()
        processing = Document.query.filter_by(matter_id=matter_id, processing_status='pending').count()

        from sqlalchemy import func
        type_counts = db.session.query(Document.file_type, func.count(Document.id))\
            .filter_by(matter_id=matter_id).group_by(Document.file_type).all()
        custodian_counts = db.session.query(Document.custodian, func.count(Document.id))\
            .filter_by(matter_id=matter_id).group_by(Document.custodian).all()

        return jsonify({
            'total': total,
            'reviewed': reviewed,
            'unreviewed': unreviewed,
            'responsive': responsive,
            'privileged': privileged,
            'duplicates': duplicates,
            'processing': processing,
            'review_progress': round(reviewed / total * 100, 1) if total else 0,
            'file_types': [{'type': t or 'unknown', 'count': c} for t, c in type_counts],
            'custodians': [{'custodian': c or 'Unknown', 'count': n} for c, n in custodian_counts],
        })

    # ── HELPERS ────────────────────────────────────────────────────────────────

    def _index_doc(doc):
        index_document({
            'matter_id': str(doc.matter_id),
            'document_id': str(doc.id),
            'filename': doc.filename,
            'original_filename': doc.original_filename,
            'file_type': doc.file_type,
            'custodian': doc.custodian,
            'author': doc.author,
            'subject': doc.subject,
            'email_from': doc.email_from,
            'email_to': doc.email_to,
            'doc_date': doc.doc_date.isoformat() if doc.doc_date else None,
            'extracted_text': doc.extracted_text,
            'review_status': doc.review_status,
            'responsiveness': doc.responsiveness,
            'privilege_status': doc.privilege_status,
            'tags': [t.name for t in doc.tags],
            'is_duplicate': doc.is_duplicate,
            'page_count': doc.page_count,
            'file_size': doc.file_size,
        })

    def _process_document_bg(app, doc_id, file_path, filename, custodian, matter_id):
        with app.app_context():
            try:
                doc = Document.query.get(doc_id)
                if not doc:
                    return
                doc.processing_status = 'processing'
                db.session.commit()

                result = process_document(file_path, filename, custodian)
                for field, value in result.items():
                    if hasattr(doc, field) and value is not None:
                        setattr(doc, field, value)

                doc.processing_status = 'complete'
                db.session.commit()
                _index_doc(doc)
                logger.info(f"Processed: {filename}")
            except Exception as e:
                logger.error(f"Processing error for {filename}: {e}")
                try:
                    doc = Document.query.get(doc_id)
                    if doc:
                        doc.processing_status = 'error'
                        doc.processing_error = str(e)
                        db.session.commit()
                except Exception:
                    pass
