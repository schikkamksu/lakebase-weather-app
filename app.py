# Weather Intelligence App
from flask import Flask, request, jsonify, render_template, flash, redirect, url_for
from sentence_transformers import SentenceTransformer
from databricks.sdk import WorkspaceClient
import psycopg2
import psycopg2.extras
import os

app = Flask(__name__)
app.secret_key = os.urandom(24)  # Required for flash messages

# Load embedding model globally once at app initialization
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
encoder = SentenceTransformer(EMBEDDING_MODEL_NAME)

# Read weather lakebase URL from Databricks secrets once at startup
print("Reading weather lakebase URL from Databricks secrets...")
w = WorkspaceClient()
WEATHER_LAKEBASE_URL = w.secrets.get_secret(
    scope="weather_database",
    key="weather-lakebase-url"
).value
print("✓ Weather lakebase URL loaded successfully")

def get_db_connection():
    """Get connection to weather lakebase database using cached URL"""
    return psycopg2.connect(WEATHER_LAKEBASE_URL)

def init_database():
    """Initialize database tables if they don't exist"""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Create weather_documents table
            cur.execute("""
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
            """)
            
            # Create weather_embeddings table
            cur.execute("""
                CREATE TABLE IF NOT EXISTS weather_embeddings (
                    id SERIAL PRIMARY KEY,
                    document_id VARCHAR(255) REFERENCES weather_documents(id) ON DELETE CASCADE,
                    chunk_index INT NOT NULL,
                    chunk_text TEXT NOT NULL,
                    embedding VECTOR(384),
                    model_name VARCHAR(100) DEFAULT 'all-MiniLM-L6-v2',
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                );
            """)
            
            # Create HNSW vector index for efficient cosine similarity search
            cur.execute("""
                CREATE INDEX IF NOT EXISTS weather_embeddings_hnsw_idx 
                ON weather_embeddings 
                USING hnsw (embedding vector_cosine_ops);
            """)
            
            conn.commit()
            print("✓ Database tables initialized successfully")
    except Exception as e:
        print(f"Error initializing database: {e}")
        conn.rollback()
    finally:
        conn.close()

# Initialize database on app startup
init_database()

@app.route("/")
def dashboard():
    """Dashboard view showing weather data statistics"""
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            # Get document count
            cur.execute("SELECT COUNT(*) FROM weather_documents;")
            doc_count = cur.fetchone()[0]
            
            # Get embedding count
            cur.execute("SELECT COUNT(*) FROM weather_embeddings;")
            embedding_count = cur.fetchone()[0]
            
            # Get unique locations count
            cur.execute("SELECT COUNT(DISTINCT location) FROM weather_documents;")
            location_count = cur.fetchone()[0]
            
            # Get sample locations
            cur.execute("SELECT DISTINCT location FROM weather_documents ORDER BY location LIMIT 10;")
            locations = [row[0] for row in cur.fetchall()]
        
        conn.close()
        
        # Render template with data
        return render_template('dashboard.html',
                             doc_count=doc_count,
                             embedding_count=embedding_count,
                             location_count=location_count,
                             locations=locations)
    except Exception as e:
        flash(f'Error loading dashboard: {str(e)}', 'error')
        return render_template('dashboard.html',
                             doc_count=0,
                             embedding_count=0,
                             location_count=0,
                             locations=[])

@app.route("/sync", methods=["POST"])
def sync_location():
    """Handle location sync from the dashboard form"""
    location = request.form.get('location', '').strip()
    
    if not location:
        flash('Please enter a location', 'error')
        return redirect(url_for('dashboard'))
    
    try:
        # Here you would call your weather API to fetch data for this location
        # For now, we'll just show a success message
        flash(f'Weather data for {location} synced successfully!', 'success')
    except Exception as e:
        flash(f'Failed to sync weather data: {str(e)}', 'error')
    
    return redirect(url_for('dashboard'))

@app.route("/weather/sync", methods=["POST"])
def weather_sync():
    """Sync weather documents to database"""
    data = request.get_json() or {}
    locations = data.get("locations", ["Chicago, IL", "Austin, TX"])
    documents = data.get("documents", [])
    
    if not documents:
        return jsonify({"error": "No documents provided. Use 'documents' key with array of document objects."}), 400
    
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            for doc in documents:
                cur.execute("""
                    INSERT INTO weather_documents (id, location, source_type, headline, narrative_text, issued_at, payload, synced_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                    ON CONFLICT (id) DO UPDATE SET
                        headline = EXCLUDED.headline,
                        narrative_text = EXCLUDED.narrative_text,
                        payload = EXCLUDED.payload,
                        synced_at = CURRENT_TIMESTAMP;
                """, (
                    doc.get("id"),
                    doc.get("location"),
                    doc.get("source_type", "weather"),
                    doc.get("headline"),
                    doc.get("narrative_text", ""),
                    doc.get("issued_at"),
                    psycopg2.extras.Json(doc.get("payload", {}))
                ))
        conn.commit()
        conn.close()
        
        return jsonify({"status": "success", "synced_count": len(documents)}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/weather/search", methods=["POST"])
def weather_search():
    data = request.get_json() or {}
    query_text = data.get("query")
    if not query_text:
        return jsonify({"error": "Missing 'query' parameter in JSON body"}), 400
        
    top_k = min(max(int(data.get("top_k", 5)), 1), 20)  # Clamp bounds 1-20
    
    try:
        query_vector = encoder.encode(query_text).tolist()
        
        conn = get_db_connection()
        with conn.cursor() as cur:
            # Cosine similarity search using pgvector's <=> operator
            cur.execute("""
                SELECT d.id, d.location, d.headline, d.narrative_text, e.chunk_text,
                       1 - (e.embedding <=> %s::vector) AS similarity
                FROM weather_embeddings e
                JOIN weather_documents d ON d.id = e.document_id
                ORDER BY e.embedding <=> %s::vector
                LIMIT %s;
            """, (query_vector, query_vector, top_k))
            
            rows = cur.fetchall()
            results = []
            for row in rows:
                results.append({
                    "document_id": row[0],
                    "location": row[1],
                    "headline": row[2],
                    "narrative_text": row[3],
                    "chunk_text": row[4],
                    "similarity": float(row[5])
                })
        conn.close()
        return jsonify({"query": query_text, "results": results}), 200
        
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/weather/embed", methods=["POST"])
def weather_embed():
    """Generate embeddings for documents without embeddings"""
    CHUNK_SIZE = 800
    CHUNK_OVERLAP = 100
    
    def chunk_text(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
        if not text:
            return []
        chunks = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            chunks.append(text[start:end])
            start += chunk_size - overlap
        return chunks
    
    try:
        conn = get_db_connection()
        
        # Fetch documents without embeddings
        with conn.cursor() as cur:
            cur.execute("""
                SELECT d.id, d.narrative_text 
                FROM weather_documents d
                LEFT JOIN weather_embeddings e ON d.id = e.document_id
                WHERE e.id IS NULL;
            """)
            rows = cur.fetchall()
        
        if not rows:
            conn.close()
            return jsonify({"status": "success", "message": "No documents need embedding", "processed": 0}), 200
        
        insert_data = []
        for doc_id, narrative_text in rows:
            chunks = chunk_text(narrative_text)
            if not chunks:
                continue
            
            embeddings = encoder.encode(chunks, show_progress_bar=False)
            
            for idx, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
                insert_data.append((
                    doc_id,
                    idx,
                    chunk,
                    embedding.tolist(),
                    EMBEDDING_MODEL_NAME
                ))
        
        if insert_data:
            with conn.cursor() as cur:
                psycopg2.extras.execute_values(
                    cur,
                    """
                    INSERT INTO weather_embeddings (document_id, chunk_index, chunk_text, embedding, model_name)
                    VALUES %s
                    """,
                    insert_data,
                    template="(%s, %s, %s, %s::vector, %s)"
                )
            conn.commit()
        
        conn.close()
        return jsonify({
            "status": "success",
            "processed_documents": len(rows),
            "created_embeddings": len(insert_data)
        }), 200
        
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=True)