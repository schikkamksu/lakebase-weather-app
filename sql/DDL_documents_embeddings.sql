-- DDL for Weather Intelligence tables
-- NOTE: These tables are now automatically created by app.py on startup
-- This file is kept for reference only
--
CREATE TABLE IF NOT EXISTS weather_documents (
    id VARCHAR(255) PRIMARY KEY,
    location VARCHAR(255) NOT NULL,
    source_type VARCHAR(50) NOT NULL,
    headline TEXT,
    narrative_text TEXT NOT NULL,
    issued_at TIMESTAMP WITH TIME ZONE,
    payload JSONB,
    synced_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS weather_embeddings (
    id SERIAL PRIMARY KEY,
    document_id VARCHAR(255) REFERENCES weather_documents(id) ON DELETE CASCADE,
    chunk_index INT NOT NULL,
    chunk_text TEXT NOT NULL,
    embedding VECTOR(384),
    model_name VARCHAR(100) DEFAULT 'all-MiniLM-L6-v2',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- HNSW Vector Index for efficient cosine similarity search
CREATE INDEX IF NOT EXISTS weather_embeddings_hnsw_idx 
ON weather_embeddings 
USING hnsw (embedding vector_cosine_ops);