from supabase_client import get_supabase
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def clean_noisy_emerging_titles():
    supabase = get_supabase()
    try:
        # Search for records with boilerplate titles
        # We'll fetch them and then update them with a snippet of the 'text' from news_articles or just delete if they are noise
        # Actually, let's just delete the boilerplate ones so the next run replaces them with clean ones
        res = supabase.table("emerging_news").select("id, title").ilike("title", "Comment on %").execute()
        
        if res.data:
            ids = [x['id'] for x in res.data]
            logger.info(f"Found {len(ids)} noisy records in emerging_news. Cleaning...")
            
            # Batch delete
            for i in range(0, len(ids), 100):
                batch = ids[i:i+100]
                supabase.table("emerging_news").delete().in_("id", batch).execute()
            
            logger.info("✅ Successfully removed noisy boilerplate entries.")
        else:
            logger.info("No boilerplate titles found in emerging_news.")
            
    except Exception as e:
        logger.error(f"Failed to clean emerging_news: {e}")

if __name__ == "__main__":
    clean_noisy_emerging_titles()
