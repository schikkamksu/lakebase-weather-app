"""Batch script to generate embeddings for weather documents and ingest into Lakebase"""
import psycopg2.extras
from sentence_transformers import SentenceTransformer
from lakebase import get_connection, run_query
from typing import List, Tuple

# Chunking parameters
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100

# Embedding model
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> List[str]:
    """Split text into overlapping chunks using a sliding window
    
    Args:
        text: Input text to chunk
        chunk_size: Size of each chunk in characters
        overlap: Number of overlapping characters between chunks
    
    Returns:
        List of text chunks
    """
    if not text:
        return []
    
    chunks = []
    start = 0
    
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk)
        
        # Move to next chunk with overlap
        start += chunk_size - overlap
        
        # If we're at the end and have a very small chunk, skip it
        if start >= len(text):
            break
    
    return chunks


def fetch_documents_without_embeddings() -> List[Tuple[str, str]]:
    """Fetch documents that don't have embeddings yet using lakebase
    
    Returns:
        List of (document_id, narrative_text) tuples
    """
    rows = run_query("""
        SELECT d.id, d.narrative_text 
        FROM weather_documents d
        LEFT JOIN weather_embeddings e ON d.id = e.document_id
        WHERE e.id IS NULL
        ORDER BY d.synced_at DESC;
    """)
    # Convert dict rows to tuples for backward compatibility
    return [(row['id'], row['narrative_text']) for row in rows]


def insert_embeddings_bulk(embeddings_data: List[Tuple]):
    """Bulk insert embeddings using execute_values for efficiency with lakebase
    
    Args:
        embeddings_data: List of (doc_id, chunk_idx, chunk_text, embedding_vector, model_name) tuples
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            psycopg2.extras.execute_values(
                cur,
                """
                INSERT INTO weather_embeddings 
                    (document_id, chunk_index, chunk_text, embedding, model_name)
                VALUES %s
                """,
                embeddings_data,
                template="(%s, %s, %s, %s::vector, %s)"
            )
        conn.commit()


def generate_embeddings_for_new_documents(encoder):
    """Generate embeddings for documents that don't have them yet
    
    Args:
        encoder: Pre-loaded SentenceTransformer model (avoids reloading)
    
    Returns:
        Tuple of (documents_processed, chunks_created)
    """
    # Fetch documents needing embeddings
    documents = fetch_documents_without_embeddings()
    
    if not documents:
        return 0, 0
    
    # Process each document
    all_embeddings_data = []
    total_chunks = 0
    
    for doc_id, narrative_text in documents:
        # Chunk the text
        chunks = chunk_text(narrative_text)
        
        if not chunks:
            continue
        
        # Generate embeddings for all chunks at once (batch encoding)
        embeddings = encoder.encode(chunks, show_progress_bar=False)
        
        # Prepare data for bulk insert
        for chunk_idx, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            all_embeddings_data.append((
                doc_id,
                chunk_idx,
                chunk,
                embedding.tolist(),  # Convert numpy array to list
                EMBEDDING_MODEL_NAME
            ))
        
        total_chunks += len(chunks)
    
    # Bulk insert all embeddings
    if all_embeddings_data:
        insert_embeddings_bulk(all_embeddings_data)
    
    return len(documents), total_chunks


def generate_and_ingest_embeddings():
    """Main function for standalone script - generates embeddings with verbose output"""
    # Load embedding model
    print(f"Loading embedding model: {EMBEDDING_MODEL_NAME}...")
    encoder = SentenceTransformer(EMBEDDING_MODEL_NAME)
    print("✓ Model loaded successfully\n")
    
    try:
        print("Fetching documents without embeddings...")
        docs_processed, chunks_created = generate_embeddings_for_new_documents(encoder)
        
        if docs_processed == 0:
            print("✓ No documents need embedding. All done!")
        else:
            print(f"✓ Successfully processed {docs_processed} documents ({chunks_created} chunks)")
    
    except Exception as e:
        print(f"\nERROR: {e}")
        raise


if __name__ == "__main__":
    print("=" * 60)
    print("Weather Embeddings Ingestion Pipeline")
    print("=" * 60)
    print(f"Chunk size: {CHUNK_SIZE} characters")
    print(f"Chunk overlap: {CHUNK_OVERLAP} characters")
    print(f"Model: {EMBEDDING_MODEL_NAME} (384 dimensions)")
    print("=" * 60 + "\n")
    
    generate_and_ingest_embeddings()
    
    print("\n" + "=" * 60)
    print("✓ Ingestion complete!")
    print("=" * 60)