import time
import os
import psycopg2
import psycopg2.extras
import chromadb
from openai import AzureOpenAI
from dotenv import load_dotenv
import logging
from typing import List, Dict, Any, Optional
from psycopg2 import OperationalError, sql, extras

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

load_dotenv()

# Use environment variables
DB_HOST = os.getenv("DB_HOST", "postgres")
DB_PORT = int(os.getenv("DB_PORT", 5432))
DB_NAME = os.getenv("DB_NAME", "statdb")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "siwarsiwar0000")

class VectorDBAdapter:
    def __init__(self, persist_dir: str = "./stat_vdb"):
        # Chroma client
        self.client = chromadb.PersistentClient(path=persist_dir)
        self.collection = self.client.get_or_create_collection("unique_values")
        self.excluded_columns = ["SHOP_AREA", "ISIC_DESC"]

        # Manually define tables (schema, table) pairs
        self.tables = ["commercial_license"]

        # Postgres connection
        def connect_with_retry(max_attempts=5, delay=5):
            attempts = 0
            while attempts < max_attempts:
                try:
                    conn = psycopg2.connect(
                        host=DB_HOST,
                        port=DB_PORT,
                        dbname=DB_NAME,
                        user=DB_USER,
                        password=DB_PASSWORD
                    )
                    print("Successfully connected to PostgreSQL")
                    return conn
                except OperationalError as e:
                    attempts += 1
                    print(f"Connection attempt {attempts}/{max_attempts} failed: {e}")
                    if attempts == max_attempts:
                        raise Exception("Failed to connect to PostgreSQL after maximum attempts")
                    time.sleep(delay)
            raise Exception("Failed to connect to PostgreSQL")

        self.pg_conn = connect_with_retry()
        self.pg_conn.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_AUTOCOMMIT)

        # OpenAI client
        self.openai = AzureOpenAI(
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
        )

    # ---------------- Helper functions ----------------
    def is_numeric(self, value: str) -> bool:
        """Check if a string value represents a number (int or float)."""
        try:
            float(value)
            return True
        except ValueError:
            return False
    # ---------------- return columns ----------------
    def get_columns(self):
        distinct_col=[]
        for table in self.tables:
            cols = self.fetch_table_columns(table)
            for col in cols:
                column_name = col["column_name"]
                # Process only text columns, skip excluded
                if col["data_type"] in ("text", "character varying", "character", "varchar", "char") and column_name not in self.excluded_columns:
                    distinct_col.append(column_name)
        print (distinct_col)
        return distinct_col


    # ---------------- Postgres helpers ----------------
    def fetch_table_columns(self, table: str):
        cur = self.pg_conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        cur.execute("""
            SELECT column_name, data_type, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_name = %s
            ORDER BY ordinal_position;
        """, (table,))
        return [dict(r) for r in cur.fetchall()]

    def fetch_column_values(self, table: str, column_name: str):
        cur = self.pg_conn.cursor()
        try:
            cur.execute(f"""
                SELECT DISTINCT "{column_name}"
                FROM "{table}"
                WHERE "{column_name}" IS NOT NULL;
            """)
            return [row[0] for row in cur.fetchall()]
        except Exception as e:
            logger.error(f"Error fetching values for {table}.{column_name}: {e}")
            return []

    # ---------------- OpenAI embedding ----------------
    def _get_embedding(self, text: str):
        try:
            resp = self.openai.embeddings.create(
                model=os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME"),
                input=[text]
            )
            return resp.data[0].embedding
        except Exception as e:
            logger.error(f"Failed to generate embedding for text '{text}': {e}")
            return None

    # ---------------- Document ID generation ----------------
    def _generate_doc_id(self, table: str, column_name: str, value: str) -> str:
        """Generate a unique document ID for ChromaDB."""
        safe_value = value.replace(' ', '_').replace('/', '_').replace('\\', '_')
        return f"{table}.{column_name}_{safe_value}"

        # ---------------- Initial build ----------------
    def build(self):
        """Initial load: process manually defined tables, fetch text columns, embed non-numeric unique values, and store in Chroma."""
        for table in self.tables:
            logger.info(f"Starting to build table: {table}")
            cols = self.fetch_table_columns(table)
            for col in cols:
                column_name = col["column_name"]
                # Process only text columns, skip excluded
                if col["data_type"] in ("text", "character varying", "character", "varchar", "char"):
                    values = self.fetch_column_values(table, column_name)
                    for v in values:
                        self.add_value_to_vdb(table, column_name, str(v))

    # ---------------- Incremental update methods ----------------
    def add_value_to_vdb(self, table_name: str, column_name: str, value: str) -> bool:
        """Add a single value to the vector database, with checks for exclusion and numeric values."""
        val_str = str(value).strip()
       

        # Check if column is excluded
        if column_name in self.excluded_columns:
            logger.debug(f"Skipping excluded column {table_name}.{column_name}")
            return False

        # Check if value is numeric or empty
        if not val_str or self.is_numeric(val_str):
            logger.debug(f"Skipping numeric or empty value '{val_str}' in {table_name}.{column_name}")
            return False

        try:
            emb = self._get_embedding(val_str)
            if emb is None:
                logger.error(f"Failed to generate embedding for value: {val_str}")
                return False
            
            doc_id = self._generate_doc_id(table_name, column_name, val_str)
            
            # Check if document already exists
            try:
                existing = self.collection.get(ids=[doc_id])
                if existing["ids"]:
                    logger.info(f"Document already exists in VDB: {doc_id}")
                    return True
            except Exception:
                pass  # Document doesn't exist, continue with adding
            
            self.collection.add(
                documents=[val_str],
                metadatas=[{"field": column_name, "table": table_name}],
                ids=[doc_id],
                embeddings=[emb]
            )
            logger.info(f"Added to VDB: {doc_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error adding value {val_str} to VDB: {e}")
            return False


    def remove_value_from_vdb(self, table_name: str, column_name: str, value: str) -> bool:
        """Remove a single value from the vector database."""
        try:
            doc_id = self._generate_doc_id(table_name, column_name, value)
            
            # Check if the document exists before trying to delete
            try:
                existing = self.collection.get(ids=[doc_id])
                if existing['ids']:
                    self.collection.delete(ids=[doc_id])
                    logger.info(f"Removed from VDB: {doc_id}")
                    return True
                else:
                    logger.warning(f"Document not found in VDB: {doc_id}")
                    return False
            except Exception as e:
                logger.warning(f"Document not found or error checking existence: {doc_id}, {e}")
                return False
                
        except Exception as e:
            logger.error(f"Error removing value {value} from VDB: {e}")
            return False

    # ---------------- Query helpers (unchanged from original) ----------------
    async def find_closest(self, field: str, text: str, n_results=1) -> list:
        """Query the vector DB for closest values in a specific column (field)."""
        print('finding closest')
        print(text)
        print(field)
        emb = self._get_embedding(text)
        if emb is None:
            return []
        
        result = self.collection.query(
            query_embeddings=[emb],
            n_results=n_results,
            where={"field": field}
        )
        print(result)
        if result["documents"]:
            return result
        return []
    
    def get_db_content(self):
        """Return the content of the ChromaDB collection as JSON-like dict."""
        results = self.collection.get()
        ids = results.get("ids", [])
        documents = results.get("documents", [])
        metadatas = results.get("metadatas", [])

        # Build structured JSON response
        content = []
        for i, doc_id in enumerate(ids):
            entry = {"id": doc_id}
            if i < len(documents) and documents[i]:
                entry["document"] = documents[i]
            if i < len(metadatas) and metadatas[i]:
                entry["metadata"] = metadatas[i]
            content.append(entry)
            return {"collection_content": content}


