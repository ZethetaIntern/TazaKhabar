"""
Standalone Verification Script for Reddit Fetching
"""
import logging
import sys
import os

# Add parent directory to path to import ingestion modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingestion.collect_news import RedditFetcher, RateLimiter, Config

def test_reddit_fetch():
    # Setup minimal logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    logger = logging.getLogger("test_reddit")
    
    # Initialize components
    rate_limiter = RateLimiter(initial_delay=0.1)
    
    # Test subreddits
    test_subs = ['Silverbugs', 'WallStreetSilver']
    fetcher = RedditFetcher(
        subreddits=test_subs,
        post_limit=5,
        logger=logger,
        rate_limiter=rate_limiter
    )
    
    print("\n" + "="*50)
    print("STARTING REDDIT FETCH VERIFICATION")
    print("="*50)
    
    articles = fetcher.fetch()
    
    print("\n" + "="*50)
    print(f"FETCHED {len(articles)} ARTICLES")
    print("="*50)
    
    for i, art in enumerate(articles):
        print(f"\n[{i+1}] {art.title[:70]}...")
        print(f"    Source: {art.publisher}")
        print(f"    Type: {art.source_type}")
        print(f"    Upvotes: {art.upvotes}")
        print(f"    Comments: {art.num_comments}")
        print(f"    Timestamp: {art.timestamp}")
        print("-" * 30)

if __name__ == "__main__":
    test_reddit_fetch()
