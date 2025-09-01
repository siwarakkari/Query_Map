
import json
import time
import threading
import logging
import psycopg2
import psycopg2.extras
import chromadb
from openai import AzureOpenAI
from dotenv import load_dotenv
from typing import Dict, Any, Optional
from app.adapters.outbound.vectordb_adapter  import VectorDBAdapter 
# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

load_dotenv()

# Use environment variables
import os
DB_HOST = os.getenv("DB_HOST", "postgres")
DB_PORT = int(os.getenv("DB_PORT", 5432))
DB_NAME = os.getenv("DB_NAME", "statdb")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "siwarsiwar0000")

class VectorDBListener:
    def __init__(self, persist_dir: str = "./stat_vdb"):
       
        self.vdb_handler=VectorDBAdapter()
        
        # PostgreSQL connections - separate for listening and operations
        self.listener_conn = None
        self.operation_conn = None
        
        # Control flags
        self.running = False
        self.listener_thread = None
        
    def _connect_listener(self):
        """Create a dedicated connection for listening to notifications."""
        try:
            self.listener_conn = psycopg2.connect(
                host=DB_HOST,
                port=DB_PORT,
                dbname=DB_NAME,
                user=DB_USER,
                password=DB_PASSWORD
            )
            self.listener_conn.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_AUTOCOMMIT)
            logger.info("Listener connection established")
            return True
        except Exception as e:
            logger.error(f"Failed to establish listener connection: {e}")
            return False
    
    def _connect_operations(self):
        """Create a dedicated connection for database operations."""
        try:
            self.operation_conn = psycopg2.connect(
                host=DB_HOST,
                port=DB_PORT,
                dbname=DB_NAME,
                user=DB_USER,
                password=DB_PASSWORD
            )
            self.operation_conn.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_AUTOCOMMIT)
            logger.info("Operations connection established")
            return True
        except Exception as e:
            logger.error(f"Failed to establish operations connection: {e}")
            return False

    
    def _process_notification(self, payload: Dict[str, Any]):
        """Process a single notification from PostgreSQL."""
        try:
            operation = payload.get('operation')
            table_name = payload.get('table_name')
            column_name = payload.get('column_name')
            old_value = payload.get('old_value')
            new_value = payload.get('new_value')
            
            logger.info(f"Processing {operation} for {table_name}.{column_name}")
            
            if operation == 'INSERT' and new_value:
                self.vdb_handler.add_value_to_vdb(table_name, column_name, new_value)
                
            elif operation == 'DELETE' and old_value:
                self.vdb_handler.remove_value_from_vdb(table_name, column_name, old_value)
                
            elif operation == 'UPDATE':
                # For updates, we handle them as DELETE old + INSERT new
                # This is already handled in the trigger function
                if old_value:
                    self.vdb_handler.remove_value_from_vdb(table_name, column_name, old_value)
                if new_value:
                    self.vdb_handler.add_value_to_vdb(table_name, column_name, new_value)
                    
        except Exception as e:
            logger.error(f"Error processing notification: {e}")
    
    def _listen_for_notifications(self):
        """Main listening loop for PostgreSQL notifications."""
        logger.info("Starting notification listener...")
        
        try:
            cursor = self.listener_conn.cursor()
            cursor.execute("LISTEN vector_db_update;")
            logger.info("Listening for 'vector_db_update' notifications...")
            
            while self.running:
                if self.listener_conn.poll() is None:
                    time.sleep(0.1)  # Small delay to prevent busy waiting
                    continue
                
                while self.listener_conn.notifies:
                    notify = self.listener_conn.notifies.pop(0)
                    try:
                        payload = json.loads(notify.payload)
                        logger.info(f"Received notification: {payload}")
                        self._process_notification(payload)
                    except json.JSONDecodeError as e:
                        logger.error(f"Failed to parse notification payload: {notify.payload}, error: {e}")
                    except Exception as e:
                        logger.error(f"Error processing notification: {e}")
                        
        except Exception as e:
            logger.error(f"Error in notification listener: {e}")
        finally:
            if self.listener_conn:
                cursor = self.listener_conn.cursor()
                cursor.execute("UNLISTEN vector_db_update;")
                logger.info("Stopped listening for notifications")
    
    def start(self):
        """Start the listener service."""
        if self.running:
            logger.warning("Listener is already running")
            return
        
        # Establish connections
        if not self._connect_listener():
            logger.error("Failed to establish listener connection")
            return
            
        if not self._connect_operations():
            logger.error("Failed to establish operations connection")
            return
        
        self.running = True
        
        # Start listener thread
        self.listener_thread = threading.Thread(target=self._listen_for_notifications)
        self.listener_thread.daemon = True
        self.listener_thread.start()
        
        logger.info("Vector DB Listener service started successfully")
    
    def stop(self):
        """Stop the listener service."""
        if not self.running:
            logger.warning("Listener is not running")
            return
        
        self.running = False
        
        # Wait for listener thread to finish
        if self.listener_thread:
            self.listener_thread.join(timeout=5)
        
        # Close connections
        if self.listener_conn:
            self.listener_conn.close()
            self.listener_conn = None
            
        if self.operation_conn:
            self.operation_conn.close()
            self.operation_conn = None
        
        logger.info("Vector DB Listener service stopped")
    
    def is_running(self):
        """Check if the listener service is running."""
        return self.running

def main():
    """Main function to run the listener service."""
    listener = VectorDBListener()
    
    try:
        listener.start()
        
        # Keep the main thread alive
        while True:
            if not listener.is_running():
                logger.error("Listener service stopped unexpectedly")
                break
            time.sleep(1)
            
    except KeyboardInterrupt:
        logger.info("Received interrupt signal, stopping...")
    except Exception as e:
        logger.error(f"Unexpected error in main: {e}")
    finally:
        listener.stop()

if __name__ == "__main__":
    main()

