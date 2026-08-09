# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "5"
# ///
# DBTITLE 1,Weather Intelligence Setup Guide
# MAGIC %md
# MAGIC # Weather Intelligence Application - Interactive Setup
# MAGIC
# MAGIC This notebook will guide you through setting up the complete Weather Intelligence application with Lakebase (pgvector) and the National Weather Service API.
# MAGIC
# MAGIC ## Prerequisites
# MAGIC
# MAGIC ✅ You need:
# MAGIC 1. **Lakebase PostgreSQL database** with connection URL
# MAGIC 2. **Databricks workspace** with secrets access
# MAGIC 3. **Python packages** (we'll install these)
# MAGIC
# MAGIC ## Setup Steps
# MAGIC
# MAGIC 1. **Configure Database Connection** - Store Lakebase URL in secrets
# MAGIC 2. **Initialize Database Schema** - Create tables and vector indexes
# MAGIC 3. **Install Dependencies** - Python packages
# MAGIC 4. **Test NWS API** - Fetch weather data
# MAGIC 5. **Generate Embeddings** - Create vector embeddings
# MAGIC 6. **Start Dashboard** - Launch the Flask app
# MAGIC
# MAGIC Let's begin! 👇

# COMMAND ----------

# DBTITLE 1,Step 1: Configure Databricks Secrets
# MAGIC %md
# MAGIC ## Step 1: Store Lakebase Connection URL
# MAGIC
# MAGIC First, we need to store your Lakebase PostgreSQL connection URL as a Databricks secret.
# MAGIC
# MAGIC ### What you need:
# MAGIC - Your Lakebase connection URL from the Databricks UI
# MAGIC - Format examples:
# MAGIC   - `postgresql://username:password@host/database`
# MAGIC   - `postgresql://username:password@host:port/database`
# MAGIC   - `postgresql://username:password@host/database?sslmode=require`
# MAGIC
# MAGIC ### Instructions:
# MAGIC
# MAGIC **Using Databricks CLI:**
# MAGIC ```bash
# MAGIC # 1. Create secret scope
# MAGIC databricks secrets create-scope weather_database
# MAGIC
# MAGIC # 2. Store the connection URL (paste your full URL with query parameters)
# MAGIC databricks secrets put-secret weather_database weather-lakebase-url \
# MAGIC   --string-value 'postgresql://user:password@ep-xxx.database.us-east-2.cloud.databricks.com/databricks_postgres?sslmode=require'
# MAGIC ```
# MAGIC
# MAGIC **Using Databricks UI:**
# MAGIC 1. Go to Settings → Workspace Admin → Secrets
# MAGIC 2. Create scope: `weather_database`
# MAGIC 3. Add secret key: `weather-lakebase-url`
# MAGIC 4. Value: Your full Lakebase connection URL
# MAGIC
# MAGIC **Note:** The connection URL is stored encrypted in Databricks secrets.
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ### Quick Setup (Recommended):
# MAGIC
# MAGIC **Run the cell below** to interactively enter your connection URL and automatically store it in secrets.
# MAGIC
# MAGIC Or skip to the "Test Secret Configuration" cell if you've already configured the secret manually.

# COMMAND ----------

# DBTITLE 1,Configure Lakebase Connection URL
# Configure Lakebase connection URL
from databricks.sdk import WorkspaceClient
from urllib.parse import urlparse

w = WorkspaceClient()

# Check if secret already exists
try:
    existing_url = w.secrets.get_secret(scope="weather_database", key="weather-lakebase-url").value
    parsed = urlparse(existing_url)
    
    if parsed.username and parsed.password and parsed.hostname:
        print("✅ Connection URL already configured")
        print(f"   Host: {parsed.hostname}")
        print(f"   Database: {parsed.path.lstrip('/')}")
        print("\n   Skip to next step or re-run to update.")
    else:
        existing_url = None
except:
    existing_url = None

if not existing_url:
    print("Enter your Lakebase connection URL:")
    print("Format: postgresql://username:password@host/database?sslmode=require\n")
    
    connection_url = input("Connection URL: ").strip()
    
    if not connection_url:
        print("❌ No URL provided")
    elif not connection_url.startswith('postgresql://'):
        print("❌ Invalid format - must start with postgresql://")
    else:
        try:
            parsed = urlparse(connection_url)
            
            if not (parsed.username and parsed.password and parsed.hostname and parsed.path.lstrip('/')):
                print("❌ Missing required components (username, password, host, or database)")
            else:
                # Create scope and store secret
                try:
                    w.secrets.create_scope(scope="weather_database")
                except:
                    pass  # Scope already exists
                
                w.secrets.put_secret(
                    scope="weather_database",
                    key="weather-lakebase-url",
                    string_value=connection_url
                )
                
                print("✅ Connection URL configured successfully")
                
        except Exception as e:
            print(f"❌ Error: {e}")

# COMMAND ----------

# DBTITLE 1,Test Secret Configuration
# Test that we can access the Lakebase connection secret
import sys
sys.path.append('/Workspace/Users/shekarteststools@gmail.com/lakebase-weather-app')

from setup_secrets import get_lakebase_url

try:
    url = get_lakebase_url()
    print("✅ SUCCESS: Database URL retrieved from secrets")
    print(f"   Format: postgresql://...")
    print(f"   Length: {len(url)} characters")
    
    # Basic validation
    if url.startswith('postgresql://') and '@' in url:
        print("\n✓ URL format looks valid")
        print("✓ Ready to proceed to database initialization")
    else:
        print("\n⚠️  URL format may be incorrect")
        print("   Expected: postgresql://user:password@host:port/database")
except Exception as e:
    print("❌ ERROR: Could not retrieve database URL")
    print(f"   Error: {e}")
    print("\n⚠️  Please configure the secret first:")
    print("   databricks secrets put-secret weather_database weather-lakebase-url \\")
    print("     --string-value 'postgresql://user:password@host:port/db'")

# COMMAND ----------

# DBTITLE 1,Diagnose Secret Format
# Check secret configuration
import sys
sys.path.append('/Workspace/Users/shekarteststools@gmail.com/lakebase-weather-app')
from urllib.parse import urlparse
from setup_secrets import get_lakebase_url

try:
    url = get_lakebase_url()
    parsed = urlparse(url)
    
    print(f"Host: {parsed.hostname}")
    print(f"Database: {parsed.path.lstrip('/')}")
    print(f"Password: {'✓' if parsed.password else '❌ MISSING'}")
    
    if parsed.query:
        print(f"Query params: {parsed.query}")
    
    if parsed.password:
        print("\n✅ Ready to connect")
    else:
        print("\n❌ Re-run setup cell with password included")
        
except Exception as e:
    print(f"❌ Secret not configured: {e}")

# COMMAND ----------

# DBTITLE 1,Step 2: Initialize Database Schema
# MAGIC %md
# MAGIC ## Step 2: Create Database Tables and Indexes
# MAGIC
# MAGIC Now we'll create the required database schema:
# MAGIC - `weather_documents` table (stores raw weather data)
# MAGIC - `weather_embeddings` table (stores 384-dim vectors)
# MAGIC - HNSW vector index for fast cosine similarity search
# MAGIC - Helper views for monitoring
# MAGIC
# MAGIC **Option A: Using psql command-line (Recommended)**
# MAGIC ```bash
# MAGIC psql <your-lakebase-url> -f /Workspace/Users/shekarteststools@gmail.com/lakebase-weather-app/init_db.sql
# MAGIC ```
# MAGIC
# MAGIC **Option B: Using Python (Run next cell)**

# COMMAND ----------

# DBTITLE 1,Initialize Database via Python
# Initialize database schema using psycopg2
import psycopg2
from setup_secrets import get_lakebase_url

# Read the SQL file
with open('init_db.sql', 'r') as f:
    sql_script = f.read()

try:
    # Connect to database
    print("Connecting to Lakebase...")
    db_url = get_lakebase_url()
    conn = psycopg2.connect(db_url)
    conn.autocommit = True
    
    # Execute the schema
    print("Executing database schema...")
    with conn.cursor() as cur:
        cur.execute(sql_script)
    
    # Verify tables were created
    with conn.cursor() as cur:
        cur.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_name IN ('weather_documents', 'weather_embeddings')
            ORDER BY table_name;
        """)
        tables = cur.fetchall()
    
    conn.close()
    
    print("\n✅ SUCCESS: Database schema initialized")
    print("\nCreated tables:")
    for table in tables:
        print(f"  ✓ {table[0]}")
    print("\n✓ Ready to proceed to dependency installation")
    
except Exception as e:
    print(f"\n❌ ERROR: Failed to initialize database")
    print(f"   Error: {e}")
    import traceback
    traceback.print_exc()

# COMMAND ----------

# DBTITLE 1,Step 3: Install Python Dependencies
# MAGIC %md
# MAGIC ## Step 3: Install Required Python Packages
# MAGIC
# MAGIC We need to install the following packages:
# MAGIC - `flask` - Web framework
# MAGIC - `psycopg2-binary` - PostgreSQL driver
# MAGIC - `sentence-transformers` - Embedding model
# MAGIC - `requests` - HTTP client for NWS API
# MAGIC - `databricks-sdk` - For secrets management
# MAGIC
# MAGIC **Run the next cell to install all dependencies:**

# COMMAND ----------

# DBTITLE 1,Install Dependencies
# MAGIC %pip install -q -r /Workspace/Users/shekarteststools@gmail.com/lakebase-weather-app/requirements.txt
# MAGIC print("✅ All dependencies installed successfully")
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

# DBTITLE 1,Step 4: Test Weather API Client
# MAGIC %md
# MAGIC ## Step 4: Test NWS API Integration
# MAGIC
# MAGIC Let's verify that we can fetch weather data from the National Weather Service API.
# MAGIC
# MAGIC **Run the next cell to fetch sample weather data:**

# COMMAND ----------

# DBTITLE 1,Test NWS API Client
# Test the weather client
from weather_client import NWSWeatherClient

print("Testing NWS API client...\n")

try:
    client = NWSWeatherClient()
    
    # Fetch weather data for test locations
    locations = ["Chicago, IL", "Austin, TX"]
    print(f"Fetching weather data for: {', '.join(locations)}\n")
    
    documents = client.normalize_to_documents(locations)
    
    print(f"✅ SUCCESS: Fetched {len(documents)} weather documents\n")
    
    # Display summary
    alerts = [doc for doc in documents if doc['source_type'] == 'alert']
    forecasts = [doc for doc in documents if doc['source_type'] == 'forecast']
    
    print("Summary:")
    print(f"  • {len(alerts)} active alerts")
    print(f"  • {len(forecasts)} forecast periods")
    
    # Show sample documents
    if documents:
        print("\nSample documents:")
        for i, doc in enumerate(documents[:3], 1):
            print(f"\n{i}. {doc['source_type'].upper()}: {doc['headline']}")
            print(f"   Location: {doc['location']}")
            print(f"   Text preview: {doc['narrative_text'][:150]}...")
    
    print("\n✓ Ready to sync data to database")
    
except Exception as e:
    print(f"❌ ERROR: Failed to fetch weather data")
    print(f"   Error: {e}")
    import traceback
    traceback.print_exc()

# COMMAND ----------

# DBTITLE 1,Step 5: Sync Weather Data to Database
# MAGIC %md
# MAGIC ## Step 5: Load Weather Data into Lakebase
# MAGIC
# MAGIC Now we'll fetch weather data from NWS and store it in the database.
# MAGIC
# MAGIC **Run the next cell to sync weather data:**

# COMMAND ----------

# DBTITLE 1,Sync Weather Data
# Sync weather data to database
import psycopg2
import psycopg2.extras
from weather_client import NWSWeatherClient
from setup_secrets import get_lakebase_url

print("Starting weather data sync...\n")

try:
    # Fetch weather data
    client = NWSWeatherClient()
    locations = ["Chicago, IL", "Austin, TX", "Seattle, WA"]
    
    print(f"Fetching data for: {', '.join(locations)}")
    documents = client.normalize_to_documents(locations)
    print(f"✓ Fetched {len(documents)} documents\n")
    
    # Connect to database
    db_url = get_lakebase_url()
    conn = psycopg2.connect(db_url)
    
    # Upsert documents
    print("Upserting documents to database...")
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
    
    # Verify
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM weather_documents;")
        count = cur.fetchone()[0]
    
    conn.close()
    
    print(f"\n✅ SUCCESS: Synced {len(documents)} documents")
    print(f"   Total documents in database: {count}")
    print("\n✓ Ready to generate embeddings")
    
except Exception as e:
    print(f"\n❌ ERROR: Failed to sync weather data")
    print(f"   Error: {e}")
    import traceback
    traceback.print_exc()

# COMMAND ----------

# DBTITLE 1,Step 6: Generate Vector Embeddings
# MAGIC %md
# MAGIC ## Step 6: Create Vector Embeddings
# MAGIC
# MAGIC Now we'll generate 384-dimensional embeddings for semantic search:
# MAGIC - Chunk documents (800 chars, 100 overlap)
# MAGIC - Generate embeddings using `all-MiniLM-L6-v2`
# MAGIC - Bulk insert into `weather_embeddings` table
# MAGIC
# MAGIC **This may take a few minutes depending on the number of documents.**
# MAGIC
# MAGIC **Run the next cell to generate embeddings:**

# COMMAND ----------

# DBTITLE 1,Generate Embeddings
# Generate and ingest embeddings
%pip install --upgrade sentence-transformers
import psycopg2
import psycopg2.extras
from sentence_transformers import SentenceTransformer
from setup_secrets import get_lakebase_url

# Chunking parameters
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"

def chunk_text(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """Split text into overlapping chunks"""
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap
        if start >= len(text):
            break
    return chunks

print("="*60)
print("Weather Embeddings Generation")
print("="*60)
print(f"Model: {EMBEDDING_MODEL_NAME} (384 dimensions)")
print(f"Chunk size: {CHUNK_SIZE} | Overlap: {CHUNK_OVERLAP}")
print("="*60 + "\n")

try:
    # Load model
    print("Loading embedding model...")
    encoder = SentenceTransformer(EMBEDDING_MODEL_NAME)
    print("✓ Model loaded\n")
    
    # Connect to database
    db_url = get_lakebase_url()
    conn = psycopg2.connect(db_url)
    
    # Fetch documents without embeddings
    print("Fetching documents without embeddings...")
    with conn.cursor() as cur:
        cur.execute("""
            SELECT d.id, d.narrative_text 
            FROM weather_documents d
            LEFT JOIN weather_embeddings e ON d.id = e.document_id
            WHERE e.id IS NULL
            ORDER BY d.synced_at DESC;
        """)
        documents = cur.fetchall()
    
    if not documents:
        print("✓ All documents already have embeddings!\n")
    else:
        print(f"✓ Found {len(documents)} documents to process\n")
        
        # Process each document
        all_embeddings_data = []
        total_chunks = 0
        
        for doc_id, narrative_text in documents:
            chunks = chunk_text(narrative_text)
            if not chunks:
                continue
            
            print(f"  Processing {doc_id[:8]}... ({len(chunks)} chunks)")
            
            # Generate embeddings
            embeddings = encoder.encode(chunks, show_progress_bar=False)
            
            # Prepare for bulk insert
            for chunk_idx, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
                all_embeddings_data.append((
                    doc_id,
                    chunk_idx,
                    chunk,
                    embedding.tolist(),
                    EMBEDDING_MODEL_NAME
                ))
            
            total_chunks += len(chunks)
        
        # Bulk insert
        if all_embeddings_data:
            print(f"\nInserting {total_chunks} embeddings...")
            with conn.cursor() as cur:
                psycopg2.extras.execute_values(
                    cur,
                    """
                    INSERT INTO weather_embeddings 
                        (document_id, chunk_index, chunk_text, embedding, model_name)
                    VALUES %s
                    """,
                    all_embeddings_data,
                    template="(%s, %s, %s, %s::vector, %s)"
                )
            conn.commit()
            print(f"✓ Inserted {total_chunks} embeddings\n")
    
    # Verify
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM weather_embeddings;")
        total_embeddings = cur.fetchone()[0]
        cur.execute("SELECT COUNT(DISTINCT document_id) FROM weather_embeddings;")
        docs_with_embeddings = cur.fetchone()[0]
    
    conn.close()
    
    print("="*60)
    print("✅ SUCCESS: Embeddings generation complete")
    print("="*60)
    print(f"Total embeddings: {total_embeddings}")
    print(f"Documents with embeddings: {docs_with_embeddings}")
    print("\n✓ Ready to launch the dashboard")
    
except Exception as e:
    print(f"\n❌ ERROR: Failed to generate embeddings")
    print(f"   Error: {e}")
    import traceback
    traceback.print_exc()

# COMMAND ----------

# DBTITLE 1,Step 7: Verify Setup
# MAGIC %md
# MAGIC ## Step 7: Verify Complete Setup
# MAGIC
# MAGIC Let's verify that everything is set up correctly:
# MAGIC
# MAGIC **Run the next cell to check system status:**

# COMMAND ----------

# DBTITLE 1,Verify System Status
# Verify complete setup
import psycopg2
from setup_secrets import get_lakebase_url

print("="*60)
print("Weather Intelligence System Status")
print("="*60 + "\n")

try:
    db_url = get_lakebase_url()
    conn = psycopg2.connect(db_url)
    
    # Check tables
    print("📊 Database Tables:")
    with conn.cursor() as cur:
        cur.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_name IN ('weather_documents', 'weather_embeddings')
            ORDER BY table_name;
        """)
        tables = cur.fetchall()
    for table in tables:
        print(f"  ✓ {table[0]}")
    
    # Check data
    print("\n📈 Data Statistics:")
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM weather_documents;")
        total_docs = cur.fetchone()[0]
        print(f"  • Total documents: {total_docs}")
        
        cur.execute("SELECT COUNT(DISTINCT document_id) FROM weather_embeddings;")
        docs_with_embeddings = cur.fetchone()[0]
        print(f"  • Documents with embeddings: {docs_with_embeddings}")
        
        cur.execute("SELECT COUNT(*) FROM weather_embeddings;")
        total_chunks = cur.fetchone()[0]
        print(f"  • Total embedding chunks: {total_chunks}")
        
        cur.execute("SELECT COUNT(DISTINCT location) FROM weather_documents;")
        location_count = cur.fetchone()[0]
        print(f"  • Unique locations: {location_count}")
        
        cur.execute("""
            SELECT source_type, COUNT(*) 
            FROM weather_documents 
            GROUP BY source_type;
        """)
        source_counts = cur.fetchall()
        print("\n📍 Source Types:")
        for source_type, count in source_counts:
            print(f"  • {source_type}: {count} documents")
        
        # Check vector index
        cur.execute("""
            SELECT indexname 
            FROM pg_indexes 
            WHERE tablename = 'weather_embeddings' 
            AND indexname LIKE '%hnsw%';
        """)
        indexes = cur.fetchall()
    
    conn.close()
    
    print("\n🔍 Vector Index:")
    if indexes:
        for idx in indexes:
            print(f"  ✓ {idx[0]} (HNSW)")
    else:
        print("  ⚠️  No HNSW index found")
    
    print("\n" + "="*60)
    print("✅ System Status: READY")
    print("="*60)
    print("\n🚀 Next Steps:")
    print("  1. Run: python app.py")
    print("  2. Open: http://localhost:8000")
    print("  3. Use the dashboard to sync data and search!")
    
except Exception as e:
    print(f"\n❌ ERROR: System verification failed")
    print(f"   Error: {e}")

# COMMAND ----------

# DBTITLE 1,Launch Instructions
# MAGIC %md
# MAGIC ## 🎉 Setup Complete!
# MAGIC
# MAGIC ### To Launch the Dashboard:
# MAGIC
# MAGIC **Option 1: Command Line**
# MAGIC ```bash
# MAGIC cd /Workspace/Users/shekarteststools@gmail.com/lakebase-weather-app
# MAGIC python app.py
# MAGIC ```
# MAGIC
# MAGIC Then visit: **http://localhost:8000**
# MAGIC
# MAGIC **Option 2: Deploy as Databricks App**
# MAGIC ```bash
# MAGIC databricks apps create lakebase-weather-app \
# MAGIC   --source-code-path /Workspace/Users/shekarteststools@gmail.com/lakebase-weather-app
# MAGIC ```
# MAGIC
# MAGIC ### Dashboard Features:
# MAGIC
# MAGIC ✅ **Left Panel - Data Sync**
# MAGIC - Enter locations (e.g., "Chicago, IL; Austin, TX")
# MAGIC - Set document limits
# MAGIC - Filter by source type (alerts/forecasts)
# MAGIC - Click "Sync Weather Data"
# MAGIC
# MAGIC ✅ **Right Panel - Semantic Search**
# MAGIC - Enter natural language queries
# MAGIC - Select top-k results (5/10/15/20)
# MAGIC - Enable AI-generated summaries (RAG)
# MAGIC - View results with similarity scores
# MAGIC
# MAGIC ✅ **Metrics Dashboard**
# MAGIC - Total documents
# MAGIC - Embedding coverage
# MAGIC - Locations tracked
# MAGIC - Vector model info
# MAGIC
# MAGIC ### Example Queries:
# MAGIC
# MAGIC 1. "What severe weather is expected this week?"
# MAGIC 2. "Are there any wind advisories?"
# MAGIC 3. "Show me temperature forecasts"
# MAGIC 4. "What are the active weather alerts?"
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC **📚 For more details, see:**
# MAGIC - [README.md](./README.md) - Full documentation
# MAGIC - [QUICKSTART.md](./QUICKSTART.md) - Quick start guide
# MAGIC
# MAGIC **🎨 Design Notes:**
# MAGIC - Modern card-based UI with warm amber/orange theme
# MAGIC - Zero JavaScript - pure server-side rendering
# MAGIC - Responsive design for desktop and mobile

# COMMAND ----------

