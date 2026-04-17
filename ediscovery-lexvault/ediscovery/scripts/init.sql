-- eDiscovery Platform Database Schema

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Matters (cases)
CREATE TABLE IF NOT EXISTS matters (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    client_name VARCHAR(255),
    matter_number VARCHAR(100) UNIQUE,
    status VARCHAR(50) DEFAULT 'active',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Documents
CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    matter_id UUID REFERENCES matters(id) ON DELETE CASCADE,
    filename VARCHAR(500) NOT NULL,
    original_filename VARCHAR(500) NOT NULL,
    file_path VARCHAR(1000),
    file_size BIGINT,
    file_type VARCHAR(100),
    mime_type VARCHAR(200),
    md5_hash VARCHAR(32),
    sha256_hash VARCHAR(64),
    is_duplicate BOOLEAN DEFAULT FALSE,
    duplicate_of UUID REFERENCES documents(id),
    
    -- Metadata
    doc_date TIMESTAMP,
    author VARCHAR(500),
    custodian VARCHAR(255),
    subject VARCHAR(1000),
    
    -- Email specific
    email_from VARCHAR(500),
    email_to TEXT,
    email_cc TEXT,
    email_bcc TEXT,
    email_message_id VARCHAR(500),
    email_thread_id VARCHAR(500),
    
    -- Family / threading
    parent_id UUID REFERENCES documents(id),
    family_id UUID,
    
    -- Processing
    extracted_text TEXT,
    page_count INTEGER,
    processing_status VARCHAR(50) DEFAULT 'pending',
    processing_error TEXT,
    
    -- Review
    review_status VARCHAR(50) DEFAULT 'unreviewed',
    responsiveness VARCHAR(50),
    privilege_status VARCHAR(50),
    privilege_basis TEXT,
    notes TEXT,
    
    -- Bates
    bates_begin VARCHAR(50),
    bates_end VARCHAR(50),
    
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Tags
CREATE TABLE IF NOT EXISTS tags (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    matter_id UUID REFERENCES matters(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    color VARCHAR(7) DEFAULT '#4A90D9',
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(matter_id, name)
);

-- Document Tags (many-to-many)
CREATE TABLE IF NOT EXISTS document_tags (
    document_id UUID REFERENCES documents(id) ON DELETE CASCADE,
    tag_id UUID REFERENCES tags(id) ON DELETE CASCADE,
    applied_at TIMESTAMP DEFAULT NOW(),
    PRIMARY KEY (document_id, tag_id)
);

-- Review history / audit log
CREATE TABLE IF NOT EXISTS review_history (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id UUID REFERENCES documents(id) ON DELETE CASCADE,
    field_changed VARCHAR(100),
    old_value TEXT,
    new_value TEXT,
    changed_at TIMESTAMP DEFAULT NOW()
);

-- Exports / productions
CREATE TABLE IF NOT EXISTS productions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    matter_id UUID REFERENCES matters(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    bates_prefix VARCHAR(20),
    bates_start INTEGER DEFAULT 1,
    document_count INTEGER DEFAULT 0,
    export_path VARCHAR(1000),
    status VARCHAR(50) DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT NOW()
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_documents_matter ON documents(matter_id);
CREATE INDEX IF NOT EXISTS idx_documents_hash ON documents(md5_hash);
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(review_status);
CREATE INDEX IF NOT EXISTS idx_documents_family ON documents(family_id);
CREATE INDEX IF NOT EXISTS idx_documents_date ON documents(doc_date);
CREATE INDEX IF NOT EXISTS idx_documents_text ON documents USING gin(to_tsvector('english', coalesce(extracted_text, '')));

-- Update timestamp trigger
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER update_documents_updated_at
    BEFORE UPDATE ON documents
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER update_matters_updated_at
    BEFORE UPDATE ON matters
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- Insert default demo matter
INSERT INTO matters (name, description, client_name, matter_number, status)
VALUES ('Demo Matter', 'Sample matter to get started', 'Sample Client', 'DEMO-001', 'active')
ON CONFLICT DO NOTHING;
