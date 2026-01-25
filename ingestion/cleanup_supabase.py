from supabase_client import delete_all_articles, clear_topic_metadata, get_supabase
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("cleanup")

def cleanup():
    logger.info("Starting Supabase cleanup...")
    
    # 1. Clear articles
    try:
        deleted_articles = delete_all_articles()
        logger.info(f"✓ Deleted {deleted_articles} articles")
    except Exception as e:
        logger.error(f"Failed to delete articles: {e}")
        
    # 2. Clear topic metadata
    try:
        deleted_metadata = clear_topic_metadata()
        logger.info(f"✓ Cleared {deleted_metadata} topic metadata records")
    except Exception as e:
        logger.error(f"Failed to clear metadata: {e}")
        
    # 3. Clear emerging news
    try:
        supabase = get_supabase()
        res = supabase.table("emerging_news").delete().neq("content_hash", "none").execute()
        count = len(res.data) if res.data else 0
        logger.info(f"✓ Cleared {count} emerging news records")
    except Exception as e:
        logger.error(f"Failed to clear emerging news: {e}")

    logger.info("Cleanup complete!")

if __name__ == "__main__":
    cleanup()
