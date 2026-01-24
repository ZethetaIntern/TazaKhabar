import logging
import sys
import os
from datetime import datetime, timezone

# Add parent dir to path to import local modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from supabase_client import (
    get_supabase, 
    save_articles, 
    get_article_count, 
    get_recent_articles,
    save_topic_metadata,
    get_topic_metadata
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("test_supabase")

class MockArticle:
    def __init__(self, title, hash, url=None):
        self.title = title
        self.description = "Test description"
        self.full_text = f"{title} {self.description}"
        self.content_hash = hash
        self.url_hash = hash[:8]
        self.url = url
        self.source = "test"
        self.publisher = "test-publisher"
        self.country = "us"
        self.language = "en"
        self.timestamp = datetime.now(timezone.utc).isoformat()
        self.ingestion_time = self.timestamp
        self.entities = ["test", "supabase"]
        self.word_count = 10
        self.quality_score = 1.0

def test_connection():
    logger.info("Testing Supabase connection...")
    try:
        client = get_supabase()
        logger.info("✓ Connection successful")
        return True
    except Exception as e:
        logger.error(f"✗ Connection failed: {e}")
        return False

def test_article_ops():
    logger.info("Testing Article operations...")
    
    # 1. Clear existing (manual test check)
    initial_count = get_article_count()
    logger.info(f"Initial count: {initial_count}")
    
    # 2. Add mock articles
    test_articles = [
        MockArticle("Supabase Test 1", "hash1", "http://example.com/1"),
        MockArticle("Supabase Test 2", "hash2", "http://example.com/2")
    ]
    
    saved = save_articles(test_articles)
    logger.info(f"Saved {saved} articles")
    
    new_count = get_article_count()
    logger.info(f"New count: {new_count}")
    
    # 3. Read back
    recent = get_recent_articles(5)
    logger.info(f"Retrieved {len(recent)} recent articles")
    for a in recent:
        logger.info(f"  - {a.get('title')} ({a.get('content_hash')})")
    
    return saved > 0

def test_topic_ops():
    logger.info("Testing Topic metadata operations...")
    
    metadata = [{
        "topic_id": 999,
        "label": "Test Topic",
        "summary": "This is a test topic",
        "articles_count": 2,
        "power_score": 5.5,
        "emergence_flag": "viral"
    }]
    
    save_topic_metadata(metadata)
    
    all_meta = get_topic_metadata()
    logger.info(f"Retrieved {len(all_meta)} topic metadata records")
    
    found = any(m.get('topic_id') == 999 for m in all_meta)
    if found:
        logger.info("✓ Topic metadata saved and retrieved successfully")
    
    return found

if __name__ == "__main__":
    print("\n" + "="*50)
    print("SUPABASE INTEGRATION TEST")
    print("="*50)
    
    if test_connection():
        test_article_ops()
        test_topic_ops()
    
    print("="*50)
    print("TEST COMPLETE")
    print("="*50)
