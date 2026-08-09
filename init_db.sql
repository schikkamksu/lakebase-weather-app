-- Weather Intelligence Database Schema
-- Requires pgvector extension

-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Weather documents table
CREATE TABLE IF NOT EXISTS weather_documents (
    id VARCHAR(255) PRIMARY KEY,
    location VARCHAR(255) NOT NULL,
    source_type VARCHAR(50) NOT NULL,  -- 'alert' or 'forecast'
    headline TEXT,
    narrative_text TEXT NOT NULL,
    issued_at TIMESTAMP WITH TIME ZONE,
    payload JSONB,
    synced_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for common queries
CREATE INDEX IF NOT EXISTS idx_location ON weather_documents(location);
CREATE INDEX IF NOT EXISTS idx_source_type ON weather_documents(source_type);
CREATE INDEX IF NOT EXISTS idx_issued_at ON weather_documents(issued_at DESC);

-- Weather embeddings table with vector column
CREATE TABLE IF NOT EXISTS weather_embeddings (
    id SERIAL PRIMARY KEY,
    document_id VARCHAR(255) NOT NULL REFERENCES weather_documents(id) ON DELETE CASCADE,
    chunk_index INT NOT NULL,
    chunk_text TEXT NOT NULL,
    embedding VECTOR(384),  -- all-MiniLM-L6-v2 produces 384-dimensional vectors
    model_name VARCHAR(100) DEFAULT 'all-MiniLM-L6-v2',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    -- Ensure one embedding per chunk per document
    UNIQUE (document_id, chunk_index)
);

-- Create HNSW vector index for efficient cosine similarity search
-- HNSW (Hierarchical Navigable Small World) is optimal for approximate nearest neighbor search
CREATE INDEX IF NOT EXISTS weather_embeddings_hnsw_idx 
    ON weather_embeddings 
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- Optional: Create additional indexes for filtering
CREATE INDEX IF NOT EXISTS idx_embeddings_document_id ON weather_embeddings(document_id);
CREATE INDEX IF NOT EXISTS idx_embeddings_created_at ON weather_embeddings(created_at DESC);

-- Helpful view: Documents without embeddings
CREATE OR REPLACE VIEW documents_needing_embeddings AS
SELECT d.id, d.location, d.source_type, d.headline, 
       LENGTH(d.narrative_text) as text_length
FROM weather_documents d
LEFT JOIN weather_embeddings e ON d.id = e.document_id
WHERE e.id IS NULL
ORDER BY d.synced_at DESC;

-- Helpful view: Embedding statistics
CREATE OR REPLACE VIEW embedding_stats AS
SELECT 
    COUNT(DISTINCT d.id) as total_documents,
    COUNT(DISTINCT e.document_id) as documents_with_embeddings,
    COALESCE(SUM(e.chunk_count), 0) as total_chunks,
    AVG(e.chunk_count) as avg_chunks_per_doc
FROM weather_documents d
LEFT JOIN (
    SELECT document_id, COUNT(*) as chunk_count
    FROM weather_embeddings
    GROUP BY document_id
) e ON d.id = e.document_id;