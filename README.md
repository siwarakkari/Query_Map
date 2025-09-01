# SQL Query Normalizer with Vector Database & Postgres Event Triggers

## 📌 Project Description

This project enables **SQL query normalization from Arabic natural language** using a **vector database (Chroma)** and **Postgres triggers**.  
The system extracts database schema and unique column values, embeds them into a vector database, and leverages them to **map user queries into structured SQL components**.

When the user sends a query in Arabic, the system returns a list of JSON structures containing:
-**view** value in the user query
- **Correct** (from database references)  
- **field**  (target column name)
- **keyword** (`WHERE`, `GROUP BY`, `ORDER BY`, etc.)  

The system automatically:  
1. Restores a Postgres database from a dump.  
2. Creates **event triggers** in Postgres to track schema/column changes.  
3. Maintains a **vector database** with embeddings from Postgres.  
4. Exposes APIs with **FastAPI** to interact with the system.  

---

## 🏗 Architecture

The project follows **Hexagonal Architecture (Ports & Adapters)**:  

- **Adapters**: Postgres, ChromaDB  
- **Application Layer**: Query normalization logic, vector operations  
- **Ports**: REST API (FastAPI)  
- **Infrastructure**: Docker, Event triggers  

---

## 🚀 Features

- 🔄 **Automatic sync** between Postgres and ChromaDB (via triggers + listener)  
- 🌍 **Arabic Natural Language to SQL** query mapping  
- 🧩 **Embeddings-based normalization** of values  
- ⚡ **FastAPI REST API** endpoints:
  - `POST /create_vector_db` → Build initial vector DB from Postgres  
  - `POST /normalize_query` → Normalize Arabic query and return corrected values  

---

## 📂 Project Structure


## Architecture
```
app/
  domain/                      # Entities / value objects (pure)
  application/                 # Use cases + ports (interfaces)
  adapters/
    inbound/                   # FastAPI controller (entry)
    outboun d/                 # LLM + DB metadata + dictionary adapters
  config/                      # DI wiring (bootstrap)
main.py                        # FastAPI app
```



## 🚀 Features

- 🔄 **Automatic sync** between Postgres and ChromaDB (via triggers + listener)  
- 🌍 **Arabic Natural Language to SQL** query mapping  
- 🧩 **Embeddings-based normalization** of values  
- ⚡ **FastAPI REST API** endpoints:
  - `POST /create_vector_db` → Build initial vector DB from Postgres  
  - `POST /normalize_query` → Normalize Arabic query and return corrected values  

---


---

## ⚙️ Setup

### 1️⃣ Clone the repository
```bash
git clone https://github.com/your-username/sql-normalizer.git
cd sql-normalizer
```
2️⃣ Configure environment variables

Set Up .env file:
```bash
POSTGRES_USER=postgres
POSTGRES_PASSWORD=yourpassword
POSTGRES_DB=statdb
PGHOST=postgres
PGPORT=5432


3️⃣ Run with Docker
```bash
docker-compose up -d --build
```

This will:

Start Postgres with your database dump restored

Start FastAPI backend

Start the schema listener service

📡 API Endpoints
🔹 Create Vector DB
```bash
POST /create_vector_db
```

Initializes the vector database with column names & unique values from Postgres.

Creates indexes for query embedding lookup.

🔹 Normalize Query
```bash
POST /normalize_query
```

Request body:
```bash

{
  "query": "أعطني عدد الرخص التي تم إلغاؤها في الرياض حسب المدينة"
}


Response:

{
  "corrected_value": [
    {
      "view": "تم إلغاؤها",
      "correct": [
        "ملغية"
      ],
      "keyword": "where",
      "field": "LIC_STATUS"
    },
    {
      "view": "الرياض",
      "correct": [
        "الرياض"
      ],
      "keyword": "where",
      "field": "REGION_NMAE"
    },
    {
      "view": "حسب الأمانة",
      "correct": [
        "أمانة العاصمة المقدسة"
      ],
      "keyword": "group by",
      "field": "AMANA_NAME"
    }
  ]
}
```
🔔 Postgres Event Trigger

A custom SQL trigger (triggers.sql) is installed on Postgres.

On schema change (column add/remove/modify), it calls pg_notify.

listener.py listens for these notifications and updates the Chroma collection.


📌 Tech Stack

Backend: FastAPI (Python)

Database: PostgreSQL

pgadmin

Vector DB: ChromaDB

Embedding: OpenAI / Sentence Transformers

Architecture: Hexagonal (Ports & Adapters)

Infra: Docker & Docker Compose