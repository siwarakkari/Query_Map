import os
import time
import logging
from typing import List, Dict, Any, Optional

import psycopg2
import psycopg2.extras
from psycopg2 import OperationalError, sql
import chromadb
from openai import AzureOpenAI
from dotenv import load_dotenv

# Configure logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

load_dotenv()

# Use environment variables

DB_HOST = os.getenv("DB_HOST", "postgres")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "statdb")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "siwarsiwar0000")
DB_SCHEMA = os.getenv("DB_SCHEMA", "public")

AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION")
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME")

TEXT_TYPES = ("text", "character varying", "character", "varchar", "char")


class VectorDBAdapter:


    def __init__(self, persist_dir: str = "./stat_vdb", schema: str = DB_SCHEMA):
        self.schema = schema
        # Chroma client


        self.client = chromadb.PersistentClient(path=persist_dir)
        self.collection = self.client.get_or_create_collection("unique_values")

        self.excluded_columns = ["SHOP_AREA", "ISIC_DESC"]
        # Manually define tables (schema, table) pairs

        self.tables: List[str] = ["commercial_license"]

        self.pg_conn = self._connect_with_retry()
        self.pg_conn.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_AUTOCOMMIT)

        # ---------- Client Azure OpenAI ----------
        self.openai = AzureOpenAI(
            api_key=AZURE_OPENAI_API_KEY,
            api_version=AZURE_OPENAI_API_VERSION,
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
        )

        # Postgres connection
    def _connect_with_retry(self, max_attempts: int = 5, delay: int = 5):
        attempts = 0
        while attempts < max_attempts:
            try:
                conn = psycopg2.connect(
                    host=DB_HOST,
                    port=DB_PORT,
                    dbname=DB_NAME,
                    user=DB_USER,
                    password=DB_PASSWORD,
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

    # ---------------- Helper functions ----------------
    def is_numeric(self, value: str) -> bool:
        """Check if a string value represents a number (int or float)."""

        try:
            float(value)
            return True
        except (ValueError, TypeError):
            return False

    # ---------------- return columns ----------------

    async def get_columns(self, table_name: str) -> List[str]:
        """
        Méthode async pour matcher l'appel `await` dans les agents.
        """
        cols = self.fetch_table_columns(table_name)
        out = [
            c["column_name"]
            for c in cols
            if c.get("data_type") in TEXT_TYPES and c.get("column_name") not in self.excluded_columns
        ]
        logger.debug("Text columns for %s.%s => %s", self.schema, table_name, out)
        return out
    
    # ---------------- Postgres helpers ----------------

    def fetch_table_columns(self, table: str) -> List[Dict[str, Any]]:
    
        cur = self.pg_conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        cur.execute(
            """
            SELECT column_name, data_type, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position;
            """,
            (self.schema, table),
        )
        rows = cur.fetchall()
        return [dict(r) for r in rows]



    def fetch_column_values(self, table: str, column_name: str) -> List[Any]:
        """
        Récupère les valeurs DISTINCT d'une colonne non nulle, avec quoting sûr.
        """
        cur = self.pg_conn.cursor()
        try:
            query = sql.SQL(
                "SELECT DISTINCT {col} FROM {tbl} WHERE {col} IS NOT NULL;"
            ).format(
                col=sql.Identifier(column_name),
                tbl=sql.Identifier(table),
            )
            cur.execute(query)
            return [row[0] for row in cur.fetchall()]
        except Exception as e:
            logger.error("Error fetching values for %s.%s: %s", table, column_name, e)
            return []
    # ---------------- OpenAI embedding ----------------

    def _get_embedding(self, text: str) -> Optional[List[float]]:
        if not text:
            return None
        try:
            resp = self.openai.embeddings.create(
                model=AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME,  # le NOM DU DEPLOYMENT Azure
                input=[text],
            )
            return resp.data[0].embedding
        except Exception as e:
            logger.error("Failed to generate embedding for text '%s': %s", text, e)
            return None
    # ---------------- Document ID generation ----------------

    def _generate_doc_id(self, table: str, column_name: str, value: str) -> str:
        """Generate a unique document ID for ChromaDB."""

        safe_value = str(value).replace(" ", "_").replace("/", "_").replace("\\", "_")
        return f"{table}.{column_name}_{safe_value}"

    def build(self):
        """Initial load: process manually defined tables, fetch text columns, embed non-numeric unique values, and store in Chroma."""

        for table in self.tables:
            logger.info("Starting to build table: %s", table)
            cols = self.fetch_table_columns(table)
            for col in cols:
                column_name = col["column_name"]
                # Process only text columns, skip excluded

                if col["data_type"] in TEXT_TYPES and column_name not in self.excluded_columns:
                    values = self.fetch_column_values(table, column_name)
                    for v in values:
                        self.add_value_to_vdb(table, column_name, str(v))

    def add_value_to_vdb(self, table_name: str, column_name: str, value: str) -> bool:
        
        """Add a single value to the vector database, with checks for exclusion and numeric values."""
        
        val_str = str(value).strip()

        # Check if column is excluded

        if column_name in self.excluded_columns:
            logger.debug("Skipping excluded column %s.%s", table_name, column_name)
            return False
        # Check if value is numeric or empty

        if not val_str or self.is_numeric(val_str):
            logger.debug("Skipping numeric/empty value '%s' in %s.%s", val_str, table_name, column_name)
            return False

        try:
            emb = self._get_embedding(val_str)
            if emb is None:
                logger.error("Failed to generate embedding for value: %s", val_str)
                return False

            doc_id = self._generate_doc_id(table_name, column_name, val_str)
            # Check if document already exists

            try:
                existing = self.collection.get(ids=[doc_id])
                if existing and existing.get("ids"):
                    logger.info("Document already exists in VDB: %s", doc_id)
                    return True
            except Exception:
                pass   # Document doesn't exist, continue with adding

            self.collection.add(
                documents=[val_str],
                metadatas=[{"field": column_name, "table": table_name}],
                ids=[doc_id],
                embeddings=[emb],
            )
            logger.info("Added to VDB: %s", doc_id)
            return True

        except Exception as e:
            logger.error("Error adding value %s to VDB: %s", val_str, e)
            return False

    def remove_value_from_vdb(self, table_name: str, column_name: str, value: str) -> bool:
        """Remove a single value from the vector database."""

        try:
            doc_id = self._generate_doc_id(table_name, column_name, value)
            # Check if the document exists before trying to delete
            try:
                existing = self.collection.get(ids=[doc_id])
                if existing and existing.get("ids"):
                    self.collection.delete(ids=[doc_id])
                    logger.info("Removed from VDB: %s", doc_id)
                    return True
                else:
                    logger.warning("Document not found in VDB: %s", doc_id)
                    return False
            except Exception as e:
                logger.warning("Document not found or error checking existence: %s (%s)", doc_id, e)
                return False
        except Exception as e:
            logger.error("Error removing value %s from VDB: %s", value, e)
            return False
    # ---------------- Query helpers (unchanged from original) ----------------

    async def find_closest(self, field: str, text: str, n_results: int = 1) -> list:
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
            where={"field": field},
        )
        if result and result.get("documents"):
            return result
        return []

    def get_db_content(self) -> Dict[str, Any]:
        """Return the content of the ChromaDB collection as JSON-like dict."""

        results = self.collection.get()
        ids = results.get("ids", [])
        documents = results.get("documents", [])
        metadatas = results.get("metadatas", [])
        
        # Build structured JSON response
        content = []
        for i, doc_id in enumerate(ids):
            entry: Dict[str, Any] = {"id": doc_id}
            if i < len(documents) and documents[i] is not None:
                entry["document"] = documents[i]
            if i < len(metadatas) and metadatas[i] is not None:
                entry["metadata"] = metadatas[i]
            content.append(entry)

        return {"collection_content": content}


vector_db_adapter = VectorDBAdapter()
