import os
import logging
from typing import List, Dict, Any
from datetime import datetime, timezone
import time
from supabase import create_client, Client
from dotenv import load_dotenv

# Load env vars
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

# Table names
ARTICLES_TABLE = "news_articles"
TOPICS_TABLE = "topic_metadata"
EMERGING_TABLE = "emerging_news"

_client = None
_column_cache = {}
logger = logging.getLogger(__name__)

def get_table_columns(table_name: str) -> List[str]:
    """Retrieve column names for a table to prevent invalid inserts"""
    global _column_cache
    if table_name in _column_cache:
        return _column_cache[table_name]
    
    try:
        supabase = get_supabase()
        # Fetch 1 row to inspect columns
        res = supabase.table(table_name).select("*").limit(1).execute()
        if res.data:
            cols = list(res.data[0].keys())
            _column_cache[table_name] = cols
            return cols
    except Exception as e:
        logger.warning(f"Could not auto-detect columns for {table_name}: {e}")
    
    return []

def filter_payload(payload: Dict[str, Any], table_name: str) -> Dict[str, Any]:
    """Remove keys from dict that don't exist in the DB table"""
    valid_cols = get_table_columns(table_name)
    if not valid_cols:
        return payload # Fallback to original if detection failed
    
    return {k: v for k, v in payload.items() if k in valid_cols}

def get_supabase() -> Client:
    """Initialize or return the Supabase client"""
    global _client
    if _client is None:
        if not SUPABASE_URL or not SUPABASE_KEY:
            raise ValueError("SUPABASE_URL or SUPABASE_KEY not set in environment")
        _client = create_client(SUPABASE_URL, SUPABASE_KEY)
        logger.info("Supabase client initialized")
    return _client

def save_articles(articles: List) -> int:
    """
    Save list of Article objects to Supabase.
    Uses bulk upsert based on content_hash primary key.
    """
    if not articles:
        return 0
    
    supabase = get_supabase()
    data_to_upsert = []
    
    for a in articles:
        # Convert Article object to dict compatible with Supabase schema
        data = {
            "content_hash": a.content_hash,
            "url_hash": a.url_hash,
            "title": a.title,
            "description": a.description,
            "text": a.full_text,
            "url": a.url,
            "source": a.source,
            "source_type": getattr(a, 'source_type', 'institutional'),
            "publisher": a.publisher,
            "country": a.country,
            "language": a.language,
            "timestamp": a.timestamp,
            "ingestion_time": a.ingestion_time,
            "entities": a.entities if isinstance(a.entities, list) else [],
            "word_count": a.word_count,
            "quality_score": a.quality_score,
            "upvotes": getattr(a, 'upvotes', 0),
            "num_comments": getattr(a, 'num_comments', 0),
            "author": getattr(a, 'author', ''),
            "parent_id": getattr(a, 'parent_id', None),
            "is_embedded": False
        }
        data_to_upsert.append(data)
    
    try:
        # Filter each record to match actual DB columns
        safe_data = [filter_payload(d, ARTICLES_TABLE) for d in data_to_upsert]
        
        # Bulk upsert in chunks to avoid timeouts
        chunk_size = 100
        total_saved = 0
        for i in range(0, len(safe_data), chunk_size):
            chunk = safe_data[i:i+chunk_size]
            response = supabase.table(ARTICLES_TABLE).upsert(chunk).execute()
            total_saved += len(response.data) if response.data else 0
            
        logger.info(f"Successfully upserted {total_saved} articles to Supabase")
        return total_saved
    except Exception as e:
        logger.error(f"Failed to save articles to Supabase: {e}")
        return 0

def get_article_count() -> int:
    """Get total article count via RPC or direct count"""
    try:
        supabase = get_supabase()
        response = supabase.table(ARTICLES_TABLE).select("*", count="exact").limit(1).execute()
        return response.count if response.count is not None else 0
    except Exception as e:
        logger.error(f"Failed to get article count: {e}")
        return 0

def get_recent_articles(limit: int = 10) -> List[Dict[str, Any]]:
    """Fetch most recent articles"""
    try:
        supabase = get_supabase()
        response = supabase.table(ARTICLES_TABLE)\
            .select("*")\
            .order("timestamp", desc=True)\
            .limit(limit)\
            .execute()
        return response.data if response.data else []
    except Exception as e:
        logger.error(f"Failed to fetch recent articles: {e}")
        return []

def get_unembedded_articles(limit: int = 100) -> List[Dict[str, Any]]:
    """Fetch articles that haven't been embedded yet"""
    try:
        supabase = get_supabase()
        response = supabase.table(ARTICLES_TABLE)\
            .select("*")\
            .eq("is_embedded", False)\
            .limit(limit)\
            .execute()
        return response.data if response.data else []
    except Exception as e:
        logger.error(f"Failed to fetch unembedded articles: {e}")
        return []

def update_article_topics(article_ids: List[str], topic_ids: List[int], 
                         confidences: List[float], embeddings: List[List[float]],
                         topic_labels: Dict[int, str] = None):
    """
    Batch update articles with their discovered topics, embeddings, AND labels.
    Uses bulk upsert for extreme efficiency.
    """
    if not article_ids:
        return 0
        
    supabase = get_supabase()
    updates = []
    
    for aid, tid, conf, emb in zip(article_ids, topic_ids, confidences, embeddings):
        label = topic_labels.get(tid, f"Topic {tid}") if topic_labels else None
        
        updates.append({
            "content_hash": aid,
            "topic": int(tid),
            "topic_confidence": float(conf),
            "embedding": emb,
            "is_embedded": True
        })
    
    # Filter each update to match actual DB columns
    safe_updates = [filter_payload(d, ARTICLES_TABLE) for d in updates]
        
    try:
        # Bulk upsert in chunks to avoid timeouts
        chunk_size = 100
        total_updated = 0
        for i in range(0, len(safe_updates), chunk_size):
            chunk = safe_updates[i:i+chunk_size]
            response = supabase.table(ARTICLES_TABLE).upsert(chunk).execute()
            total_updated += len(response.data) if response.data else 0
            
        logger.info(f"Successfully updated {total_updated} articles with topic data via chunked upsert")
        return total_updated
    except Exception as e:
        logger.error(f"Failed to bulk update article topics: {e}")
        return 0

def save_topic_metadata(metadata_list: List[Dict[str, Any]]):
    """Save/update topic summary metadata"""
    if not metadata_list:
        return
    
    supabase = get_supabase()
    try:
        supabase.table(TOPICS_TABLE).upsert(metadata_list).execute()
        logger.info(f"Saved metadata for {len(metadata_list)} topics")
    except Exception as e:
        logger.error(f"Failed to save topic metadata: {e}")

def clear_topic_metadata():
    """
    NUCLEAR OPTION: Clear all records from the topic_metadata table.
    Iterates to ensure everything is really gone.
    """
    supabase = get_supabase()
    total_deleted = 0
    
    # 1. Try bulk delete first
    try:
        response = supabase.table(TOPICS_TABLE).delete().neq("topic_id", -99999).execute()
        count = len(response.data) if response.data else 0
        if count > 0:
            logger.info(f"Initial bulk clear deleted {count} topics")
            total_deleted += count
    except Exception as e:
        logger.warning(f"Bulk delete failed (possibly RLS), falling back to iterative: {e}")

    # 2. Check if anything remains and delete iteratively
    # This handles edge cases where RLS might block "delete all" but allow specific deletes
    try:
        remaining = get_topic_metadata()
        if remaining:
            logger.warning(f"Found {len(remaining)} stubborn topics. Engaging nuclear deletion...")
            ids = [r['topic_id'] for r in remaining]
            
            # Delete in chunks
            chunk_size = 20
            for i in range(0, len(ids), chunk_size):
                chunk = ids[i:i+chunk_size]
                try:
                    supabase.table(TOPICS_TABLE).delete().in_("topic_id", chunk).execute()
                    total_deleted += len(chunk)
                    logger.info(f"Iteratively deleted {len(chunk)} topics...")
                except Exception as e:
                    logger.error(f"Failed to delete chunk {chunk}: {e}")
            
    except Exception as e:
        logger.error(f"Nuclear deletion failed: {e}")
    
    if total_deleted > 0:
        logger.info(f"✅ NUCLEAR CLEAR: Removed {total_deleted} total topic records")
    return total_deleted

def get_topic_metadata() -> List[Dict[str, Any]]:
    """
    Fetch ALL topic metadata (no limits).
    """
    try:
        supabase = get_supabase()
        response = supabase.table(TOPICS_TABLE)\
            .select("*")\
            .order("power_score", desc=True)\
            .execute()
        
        metadata = response.data if response.data else []
        # No excessive logging
        return metadata
        
    except Exception as e:
        logger.error(f"Failed to fetch topic metadata: {e}")
        return []

def save_emerging_articles(metadata_list: List[Dict[str, Any]]):
    """
    Save/update emerging news high-signal isolated articles.
    PROPERLY CLEARS ALL OLD DATA FIRST.
    """
    if not metadata_list:
        logger.warning("No emerging articles to save")
        return
    
    supabase = get_supabase()
    
    # 1. NUCLEAR CLEAR EMERGING NEWS
    try:
        # Retrieve IDs first to ensure we can delete them
        existing = supabase.table(EMERGING_TABLE).select("content_hash").execute()
        if existing.data:
            hashes = [x['content_hash'] for x in existing.data]
            # Delete in batches
            batch_size = 50
            for i in range(0, len(hashes), batch_size):
                batch = hashes[i:i+batch_size]
                supabase.table(EMERGING_TABLE).delete().in_("content_hash", batch).execute()
            logger.info(f"✅ Cleared {len(hashes)} old emerging articles via ID match")
        else:
            # Fallback for empty/fast check
            pass
            
    except Exception as delete_error:
        logger.warning(f"Could not clear old emerging articles: {delete_error}")
    
    # 2. Upsert new batch
    try:
        response = supabase.table(EMERGING_TABLE).upsert(metadata_list).execute()
        saved_count = len(response.data) if response.data else 0
        logger.info(f"✓ Saved {saved_count} high-signal articles to emerging_news table")
    except Exception as e:
        logger.error(f"Failed to save emerging news: {e}")
        raise

def get_emerging_news() -> List[Dict[str, Any]]:
    """
    Fetch ALL articles from emerging_news table (no limits).
    """
    try:
        supabase = get_supabase()
        response = supabase.table(EMERGING_TABLE)\
            .select("*")\
            .order("power_score", desc=True)\
            .execute()
        
        articles = response.data if response.data else []
        return articles
        
    except Exception as e:
        logger.error(f"Failed to fetch emerging news: {e}")
        return []

def delete_all_articles() -> int:
    """
    DANGEROUS: Wipe the entire articles table.
    Uses iterative deletion to bypass potential RLS/Timeouts.
    """
    supabase = get_supabase()
    total_deleted = 0
    
    try:
        # 1. Try fast delete
        response = supabase.table(ARTICLES_TABLE).delete().neq("content_hash", "impossible_val").execute()
        count = len(response.data) if response.data else 0
        if count > 0:
            logger.warning(f"Fast delete removed {count} articles")
            return count
    except Exception:
        pass
        
    # 2. Slow iterative delete if fast delete failed/missed things
    try:
        # Create a loop to delete in batches until empty
        while True:
            # Get a batch of IDs
            res = supabase.table(ARTICLES_TABLE).select("content_hash").limit(100).execute()
            if not res.data:
                break
                
            ids = [x['content_hash'] for x in res.data]
            
            # Delete them
            del_res = supabase.table(ARTICLES_TABLE).delete().in_("content_hash", ids).execute()
            deleted = len(del_res.data) if del_res.data else 0
            total_deleted += deleted
            logger.info(f"Iteratively deleted {deleted} articles...")
            
            if deleted == 0:
                break
                
    except Exception as e:
        logger.error(f"Failed during iterative delete: {e}")
        
    logger.warning(f"Deleted total {total_deleted} articles from Supabase")
    return total_deleted