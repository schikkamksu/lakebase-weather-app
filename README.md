# Weather Intelligence App

A Databricks Lakebase-powered application for storing, embedding, and searching weather documents using vector similarity.

## Overview

This application provides:
- **Vector-based semantic search** of weather documents using sentence embeddings
- **Dashboard UI** displaying real-time statistics (documents, embeddings, locations)
- **RESTful API** for syncing weather data and performing searches
- **Automatic table creation** on app startup
- **PostgreSQL with pgvector** for efficient similarity search using HNSW indexes

## Architecture

```
┌─────────────────┐
│   app.py        │  ← Main Flask application with dashboard
│                 │  ← Creates tables on startup
│                 │  ← Handles /weather/sync, /search, /embed
└─────────────────┘
         │
         ├── Reads from Databricks Secrets
         │   (scope: weather_database, key: weather-lakebase-url)
         │
         ↓
┌─────────────────┐
│  Lakebase       │  ← PostgreSQL with pgvector extension
│  Database       │  ← weather_documents table
│                 │  ← weather_embeddings table (VECTOR(384))
└─────────────────┘
```

## Setup

### 1. Prerequisites
- Databricks workspace
- Lakebase PostgreSQL database with pgvector extension
- Python 3.9+

### 2. Configure Secrets

Run `setup_secrets.py` to store your Lakebase connection URL:

```bash
python setup_secrets.py
```

This creates:
- **Scope**: `weather_database`
- **Key**: `weather-lakebase-url`
- **Permissions**: READ for all users

### 3. Install Dependencies

```bash
pip install flask psycopg2-binary sentence-transformers databricks-sdk
```

### 4. Run the Application

```bash
python app.py
```

The app will:
1. Initialize the database tables (if they don't exist)
2. Load the sentence transformer model (`all-MiniLM-L6-v2`)
3. Start the Flask server on `http://0.0.0.0:8080`

## Database Schema

### weather_documents
```sql
CREATE TABLE weather_documents (
    id VARCHAR(255) PRIMARY KEY,
    location VARCHAR(255) NOT NULL,
    source_type VARCHAR(50) NOT NULL,
    headline TEXT,
    narrative_text TEXT NOT NULL,
    issued_at TIMESTAMP WITH TIME ZONE,
    payload JSONB,
    synced_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```

### weather_embeddings
```sql
CREATE TABLE weather_embeddings (
    id SERIAL PRIMARY KEY,
    document_id VARCHAR(255) REFERENCES weather_documents(id) ON DELETE CASCADE,
    chunk_index INT NOT NULL,
    chunk_text TEXT NOT NULL,
    embedding VECTOR(384),
    model_name VARCHAR(100) DEFAULT 'all-MiniLM-L6-v2',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- HNSW index for fast cosine similarity search
CREATE INDEX weather_embeddings_hnsw_idx 
ON weather_embeddings USING hnsw (embedding vector_cosine_ops);
```

## API Endpoints

### Dashboard
```
GET /
```
Displays "Weather Info" dashboard with:
- Total documents count
- Total embeddings count
- Unique locations count
- Sample locations list

### Sync Weather Documents
```
POST /weather/sync
Content-Type: application/json

{
  "documents": [
    {
      "id": "unique-doc-id",
      "location": "Chicago, IL",
      "source_type": "weather",
      "headline": "Severe Storm Warning",
      "narrative_text": "A severe thunderstorm is expected...",
      "issued_at": "2024-01-15T10:30:00Z",
      "payload": {"severity": "high"}
    }
  ]
}
```

**Response:**
```json
{
  "status": "success",
  "synced_count": 1
}
```

### Generate Embeddings
```
POST /weather/embed
```
Processes all documents without embeddings and generates 384-dimensional vectors.

**Response:**
```json
{
  "status": "success",
  "processed_documents": 5,
  "created_embeddings": 23
}
```

### Semantic Search
```
POST /weather/search
Content-Type: application/json

{
  "query": "tornado warnings in the midwest",
  "top_k": 5
}
```

**Response:**
```json
{
  "query": "tornado warnings in the midwest",
  "results": [
    {
      "document_id": "doc-123",
      "location": "Chicago, IL",
      "headline": "Tornado Warning",
      "narrative_text": "A tornado has been spotted...",
      "chunk_text": "A tornado has been spotted moving northeast...",
      "similarity": 0.8542
    }
  ]
}
```

## Usage Example

```python
import requests

# 1. Sync documents
response = requests.post('http://localhost:8080/weather/sync', json={
    "documents": [
        {
            "id": "wx-001",
            "location": "Austin, TX",
            "source_type": "weather",
            "headline": "Heat Advisory",
            "narrative_text": "Temperatures expected to reach 105°F today. Stay hydrated and avoid outdoor activities during peak hours.",
            "issued_at": "2024-08-09T08:00:00Z"
        }
    ]
})

# 2. Generate embeddings
response = requests.post('http://localhost:8080/weather/embed')

# 3. Search
response = requests.post('http://localhost:8080/weather/search', json={
    "query": "high temperatures and heat safety",
    "top_k": 3
})
print(response.json())
```

## Project Structure

```
lakebase-weather-app/
├── app.py                          # Main Flask application
├── setup_secrets.py                # Configure Databricks secrets
├── ingest_weather_embeddings.py    # Batch embedding generation
├── templates/
│   └── dashboard.html              # Dashboard HTML template
├── static/
│   └── css/
│       └── style.css               # All styling and animations
└── sql/
    └── DDL_documents_embeddings.py # Reference DDL
```

### Architecture Highlights

✨ **No JavaScript Required!** - Pure HTML + CSS + Python (Flask)
- Server-side form handling with Flask routes
- Flash messages for status notifications
- CSS animations for visual effects
- Template rendering with Jinja2

## Key Changes Made

✅ **Updated secret key**: Changed from generic `LAKEBASE_URL` to `weather-lakebase-url` in scope `weather_database`

✅ **Auto table creation**: Tables are now created automatically on app startup (no need to run DDL separately)

✅ **Dashboard UI**: Added "Weather Info" heading with real-time statistics displaying document, embedding, and location counts

✅ **Consistent connections**: All files now use the weather Lakebase URL from Databricks secrets

✅ **Embedding endpoint**: Added `/weather/embed` API for on-demand embedding generation

✅ **Error handling**: Improved error handling across all endpoints

## Troubleshooting

### Database Connection Issues
- Verify secrets are set correctly: Check `weather_database` scope has `weather-lakebase-url` key
- Test connection URL format: `postgresql://user:password@host:port/database`

### pgvector Extension
- Ensure pgvector is installed: `CREATE EXTENSION IF NOT EXISTS vector;`
- Check HNSW index support (PostgreSQL 12+ required)

### Model Loading
- First run downloads `all-MiniLM-L6-v2` (~90MB) from HuggingFace
- Requires internet access and ~400MB RAM

## License

MIT