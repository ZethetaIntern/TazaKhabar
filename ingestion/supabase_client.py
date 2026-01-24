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

_client = None
logger = logging.getLogger(__name__)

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
            "is_embedded": False
        }
        data_to_upsert.append(data)
    
    try:
        # Bulk upsert using content_hash as the unique constraint
        # On conflict (content_hash), it updates the fields (effectively merge=True)
        response = supabase.table(ARTICLES_TABLE).upsert(data_to_upsert).execute()
        count = len(response.data) if response.data else 0
        logger.info(f"Successfully upserted {count} articles to Supabase")
        return count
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
                         confidences: List[float], embeddings: List[List[float]]):
    """
    Batch update articles with their discovered topics and embeddings.
    Uses bulk upsert for extreme efficiency.
    """
    if not article_ids:
        return 0
        
    supabase = get_supabase()
    updates = []
    
    for aid, tid, conf, emb in zip(article_ids, topic_ids, confidences, embeddings):
        updates.append({
            "content_hash": aid,
            "topic": int(tid),
            "topic_confidence": float(conf),
            "embedding": emb,
            "is_embedded": True
        })
        
    try:
        # Upsert with content_hash will update existing fields for matching records
        response = supabase.table(ARTICLES_TABLE).upsert(updates).execute()
        count = len(response.data) if response.data else 0
        logger.info(f"Successfully updated {count} articles with topic data via bulk upsert")
        return count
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

def get_topic_metadata() -> List[Dict[str, Any]]:
    """Fetch all topic metadata"""
    try:
        supabase = get_supabase()
        response = supabase.table(TOPICS_TABLE).select("*").execute()
        return response.data if response.data else []
    except Exception as e:
        logger.error(f"Failed to fetch topic metadata: {e}")
        return []

def delete_all_articles() -> int:
    """DANGEROUS: Wipe the entire articles table"""
    try:
        supabase = get_supabase()
        # Direct delete with no filter might be blocked depending on config
        # We'll use a filter that matches everything
        response = supabase.table(ARTICLES_TABLE).delete().neq("content_hash", "").execute()
        count = len(response.data) if response.data else 0
        logger.warning(f"Deleted {count} articles from Supabase")
        return count
    except Exception as e:
        logger.error(f"Failed to delete all articles: {e}")
        return 0
