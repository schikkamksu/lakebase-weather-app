# Weather Intelligence Dashboard - Quick Start Guide

## 🎞️ What You Just Built

A complete **server-side rendered** Weather Intelligence dashboard with:

* ✅ **Beautiful UI** with warm amber/orange theme
* ✅ **Zero JavaScript** - pure HTML forms and server-side rendering
* ✅ **Vector search** with pgvector and HNSW indexing
* ✅ **Live metrics** dashboard
* ✅ **Sync control panel** for NWS data ingestion
* ✅ **Semantic search** with cosine similarity
* ✅ **AI-generated summaries** (RAG feature)

## 📚 Project Structure

```
lakebase-weather-app/
├── templates/
│   └── index.html          # Main dashboard template (Jinja2)
├── static/
│   └── style.css           # Modern card-based CSS design
├── app.py                  # Updated Flask app with template rendering
├── weather_client.py       # NWS API client
├── setup_secrets.py        # Databricks secrets loader
├── ingest_weather_embeddings.py  # Batch embedding pipeline
├── init_db.sql             # Database schema (DDL)
├── requirements.txt        # Python dependencies
├── app.yaml                # Databricks App config
└── README.md               # Full documentation
```

## 🚀 Quick Start (5 Steps)

### Step 1: Set Up Lakebase Database

1. Create a Lakebase PostgreSQL database in your Databricks workspace
2. Note the connection URL: `postgresql://user:password@host:port/dbname`
3. Run the schema initialization:

```bash
psql <your-connection-url> -f init_db.sql
```

This creates:
- `weather_documents` table
- `weather_embeddings` table with `VECTOR(384)` column
- HNSW vector index for fast cosine similarity search
- Helper views for monitoring

### Step 2: Configure Databricks Secrets

Store your Lakebase connection URL as a Base64-encoded secret:

```bash
# Encode your connection URL
echo 'postgresql://user:password@host:port/dbname' | base64

# Create secret scope
databricks secrets create-scope weather_database

# Store the secret
databricks secrets put-secret weather_database weather-lakebase-url \
  --string-value "<paste-base64-encoded-url>"
```

Test it:

```bash
python setup_secrets.py
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

Key packages:
- `flask` - Web framework
- `psycopg2-binary` - PostgreSQL driver
- `sentence-transformers` - Embedding model
- `databricks-sdk` - For secrets management

### Step 4: Start the Flask App

```bash
python app.py
```

The dashboard will be available at: **http://localhost:8000**

### Step 5: Sync Data and Search

1. **Open the dashboard** in your browser
2. **Sync weather data** using the left panel:
   - Enter locations: `Chicago, IL; Austin, TX; Seattle, WA`
   - Set document limit (e.g., 50)
   - Click "Sync Weather Data"
3. **Generate embeddings** (run this in a separate terminal):
   ```bash
   python ingest_weather_embeddings.py
   ```
4. **Try a semantic search**:
   - Query: "What severe weather is expected this week?"
   - Select Top 10 results
   - Check "Include AI-generated summary" for RAG
   - Click "Search"

## 🎨 UI Features

### Dashboard Layout

**Header Section:**
- Title with gradient amber styling
- Green "Lakebase connected" status badge (animated pulse)
- Subtitle with service description

**Metrics Bar (4 Cards):**
1. Total Documents
2. Embeddings (chunks)
3. Locations tracked
4. Vector Model (all-MiniLM-L6-v2 · 384d)

**Left Column - Sync Control:**
- Locations input (semicolon-separated)
- Document limit slider
- Source type filter (both/alerts/forecasts)
- Primary "Sync Weather Data" button
- Success/error message display

**Right Column - Search Panel:**
- Natural language query textarea
- Source type filter dropdown
- Top-k results selector (5/10/15/20)
- "Include AI summary" checkbox (RAG)
- Prominent "Search" button

**Search Results:**
- Card-based layout for each result
- Location pin icon + name
- Source tag (alert/forecast) with color coding
- Headline in bold
- Chunk text preview in highlighted box
- Similarity score with progress bar
- AI summary section (if enabled)

### Design System

**Color Palette:**
- Primary: Amber/Orange gradient (`#f59e0b` to `#d97706`)
- Background: Warm gray (`#fafaf9`)
- Cards: White with subtle shadows
- Success: Green (`#10b981`)
- Alert tags: Red background
- Forecast tags: Blue background

**Typography:**
- System font stack (San Francisco, Segoe UI, Roboto)
- Clear hierarchy with size and weight variations

**Interactions:**
- Hover effects on cards (lift + shadow)
- Focus states on form inputs (amber glow)
- Smooth transitions (0.2s ease)

## 🛠️ API Endpoints

### Web Dashboard Routes

| Route | Method | Description |
|-------|--------|-------------|
| `/` | GET | Main dashboard page |
| `/weather/sync` | POST | Sync weather data (form submission) |
| `/weather/search` | POST | Vector search (form submission) |

### JSON API Routes

| Route | Method | Description |
|-------|--------|-------------|
| `/weather/stats` | GET | Database statistics (JSON) |

## 🧑‍💻 Developer Notes

### Server-Side Rendering

* **No JavaScript required** - all interactions via HTML forms
* **Jinja2 templates** for dynamic content rendering
* **Form data** parsed with `request.form`
* **Template context** includes metrics, results, messages

### Vector Search Implementation

```sql
SELECT 
    d.id, d.location, d.source_type, d.headline, 
    e.chunk_text,
    1 - (e.embedding <=> %s::vector) AS similarity
FROM weather_embeddings e
JOIN weather_documents d ON d.id = e.document_id
ORDER BY e.embedding <=> %s::vector
LIMIT %s;
```

* **Cosine distance operator**: `<=>` (pgvector)
* **Similarity score**: `1 - distance` (higher is better)
* **HNSW index**: Fast approximate nearest neighbor search

### AI Summary (RAG)

Simple aggregation-based summary:
- Counts locations, alerts, and forecasts
- Can be extended with LLM integration

## 💡 Next Steps

1. **Deploy as Databricks App**:
   ```bash
   databricks apps create lakebase-weather-app \
     --source-code-path lakebase-weather-app
   ```

2. **Schedule automatic syncs**:
   - Create a Databricks Job to run sync daily
   - Trigger embedding generation after sync

3. **Enhance AI summaries**:
   - Integrate with OpenAI or Databricks Foundation Model API
   - Pass top search results as context to LLM

4. **Add more locations**:
   - Integrate geocoding API for arbitrary locations
   - Support ZIP codes and coordinates

5. **Add filtering**:
   - Date range filters
   - Severity levels for alerts
   - Location-based filtering

## 📝 Testing the Dashboard

### Test Queries

1. **Severe weather**: "What severe weather warnings are active?"
2. **Temperature**: "What are the temperature forecasts for the week?"
3. **Precipitation**: "Is rain or snow expected?"
4. **Wind**: "Are there any wind advisories?"

### Expected Results

- Results should be ranked by semantic similarity
- Alert tags should be red, forecast tags blue
- Similarity scores typically range from 0.6-0.95
- AI summary should aggregate location and source counts

## ❓ Troubleshooting

**Issue**: Secret not found
- **Fix**: Run `python setup_secrets.py` to test
- **Check**: `databricks secrets list-secrets weather_database`

**Issue**: No search results
- **Fix**: Run `python ingest_weather_embeddings.py` first
- **Check**: Query `SELECT COUNT(*) FROM weather_embeddings;`

**Issue**: CSS not loading
- **Fix**: Verify `static/style.css` exists
- **Check**: Flask logs for 404 errors

**Issue**: Template not found
- **Fix**: Verify `templates/index.html` exists
- **Check**: Flask logs for template errors

## 📚 Documentation

See [README.md](README.md) for:
- Detailed architecture
- Database schema details
- API documentation
- Embedding pipeline explanation
- Performance characteristics

---

**Built with:** Flask · Lakebase (pgvector) · Jinja2 · NWS API · SentenceTransformers