# Weather Intelligence Vector Search Pipeline

An end-to-end weather intelligence application using Flask, Lakebase (PostgreSQL with pgvector), and the National Weather Service (NWS) API. This app demonstrates vector similarity search for weather documents using semantic embeddings.

## Architecture

```
┌─────────────────┐
│  NWS API        │
│  (Weather Data) │
└────────┬────────┘
         │
         ▼
┌─────────────────────────────────┐
│  weather_client.py              │
│  • Fetches alerts & forecasts   │
│  • Normalizes to documents      │
└────────┬────────────────────────┘
         │
         ▼
┌─────────────────────────────────┐
│  Lakebase (PostgreSQL/pgvector) │
│  • weather_documents table      │
│  • weather_embeddings table     │
│  • HNSW vector index            │
└────────┬────────────────────────┘
         │
         ▼
┌─────────────────────────────────┐
│  ingest_weather_embeddings.py   │
│  • Chunks text (800/100)        │
│  • Generates embeddings (384d)  │
│  • Bulk inserts to Lakebase     │
└────────┬────────────────────────┘
         │
         ▼
┌─────────────────────────────────┐
│  Flask API (app.py)             │
│  • POST /weather/sync           │
│  • POST /weather/search         │
│  • GET  /weather/stats          │
└─────────────────────────────────┘
```

## Deployment

### Option 1: Databricks Apps (Recommended)

```bash
# Deploy as a Databricks App
databricks apps create weather-app --source-path ./lakebase-weather-app

# Check status
databricks apps get weather-app

# View logs
databricks apps logs weather-app
```

### Option 2: Local Testing

```bash
# Test configuration first
python test_setup.py

# Run locally (after test passes)
export RUN_FLASK_APP=1
python app.py
```

**Important**: Do NOT run `app.py` directly in a Databricks notebook - it will crash the kernel. Use `test_setup.py` for validation in notebooks, and deploy as a Databricks App for production.

## Project Structure

```
lakebase-weather-app/
├── app.py                          # Flask API with endpoints
├── app.yaml                        # Databricks App configuration
├── test_setup.py                   # Configuration test script (notebook-safe)
├── weather_client.py               # NWS API client
├── setup_secrets.py                # Database URL from secrets
├── ingest_weather_embeddings.py    # Batch embedding ingestion
├── init_db.sql                     # Database schema (DDL)
├── requirements.txt                # Python dependencies
└── README.md                       # This file
```

## Setup Instructions

### 1. Create Lakebase Database

First, create a Lakebase database in your Databricks workspace:
- Navigate to Lakebase in the Databricks UI
- Create a new database/endpoint
- Note the connection URL

### 2. Initialize Database Schema

Run the DDL to create tables and indexes:

```bash
psql <your-lakebase-connection-url> -f init_db.sql
```

This creates:
- `weather_documents` table (stores raw weather data)
- `weather_embeddings` table (stores text chunks and 384-dim vectors)
- HNSW vector index for efficient cosine similarity search
- Helper views for monitoring

### 3. Configure Databricks Secrets

Store your Lakebase database connection URL in Databricks secrets:

```bash
# Create secret scope
databricks secrets create-scope weather_database

# Store the connection URL (paste your full URL as-is)
databricks secrets put-secret weather_database weather-lakebase-url \
  --string-value 'postgresql://user:password@ep-xxx.database.us-east-2.cloud.databricks.com/databricks_postgres?sslmode=require'
```

**Note:** The connection URL can be in any of these formats:
```
postgresql://username:password@host/database
postgresql://username:password@host:port/database
postgresql://username:password@host/database?sslmode=require
```

Just paste the URL exactly as provided by Lakebase, including any query parameters.

You can get this URL from your Lakebase project settings in the Databricks UI.

Or use the interactive **Setup_Guide** notebook for step-by-step configuration.

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Sync Weather Data

Fetch weather data from NWS and load into Lakebase:

```bash
curl -X POST http://localhost:8000/weather/sync \
  -H "Content-Type: application/json" \
  -d '{"locations": ["Chicago, IL", "Austin, TX", "Seattle, WA"]}'
```

### 6. Generate Embeddings

Run the batch embedding pipeline:

```bash
python ingest_weather_embeddings.py
```

This will:
- Fetch all documents without embeddings
- Chunk each document (800 chars, 100 overlap)
- Generate 384-dimensional embeddings using `all-MiniLM-L6-v2`
- Bulk insert into `weather_embeddings` table

### 7. Start the Flask App

```bash
python app.py
```

The API will be available at `http://localhost:8000`

## API Endpoints

### `GET /`
Health check and service information

### `POST /weather/sync`
Fetch weather data from NWS and upsert into database

**Request:**
```json
{
  "locations": ["Chicago, IL", "Austin, TX"]
}
```

**Response:**
```json
{
  "status": "success",
  "synced_count": 15,
  "locations": ["Chicago, IL", "Austin, TX"]
}
```

### `POST /weather/search`
Vector similarity search for weather information

**Request:**
```json
{
  "query": "What severe weather is expected this week?",
  "top_k": 5
}
```

**Response:**
```json
{
  "query": "What severe weather is expected this week?",
  "results": [
    {
      "document_id": "abc123",
      "location": "Chicago, IL",
      "source_type": "alert",
      "headline": "Winter Storm Warning",
      "chunk_text": "Heavy snow expected...",
      "similarity": 0.8542
    }
  ]
}
```

### `GET /weather/stats`
Database statistics

**Response:**
```json
{
  "total_documents": 42,
  "documents_with_embeddings": 42,
  "total_chunks": 187,
  "locations": ["Austin, TX", "Chicago, IL"],
  "source_types": {"alert": 5, "forecast": 37}
}
```

## Vector Search Implementation

The app uses **pgvector** with **cosine similarity** for semantic search:

1. **Embedding Generation**: Text is embedded using `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions)
2. **Chunking**: Documents are split into 800-character chunks with 100-character overlap
3. **Index**: HNSW (Hierarchical Navigable Small World) index for approximate nearest neighbor search
4. **Search**: Query text is embedded and compared using cosine distance operator `<=>`

### Example SQL Query

```sql
SELECT 
    d.id, d.location, d.headline, e.chunk_text,
    1 - (e.embedding <=> query_vector) AS similarity
FROM weather_embeddings e
JOIN weather_documents d ON d.id = e.document_id
ORDER BY e.embedding <=> query_vector
LIMIT 5;
```

## Key Components

### Weather Client (`weather_client.py`)
- Fetches active alerts and multi-day forecasts from NWS API
- Normalizes data to `weather_documents` schema
- Handles geocoding for common US cities

### Database Schema (`init_db.sql`)
- `weather_documents`: Stores raw weather data with JSONB payload
- `weather_embeddings`: Stores text chunks with 384-dim vectors
- HNSW vector index for efficient similarity search
- Helper views for monitoring embedding coverage

### Embedding Pipeline (`ingest_weather_embeddings.py`)
- Sliding window chunking (800 chars, 100 overlap)
- Batch embedding generation using SentenceTransformers
- Bulk insert using `execute_values` for efficiency
- Idempotent: only processes documents without embeddings

### Flask API (`app.py`)
- `/weather/sync`: Triggers NWS data harvest
- `/weather/search`: Performs vector similarity search
- `/weather/stats`: Returns database metrics
- Global model initialization for efficiency

## Performance Characteristics

- **Chunking**: 800 characters with 100-character overlap ensures context preservation
- **Embedding Model**: `all-MiniLM-L6-v2` balances speed and accuracy (384 dimensions)
- **Vector Index**: HNSW with `m=16`, `ef_construction=64` for fast approximate search
- **Bulk Operations**: `execute_values` for efficient batch inserts

## Deployment

To deploy as a Databricks App:

```bash
databricks apps create lakebase-weather-app \
  --source-code-path lakebase-weather-app
```

The app will automatically use the `app.yaml` configuration.

## Troubleshooting

**Issue**: Secret not found error
- **Solution**: Verify secret scope and key exist: `databricks secrets list-secrets weather_database`

**Issue**: Database connection error
- **Solution**: Test connection URL directly with psql

**Issue**: No embeddings generated
- **Solution**: Check that documents exist: `SELECT COUNT(*) FROM weather_documents;`

**Issue**: Slow vector search
- **Solution**: Verify HNSW index exists: `\d weather_embeddings` in psql

## Extensions

- Add more locations via geocoding API
- Implement filtering by location, date range, severity
- Add caching layer for frequent queries
- Schedule periodic sync jobs
- Add authentication and rate limiting