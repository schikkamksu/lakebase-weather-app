"""Weather Intelligence Flask App with Vector Search using Lakebase (pgvector)

Deployment Instructions:
1. This app should be deployed as a Databricks App, not run in a notebook
2. Create app.yaml with dependencies
3. Deploy using: databricks apps create weather-app --source-path ./lakebase-weather-app

For testing in notebook, use test_app.py instead
"""
from flask import Flask, request, jsonify, render_template
from sentence_transformers import SentenceTransformer
import psycopg2.extras
from lakebase import get_connection, run_query
from weather_client import NWSWeatherClient
from ingest_weather_embeddings import generate_embeddings_for_new_documents

app = Flask(__name__)
app.config['SECRET_KEY'] = 'weather-intelligence-secret-key'

# Global variables for app state
encoder = None
_initialized = False

# Embedding model configuration
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"


def initialize_app():
    """Initialize app components lazily on first use"""
    global encoder, _initialized
    
    if _initialized:
        return
    
    try:
        # Load embedding model (lazy load - only when needed)
        print("Loading SentenceTransformer model...")
        encoder = SentenceTransformer(EMBEDDING_MODEL_NAME)
        print("✓ SentenceTransformer model loaded successfully")
        _initialized = True
    except Exception as e:
        print(f"ERROR: Failed to load SentenceTransformer model: {e}")
        raise


def get_metrics():
    """Fetch dashboard metrics from database using lakebase"""
    try:
        # Use run_query for simple read operations
        metrics = {
            "total_documents": run_query(
                "SELECT COUNT(*) as count FROM weather_documents;"
            )[0]['count'],
            "documents_with_embeddings": run_query(
                "SELECT COUNT(DISTINCT document_id) as count FROM weather_embeddings;"
            )[0]['count'],
            "total_chunks": run_query(
                "SELECT COUNT(*) as count FROM weather_embeddings;"
            )[0]['count'],
            "location_count": run_query(
                "SELECT COUNT(DISTINCT location) as count FROM weather_documents;"
            )[0]['count']
        }
        return metrics
    except Exception as e:
        print(f"ERROR: Failed to fetch metrics from database: {e}")
        print(f"This usually means the database connection failed or tables don't exist.")
        import traceback
        traceback.print_exc()
        return {
            "total_documents": 0,
            "documents_with_embeddings": 0,
            "total_chunks": 0,
            "location_count": 0
        }


# Note: Initialization is now lazy - happens on first request
# This prevents crashes when importing the module in Databricks


@app.route("/", methods=["GET"])
def index():
    """Main dashboard page"""
    if not _initialized:
        initialize_app()
    metrics = get_metrics()
    return render_template(
        "index.html",
        metrics=metrics,
        sync_message=None,
        sync_status=None,
        results=None,
        search_query=None,
        ai_summary=None
    )


@app.route("/weather/sync", methods=["POST"])
def weather_sync():
    """Sync weather documents from NWS API to database"""
    if not _initialized:
        initialize_app()
    
    # Parse form data
    locations_str = request.form.get("locations", "Chicago, IL; Austin, TX")
    locations = [loc.strip() for loc in locations_str.split(";") if loc.strip()]
    
    doc_limit = int(request.form.get("doc_limit", 50))
    source_filter = request.form.get("source_filter", "both")
    
    try:
        # Fetch weather data from NWS
        print(f"Fetching weather data for: {', '.join(locations)}")
        client = NWSWeatherClient()
        documents = client.normalize_to_documents(locations)
        
        # Apply source filter
        if source_filter != "both":
            documents = [doc for doc in documents if doc["source_type"] == source_filter]
        
        # Apply limit
        documents = documents[:doc_limit]
        
        if not documents:
            metrics = get_metrics()
            return render_template(
                "index.html",
                metrics=metrics,
                sync_message="No weather data available for specified locations",
                sync_status="error",
                results=None,
                search_query=None,
                ai_summary=None
            )
        
        # Upsert documents into database using lakebase
        with get_connection() as conn:
            with conn.cursor() as cur:
                for doc in documents:
                    cur.execute("""
                        INSERT INTO weather_documents 
                            (id, location, source_type, headline, narrative_text, issued_at, payload, synced_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                        ON CONFLICT (id) DO UPDATE SET
                            headline = EXCLUDED.headline,
                            narrative_text = EXCLUDED.narrative_text,
                            payload = EXCLUDED.payload,
                            synced_at = CURRENT_TIMESTAMP;
                    """, (
                        doc["id"],
                        doc["location"],
                        doc["source_type"],
                        doc["headline"],
                        doc["narrative_text"],
                        doc["issued_at"],
                        psycopg2.extras.Json(doc["payload"])
                    ))
            conn.commit()
        
        print(f"✓ Synced {len(documents)} documents")
        
        # Automatically generate embeddings for new documents
        print("Generating embeddings for new documents...")
        docs_processed, chunks_created = generate_embeddings_for_new_documents(encoder)
        
        if docs_processed > 0:
            print(f"✓ Generated {chunks_created} embeddings for {docs_processed} documents")
            sync_message = f"Successfully synced {len(documents)} documents and generated {chunks_created} embeddings for {docs_processed} documents from {', '.join(locations)}"
        else:
            sync_message = f"Successfully synced {len(documents)} documents from {', '.join(locations)} (all already had embeddings)"
        
        # Get updated metrics
        metrics = get_metrics()
        
        return render_template(
            "index.html",
            metrics=metrics,
            sync_message=sync_message,
            sync_status="success",
            results=None,
            search_query=None,
            ai_summary=None
        )
    
    except Exception as e:
        print(f"Error in weather_sync: {e}")
        metrics = get_metrics()
        return render_template(
            "index.html",
            metrics=metrics,
            sync_message=f"Error syncing data: {str(e)}",
            sync_status="error",
            results=None,
            search_query=None,
            ai_summary=None
        )


@app.route("/weather/search", methods=["POST"])
def weather_search():
    """Perform vector similarity search on weather documents"""
    if not _initialized:
        initialize_app()
    
    if encoder is None:
        metrics = get_metrics()
        return render_template(
            "index.html",
            metrics=metrics,
            sync_message=None,
            sync_status=None,
            results=None,
            search_query=None,
            ai_summary="Error: Embedding model not initialized"
        )
    
    # Parse form data
    query_text = request.form.get("query", "")
    source_type = request.form.get("source_type", "")
    top_k = int(request.form.get("top_k", 10))
    include_summary = request.form.get("include_summary") == "on"
    
    if not query_text:
        metrics = get_metrics()
        return render_template(
            "index.html",
            metrics=metrics,
            sync_message=None,
            sync_status=None,
            results=None,
            search_query=None,
            ai_summary=None
        )
    
    # Validate and clamp top_k
    top_k = min(max(int(top_k), 1), 20)
    
    try:
        # Generate query embedding
        query_vector = encoder.encode(query_text).tolist()
        
        # Build SQL query with optional source type filter
        sql_base = """
            SELECT 
                d.id, 
                d.location, 
                d.source_type,
                d.headline, 
                e.chunk_text,
                1 - (e.embedding <=> %s::vector) AS similarity
            FROM weather_embeddings e
            JOIN weather_documents d ON d.id = e.document_id
        """
        
        if source_type:
            sql_base += " WHERE d.source_type = %s"
            sql_params = (query_vector, source_type, query_vector, top_k)
        else:
            sql_params = (query_vector, query_vector, top_k)
        
        sql_base += """
            ORDER BY e.embedding <=> %s::vector
            LIMIT %s;
        """
        
        # Perform cosine similarity search using pgvector with lakebase
        with get_connection() as conn:
            with conn.cursor() as cur:
                if source_type:
                    cur.execute(sql_base, sql_params)
                else:
                    cur.execute("""
                        SELECT 
                            d.id, 
                            d.location, 
                            d.source_type,
                            d.headline, 
                            e.chunk_text,
                            1 - (e.embedding <=> %s::vector) AS similarity
                        FROM weather_embeddings e
                        JOIN weather_documents d ON d.id = e.document_id
                        ORDER BY e.embedding <=> %s::vector
                        LIMIT %s;
                    """, (query_vector, query_vector, top_k))
                
                rows = cur.fetchall()
        
        # Format results
        results = []
        for row in rows:
            results.append({
                "document_id": row[0],
                "location": row[1],
                "source_type": row[2],
                "headline": row[3],
                "chunk_text": row[4],
                "similarity": float(row[5])
            })
        
        # Generate AI summary if requested (simple aggregation for now)
        ai_summary = None
        if include_summary and results:
            locations = list(set([r["location"] for r in results]))
            alert_count = len([r for r in results if r["source_type"] == "alert"])
            forecast_count = len([r for r in results if r["source_type"] == "forecast"])
            
            ai_summary = f"Found {len(results)} relevant weather documents across {len(locations)} location(s): {', '.join(locations)}. "
            if alert_count > 0:
                ai_summary += f"Includes {alert_count} active alert(s). "
            if forecast_count > 0:
                ai_summary += f"Includes {forecast_count} forecast period(s)."
        
        # Get updated metrics
        metrics = get_metrics()
        
        return render_template(
            "index.html",
            metrics=metrics,
            sync_message=None,
            sync_status=None,
            results=results,
            search_query=query_text,
            ai_summary=ai_summary
        )
    
    except Exception as e:
        print(f"Error in weather_search: {e}")
        metrics = get_metrics()
        return render_template(
            "index.html",
            metrics=metrics,
            sync_message=None,
            sync_status=None,
            results=None,
            search_query=query_text,
            ai_summary=f"Error performing search: {str(e)}"
        )


@app.route("/weather/stats", methods=["GET"])
def weather_stats():
    """Get database statistics (JSON endpoint) using lakebase"""
    try:
        # Get total documents
        total_docs = run_query("SELECT COUNT(*) as count FROM weather_documents;")[0]['count']
        
        # Get documents with embeddings
        docs_with_embeddings = run_query(
            "SELECT COUNT(DISTINCT document_id) as count FROM weather_embeddings;"
        )[0]['count']
        
        # Get total chunks
        total_chunks = run_query("SELECT COUNT(*) as count FROM weather_embeddings;")[0]['count']
        
        # Get unique locations
        location_rows = run_query("""
            SELECT DISTINCT location 
            FROM weather_documents 
            ORDER BY location;
        """)
        locations = [row['location'] for row in location_rows]
        
        # Get counts by source type
        source_type_rows = run_query("""
            SELECT source_type, COUNT(*) as count
            FROM weather_documents 
            GROUP BY source_type;
        """)
        source_types = {row['source_type']: row['count'] for row in source_type_rows}
        
        return jsonify({
            "total_documents": total_docs,
            "documents_with_embeddings": docs_with_embeddings,
            "total_chunks": total_chunks,
            "locations": locations,
            "source_types": source_types
        }), 200
    
    except Exception as e:
        print(f"Error in weather_stats: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# For local development only - do not run in Databricks
if __name__ == "__main__":
    import os
    # Only run if explicitly requested (not in Databricks notebook context)
    if os.environ.get('WERKZEUG_RUN_MAIN') == 'true' or os.environ.get('RUN_FLASK_APP'):
        initialize_app()
        app.run(host="0.0.0.0", port=8000, debug=True)
    else:
        print("Flask app module loaded successfully")
        print("To run: set RUN_FLASK_APP=1 environment variable")
        print("Or import and use with a WSGI server")