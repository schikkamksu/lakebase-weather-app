# notebooks/ingest_weather_embeddings.py
import os
import psycopg2
from psycopg2.extras import execute_values
from sentence_transformers import SentenceTransformer
from databricks.sdk import WorkspaceClient

# Read weather lakebase URL from Databricks secrets once at startup
print("Reading weather lakebase URL from Databricks secrets...")
w = WorkspaceClient()
WEATHER_LAKEBASE_URL = w.secrets.get_secret(
    scope="weather_database",
    key="weather-lakebase-url"
).value
print("✓ Weather lakebase URL loaded successfully")

# Get connection to weather lakebase database
def get_connection():
    """Get connection using cached weather lakebase URL"""
    return psycopg2.connect(WEATHER_LAKEBASE_URL)

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
MODEL_NAME = "all-MiniLM-L6-v2"

def chunk_text(text: str, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap
    return chunks

def run_embedding_pipeline():
    model = SentenceTransformer(MODEL_NAME)
    conn = get_connection()
    
    try:
        with conn.cursor() as cur:
            # Fetch documents that do not have embeddings yet
            cur.execute("""
                SELECT d.id, d.narrative_text 
                FROM weather_documents d
                LEFT JOIN weather_embeddings e ON d.id = e.document_id
                WHERE e.id IS NULL;
            """)
            rows = cur.fetchall()
            
        print(f"Found {len(rows)} documents to embed.")
        
        insert_data = []
        for doc_id, narrative_text in rows:
            chunks = chunk_text(narrative_text)
            if not chunks:
                continue
            
            embeddings = model.encode(chunks, show_progress_bar=False)
            
            for idx, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
                # Append vector as a list/array string format handled by pgvector
                insert_data.append((
                    doc_id, 
                    idx, 
                    chunk, 
                    embedding.tolist(), 
                    MODEL_NAME
                ))
                
        if insert_data:
            with conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO weather_embeddings (document_id, chunk_index, chunk_text, embedding, model_name)
                    VALUES %s
                    """,
                    insert_data,
                    template="(%s, %s, %s, %s::vector, %s)"
                )
            conn.commit()
            print(f"Successfully inserted {len(insert_data)} vector chunks.")
            
    finally:
        conn.close()

if __name__ == "__main__":
    run_embedding_pipeline()