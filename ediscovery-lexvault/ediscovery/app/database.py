from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects.postgresql import UUID
import uuid

db = SQLAlchemy()

class Matter(db.Model):
    __tablename__ = 'matters'
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    client_name = db.Column(db.String(255))
    matter_number = db.Column(db.String(100), unique=True)
    status = db.Column(db.String(50), default='active')
    created_at = db.Column(db.DateTime, server_default=db.func.now())
    updated_at = db.Column(db.DateTime, server_default=db.func.now())
    documents = db.relationship('Document', backref='matter', lazy='dynamic', cascade='all, delete-orphan')
    tags = db.relationship('Tag', backref='matter', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': str(self.id),
            'name': self.name,
            'description': self.description,
            'client_name': self.client_name,
            'matter_number': self.matter_number,
            'status': self.status,
            'doc_count': self.documents.count(),
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }

document_tags = db.Table('document_tags',
    db.Column('document_id', UUID(as_uuid=True), db.ForeignKey('documents.id', ondelete='CASCADE'), primary_key=True),
    db.Column('tag_id', UUID(as_uuid=True), db.ForeignKey('tags.id', ondelete='CASCADE'), primary_key=True),
    db.Column('applied_at', db.DateTime, server_default=db.func.now())
)

class Document(db.Model):
    __tablename__ = 'documents'
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    matter_id = db.Column(UUID(as_uuid=True), db.ForeignKey('matters.id', ondelete='CASCADE'))
    filename = db.Column(db.String(500), nullable=False)
    original_filename = db.Column(db.String(500), nullable=False)
    file_path = db.Column(db.String(1000))
    file_size = db.Column(db.BigInteger)
    file_type = db.Column(db.String(100))
    mime_type = db.Column(db.String(200))
    md5_hash = db.Column(db.String(32))
    sha256_hash = db.Column(db.String(64))
    is_duplicate = db.Column(db.Boolean, default=False)
    duplicate_of = db.Column(UUID(as_uuid=True), db.ForeignKey('documents.id'))
    doc_date = db.Column(db.DateTime)
    author = db.Column(db.String(500))
    custodian = db.Column(db.String(255))
    subject = db.Column(db.String(1000))
    email_from = db.Column(db.String(500))
    email_to = db.Column(db.Text)
    email_cc = db.Column(db.Text)
    email_bcc = db.Column(db.Text)
    email_message_id = db.Column(db.String(500))
    email_thread_id = db.Column(db.String(500))
    parent_id = db.Column(UUID(as_uuid=True), db.ForeignKey('documents.id'))
    family_id = db.Column(UUID(as_uuid=True))
    extracted_text = db.Column(db.Text)
    page_count = db.Column(db.Integer)
    processing_status = db.Column(db.String(50), default='pending')
    processing_error = db.Column(db.Text)
    review_status = db.Column(db.String(50), default='unreviewed')
    responsiveness = db.Column(db.String(50))
    privilege_status = db.Column(db.String(50))
    privilege_basis = db.Column(db.Text)
    notes = db.Column(db.Text)
    bates_begin = db.Column(db.String(50))
    bates_end = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, server_default=db.func.now())
    updated_at = db.Column(db.DateTime, server_default=db.func.now())
    tags = db.relationship('Tag', secondary=document_tags, lazy='subquery', backref=db.backref('documents', lazy=True))

    def to_dict(self, include_text=False):
        d = {
            'id': str(self.id),
            'matter_id': str(self.matter_id) if self.matter_id else None,
            'filename': self.filename,
            'original_filename': self.original_filename,
            'file_size': self.file_size,
            'file_type': self.file_type,
            'mime_type': self.mime_type,
            'md5_hash': self.md5_hash,
            'is_duplicate': self.is_duplicate,
            'duplicate_of': str(self.duplicate_of) if self.duplicate_of else None,
            'doc_date': self.doc_date.isoformat() if self.doc_date else None,
            'author': self.author,
            'custodian': self.custodian,
            'subject': self.subject,
            'email_from': self.email_from,
            'email_to': self.email_to,
            'email_cc': self.email_cc,
            'page_count': self.page_count,
            'processing_status': self.processing_status,
            'review_status': self.review_status,
            'responsiveness': self.responsiveness,
            'privilege_status': self.privilege_status,
            'privilege_basis': self.privilege_basis,
            'notes': self.notes,
            'bates_begin': self.bates_begin,
            'bates_end': self.bates_end,
            'tags': [{'id': str(t.id), 'name': t.name, 'color': t.color} for t in self.tags],
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'family_id': str(self.family_id) if self.family_id else None,
        }
        if include_text:
            d['extracted_text'] = self.extracted_text
        return d

class Tag(db.Model):
    __tablename__ = 'tags'
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    matter_id = db.Column(UUID(as_uuid=True), db.ForeignKey('matters.id', ondelete='CASCADE'))
    name = db.Column(db.String(100), nullable=False)
    color = db.Column(db.String(7), default='#4A90D9')
    created_at = db.Column(db.DateTime, server_default=db.func.now())

    def to_dict(self):
        return {'id': str(self.id), 'name': self.name, 'color': self.color}

class ReviewHistory(db.Model):
    __tablename__ = 'review_history'
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = db.Column(UUID(as_uuid=True), db.ForeignKey('documents.id', ondelete='CASCADE'))
    field_changed = db.Column(db.String(100))
    old_value = db.Column(db.Text)
    new_value = db.Column(db.Text)
    changed_at = db.Column(db.DateTime, server_default=db.func.now())

class Production(db.Model):
    __tablename__ = 'productions'
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    matter_id = db.Column(UUID(as_uuid=True), db.ForeignKey('matters.id', ondelete='CASCADE'))
    name = db.Column(db.String(255), nullable=False)
    bates_prefix = db.Column(db.String(20))
    bates_start = db.Column(db.Integer, default=1)
    document_count = db.Column(db.Integer, default=0)
    export_path = db.Column(db.String(1000))
    status = db.Column(db.String(50), default='pending')
    created_at = db.Column(db.DateTime, server_default=db.func.now())
