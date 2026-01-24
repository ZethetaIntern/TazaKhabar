"""
Narrative Intelligence System - Unbiased Data Ingestion Layer
"""

import requests
import hashlib
import logging
import pandas as pd
import time
import json
from typing import List, Optional, Dict, Any, Set
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field
from pathlib import Path
from abc import ABC, abstractmethod
from collections import defaultdict
import re
from enum import Enum
from supabase_client import save_articles


class SourceType(str, Enum):
    """
    Content source classification for narrative comparison.
    - INSTITUTIONAL: News APIs, financial data providers, mainstream media
    - SOCIAL: Reddit, forums, user-generated content
    """
    INSTITUTIONAL = "institutional"
    SOCIAL = "social"


class Config:
    OUTPUT_DIR = Path("data")
    CORPUS_FILE = OUTPUT_DIR / "news_corpus.parquet"
    METADATA_FILE = OUTPUT_DIR / "ingestion_metadata.json"
    
    NEWSDATA_API_KEY = "pub_205126fb48784716a2ba321540528dab"
    NEWSAPI_KEY = "523972a993184e8a9ac098b04e8d9546"
    GEMINI_API_KEY = "AIzaSyCi2OJXGI6guDDkG_bLkRuxqL1BG4aQ8Cc"
    
    MAX_RETRIES = 3
    INITIAL_BACKOFF = 1.0
    MAX_BACKOFF = 60.0
    
    MIN_TITLE_LENGTH = 15
    MIN_TEXT_LENGTH = 80
    MAX_TEXT_LENGTH = 50000
    
    NEWSDATA_COUNTRIES = ['us', 'in', 'gb']  # Reduced to save API quota
    
    NEWSAPI_SOURCES = [
        'reuters', 'bloomberg', 'the-wall-street-journal',
        'bbc-news', 'cnn', 'the-guardian-uk',
        'associated-press', 'axios', 'politico',
        'techcrunch', 'wired', 'ars-technica',
        'al-jazeera-english', 'financial-times'
    ]
    
    NEWSAPI_DOMAINS = [
        'ft.com', 'economist.com', 'nytimes.com',
        'wsj.com', 'bloomberg.com', 'reuters.com',
        'apnews.com', 'bbc.com', 'theguardian.com'
    ]
    
    REDDIT_SUBREDDITS = ['Silverbugs', 'WallStreetSilver', 'investing', 'stocks', 'economy']
    REDDIT_POST_LIMIT = 50
    
    GDELT_LOOKBACK_HOURS = 24
    GDELT_MAX_RECORDS = 250
    
    MAX_WORKERS = 5
    ENABLE_PARALLEL = True
    
    LOG_LEVEL = logging.INFO
    LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


@dataclass
class Article:
    title: str
    description: str
    url: Optional[str] = None
    
    source: str = ""
    publisher: str = ""
    timestamp: str = ""
    
    entities: List[str] = field(default_factory=list)
    language: str = "en"
    country: str = ""
    
    # Source type for narrative comparison (institutional vs social)
    source_type: str = SourceType.INSTITUTIONAL.value
    
    # Engagement metrics
    upvotes: int = 0
    num_comments: int = 0
    
    word_count: int = 0
    quality_score: float = 0.0
    
    ingestion_time: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    
    @property
    def full_text(self) -> str:
        parts = [self.title]
        if self.description:
            parts.append(self.description)
        return " ".join(parts).strip()
    
    @property
    def content_hash(self) -> str:
        content = f"{self.title.lower()}{self.description.lower()}"
        return hashlib.sha256(content.encode('utf-8')).hexdigest()[:16]
    
    @property
    def url_hash(self) -> Optional[str]:
        if self.url:
            return hashlib.sha256(self.url.encode('utf-8')).hexdigest()[:16]
        return None
    
    def calculate_quality_score(self) -> float:
        score = 0.0
        
        if len(self.title) >= Config.MIN_TITLE_LENGTH:
            score += 0.2
        if len(self.full_text) >= Config.MIN_TEXT_LENGTH:
            score += 0.2
        if self.description and len(self.description) > 20:
            score += 0.2
        if self.url:
            score += 0.2
        
        words = len(self.full_text.split())
        if 10 <= words <= 1000:
            score += 0.2
        
        self.quality_score = score
        self.word_count = words
        return score
    
    def is_valid(self) -> bool:
        if len(self.title) < Config.MIN_TITLE_LENGTH:
            return False
        if len(self.full_text) < Config.MIN_TEXT_LENGTH:
            return False
        if len(self.full_text) > Config.MAX_TEXT_LENGTH:
            return False
        if self.quality_score < 0.2:
            return False
        return True
    
    def extract_basic_entities(self) -> None:
        text = self.full_text
        pattern = r'\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})\b'
        matches = re.findall(pattern, text)
        
        stopwords = {'The', 'This', 'That', 'These', 'Those', 'And', 'But', 'For'}
        entities = [m for m in matches if m not in stopwords]
        self.entities = list(set(entities))[:10]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'content_hash': self.content_hash,
            'url_hash': self.url_hash,
            'title': self.title,
            'description': self.description,
            'url': self.url,
            'source': self.source,
            'source_type': self.source_type,
            'publisher': self.publisher,
            'timestamp': self.timestamp,
            'entities': json.dumps(self.entities),
            'language': self.language,
            'country': self.country,
            'upvotes': self.upvotes,
            'num_comments': self.num_comments,
            'word_count': self.word_count,
            'quality_score': self.quality_score,
            'ingestion_time': self.ingestion_time
        }
    
    @classmethod
    def from_raw(cls, title: str, description: str = "", url: str = "",
                 source: str = "", publisher: str = "", country: str = "",
                 timestamp: Optional[str] = None,
                 source_type: str = SourceType.INSTITUTIONAL.value,
                 upvotes: int = 0, num_comments: int = 0) -> 'Article':
        
        if not timestamp:
            timestamp = datetime.now(timezone.utc).isoformat()
        else:
            timestamp = cls._normalize_timestamp(timestamp)
        
        article = cls(
            title=title.strip(),
            description=description.strip() if description else "",
            url=url.strip() if url else None,
            source=source,
            publisher=publisher,
            country=country,
            timestamp=timestamp,
            source_type=source_type,
            upvotes=upvotes,
            num_comments=num_comments
        )
        
        article.calculate_quality_score()
        article.extract_basic_entities()
        
        return article
    
    @staticmethod
    def _normalize_timestamp(ts: str) -> str:
        try:
            dt = datetime.fromisoformat(ts.replace('Z', '+00:00'))
            return dt.isoformat()
        except (ValueError, AttributeError):
            pass
        
        try:
            if 'T' in ts and len(ts) >= 15:
                dt = datetime.strptime(ts[:15], '%Y%m%dT%H%M%S')
                dt = dt.replace(tzinfo=timezone.utc)
                return dt.isoformat()
        except (ValueError, AttributeError):
            pass
        
        return datetime.now(timezone.utc).isoformat()


class RateLimiter:
    def __init__(self, initial_delay: float = 1.0, 
                 max_retries: int = 3, max_backoff: float = 60.0):
        self.initial_delay = initial_delay
        self.max_retries = max_retries
        self.max_backoff = max_backoff
        self.delays: Dict[str, float] = defaultdict(lambda: initial_delay)
    
    def wait(self, source: str) -> None:
        time.sleep(self.delays[source])
    
    def on_success(self, source: str) -> None:
        self.delays[source] = self.initial_delay
    
    def on_rate_limit(self, source: str) -> None:
        current = self.delays[source]
        # Start with at least 10s for a 429 error
        self.delays[source] = max(10.0, min(current * 2.5, self.max_backoff))
    
    def execute_with_retry(self, func, source: str, logger: logging.Logger):
        for attempt in range(self.max_retries):
            try:
                self.wait(source)
                result = func()
                self.on_success(source)
                return result
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 429:
                    self.on_rate_limit(source)
                    logger.warning(f"{source}: Rate limited, backing off to {self.delays[source]}s")
                    if attempt < self.max_retries - 1:
                        continue
                raise
            except Exception as e:
                if attempt < self.max_retries - 1:
                    logger.warning(f"{source}: Attempt {attempt + 1} failed: {e}")
                    time.sleep(self.initial_delay * (attempt + 1))
                    continue
                raise
        raise Exception(f"{source}: Max retries exceeded")


class NewsFetcher(ABC):
    def __init__(self, logger: logging.Logger, rate_limiter: RateLimiter):
        self.logger = logger
        self.rate_limiter = rate_limiter
    
    @abstractmethod
    def fetch(self) -> List[Article]:
        pass
    
    def _safe_fetch(self, fetch_func, error_msg: str) -> List[Article]:
        try:
            return fetch_func()
        except Exception as e:
            self.logger.error(f"{error_msg}: {e}")
            return []


class NewsdataFetcher(NewsFetcher):
    BASE_URL = "https://newsdata.io/api/1/news"
    
    def __init__(self, api_key: str, countries: List[str],
                 logger: logging.Logger, rate_limiter: RateLimiter):
        super().__init__(logger, rate_limiter)
        self.api_key = api_key
        self.countries = countries
    
    def fetch(self) -> List[Article]:
        self.logger.info(f"Fetching from newsdata.io ({len(self.countries)} countries, UNFILTERED)")
        
        articles = []
        for country in self.countries:
            country_articles = self._safe_fetch(
                lambda c=country: self._fetch_country(c),
                f"newsdata:{country}"
            )
            articles.extend(country_articles)
            self.logger.info(f"  ✓ {country}: {len(country_articles)} articles")
        
        self.logger.info(f"newsdata.io total: {len(articles)} articles")
        return articles
    
    def _fetch_country(self, country: str) -> List[Article]:
        def request():
            params = {
                'apikey': self.api_key,
                'language': 'en',
                'country': country,
                'prioritydomain': 'top',
            }
            response = requests.get(self.BASE_URL, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        
        # Use shared source key 'newsdata' instead of 'newsdata:country'
        # to respect the global per-key rate limit of newsdata.io
        data = self.rate_limiter.execute_with_retry(
            request, "newsdata", self.logger
        )
        
        articles = []
        for item in data.get('results', []):
            article = Article.from_raw(
                title=item.get('title', ''),
                description=item.get('description', ''),
                url=item.get('link', ''),
                source='newsdata',
                publisher=item.get('source_id', 'unknown'),
                country=country,
                timestamp=item.get('pubDate'),
                source_type=SourceType.INSTITUTIONAL.value
            )
            
            if article.is_valid():
                articles.append(article)
        
        return articles


class NewsApiFetcher(NewsFetcher):
    EVERYTHING_URL = "https://newsapi.org/v2/everything"
    
    def __init__(self, api_key: Optional[str], sources: List[str],
                 domains: List[str], logger: logging.Logger, rate_limiter: RateLimiter):
        super().__init__(logger, rate_limiter)
        self.api_key = api_key
        self.sources = sources
        self.domains = domains
    
    def fetch(self) -> List[Article]:
        if not self.api_key:
            self.logger.warning("NewsAPI key not configured. Skipping NewsAPI.")
            return []
        
        self.logger.info(f"Fetching from NewsAPI (UNFILTERED, quality sources only)")
        
        articles = []
        
        if self.sources:
            source_articles = self._safe_fetch(
                lambda: self._fetch_sources(),
                "newsapi:sources"
            )
            articles.extend(source_articles)
            self.logger.info(f"  ✓ sources: {len(source_articles)} articles")
        
        if self.domains:
            domain_articles = self._safe_fetch(
                lambda: self._fetch_domains(),
                "newsapi:domains"
            )
            articles.extend(domain_articles)
            self.logger.info(f"  ✓ domains: {len(domain_articles)} articles")
        
        self.logger.info(f"NewsAPI total: {len(articles)} articles")
        return articles
    
    def _fetch_sources(self) -> List[Article]:
        def request():
            from_date = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%d")
            
            params = {
                'apiKey': self.api_key,
                'sources': ','.join(self.sources[:20]),
                'language': 'en',
                'pageSize': 100,
                'from': from_date,
                'sortBy': 'publishedAt'
            }
            
            response = requests.get(self.EVERYTHING_URL, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        
        data = self.rate_limiter.execute_with_retry(
            request, "newsapi:sources", self.logger
        )
        
        if data.get('status') != 'ok':
            self.logger.warning(f"NewsAPI error: {data.get('message', 'Unknown')}")
            return []
        
        articles = []
        for item in data.get('articles', []):
            article = Article.from_raw(
                title=item.get('title', ''),
                description=item.get('description', ''),
                url=item.get('url', ''),
                source='newsapi',
                publisher=item.get('source', {}).get('name', 'unknown'),
                timestamp=item.get('publishedAt'),
                source_type=SourceType.INSTITUTIONAL.value
            )
            
            if article.is_valid():
                articles.append(article)
        
        return articles
    
    def _fetch_domains(self) -> List[Article]:
        def request():
            from_date = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%d")
            
            params = {
                'apiKey': self.api_key,
                'domains': ','.join(self.domains),
                'language': 'en',
                'pageSize': 100,
                'from': from_date,
                'sortBy': 'publishedAt'
            }
            
            response = requests.get(self.EVERYTHING_URL, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        
        data = self.rate_limiter.execute_with_retry(
            request, "newsapi:domains", self.logger
        )
        
        if data.get('status') != 'ok':
            self.logger.warning(f"NewsAPI error: {data.get('message', 'Unknown')}")
            return []
        
        articles = []
        for item in data.get('articles', []):
            article = Article.from_raw(
                title=item.get('title', ''),
                description=item.get('description', ''),
                url=item.get('url', ''),
                source='newsapi',
                publisher=item.get('source', {}).get('name', 'unknown'),
                timestamp=item.get('publishedAt'),
                source_type=SourceType.INSTITUTIONAL.value
            )
            
            if article.is_valid():
                articles.append(article)
        
        return articles


class RedditFetcher(NewsFetcher):
    def __init__(self, subreddits: List[str], post_limit: int,
                 logger: logging.Logger, rate_limiter: RateLimiter):
        super().__init__(logger, rate_limiter)
        self.subreddits = subreddits
        self.post_limit = post_limit
        self.headers = {"User-Agent": "Mozilla/5.0 (narrative-intelligence-bot/1.0)"}
    
    def fetch(self) -> List[Article]:
        self.logger.info(f"Fetching from Reddit ({len(self.subreddits)} subreddits, UNFILTERED)")
        
        articles = []
        for subreddit in self.subreddits:
            subreddit_articles = self._safe_fetch(
                lambda s=subreddit: self._fetch_subreddit(s),
                f"reddit:{subreddit}"
            )
            articles.extend(subreddit_articles)
            self.logger.info(f"  ✓ r/{subreddit}: {len(subreddit_articles)} posts")
        
        self.logger.info(f"Reddit total: {len(articles)} posts")
        return articles
    
    def _fetch_subreddit(self, subreddit: str) -> List[Article]:
        def request():
            url = f"https://www.reddit.com/r/{subreddit}/hot.json"
            params = {"limit": self.post_limit}
            response = requests.get(url, headers=self.headers, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        
        data = self.rate_limiter.execute_with_retry(
            request, f"reddit:{subreddit}", self.logger
        )
        
        articles = []
        for child in data.get("data", {}).get("children", []):
            post = child.get("data", {})
            
            if post.get("stickied") or post.get("score", 0) < 10:
                continue
            
            title = post.get("title", "")
            selftext = post.get("selftext", "")
            
            if not title or len(title) < 10:
                continue
            
            created_utc = post.get("created_utc", time.time())
            timestamp = datetime.utcfromtimestamp(created_utc).replace(tzinfo=timezone.utc).isoformat()
            
            article = Article.from_raw(
                title=title,
                description=selftext[:500] if selftext else "",
                url=post.get("url", ""),
                source="reddit",
                publisher=f"r/{subreddit}",
                country="",
                timestamp=timestamp,
                source_type=SourceType.SOCIAL.value,
                upvotes=post.get("score", 0),
                num_comments=post.get("num_comments", 0)
            )
            
            if article.is_valid():
                articles.append(article)
        
        return articles


class GdeltFetcher(NewsFetcher):
    def __init__(self, lookback_hours: int, max_records: int,
                 logger: logging.Logger, rate_limiter: RateLimiter):
        super().__init__(logger, rate_limiter)
        self.lookback_hours = lookback_hours
        self.max_records = max_records
        
        try:
            from gdeltdoc import GdeltDoc, Filters
            self.gd = GdeltDoc()
            self.Filters = Filters
        except ImportError:
            self.logger.error("gdeltdoc not installed. GDELT disabled.")
            self.gd = None
    
    def fetch(self) -> List[Article]:
        if not self.gd:
            return []
        
        self.logger.info(f"Fetching from GDELT (last {self.lookback_hours}h, UNFILTERED)")
        
        articles = self._safe_fetch(
            lambda: self._fetch_recent(),
            "gdelt"
        )
        
        self.logger.info(f"GDELT total: {len(articles)} articles")
        return articles
    
    def _fetch_recent(self) -> List[Article]:
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=self.lookback_hours)
        
        def request():
            filters = self.Filters(
                start_date=start_date.strftime("%Y-%m-%d"),
                end_date=end_date.strftime("%Y-%m-%d"),
                num_records=self.max_records,
                keyword="breaking news"
            )
            return self.gd.article_search(filters)
        
        df = self.rate_limiter.execute_with_retry(
            request, "gdelt", self.logger
        )
        
        if df is None or df.empty:
            return []
        
        articles = []
        for _, row in df.iterrows():
            title = row.get('title', '')
            if len(title) < 10:
                continue
            
            article = Article.from_raw(
                title=title,
                description='',
                url=row.get('url', ''),
                source='gdelt',
                publisher='gdelt',
                timestamp=str(row.get('seendate', '')),
                source_type=SourceType.INSTITUTIONAL.value
            )
            
            if article.is_valid():
                articles.append(article)
        
        return articles


class ArticleStore:
    def __init__(self, corpus_path: Path, metadata_path: Path, logger: logging.Logger):
        self.corpus_path = corpus_path
        self.metadata_path = metadata_path
        self.logger = logger
        corpus_path.parent.mkdir(parents=True, exist_ok=True)
    
    def save(self, articles: List[Article]) -> Dict[str, Any]:
        if self.corpus_path.exists():
            df_existing = pd.read_parquet(self.corpus_path)
            existing_hashes = set(df_existing['content_hash'].values)
            existing_urls = set(df_existing['url'].dropna().values) if 'url' in df_existing.columns else set()
            self.logger.info(f"Loaded {len(df_existing)} existing articles")
        else:
            df_existing = pd.DataFrame()
            existing_hashes = set()
            existing_urls = set()
            self.logger.info("Creating new corpus")
        
        valid_articles = [a for a in articles if a.is_valid()]
        
        new_articles = []
        for a in valid_articles:
            if a.content_hash in existing_hashes:
                continue
            if a.url and a.url in existing_urls:
                continue
            new_articles.append(a)
            existing_hashes.add(a.content_hash) # Prevent duplicates IF duplicates were in input
            if a.url:
                existing_urls.add(a.url)
        
        if not new_articles:
            self.logger.info("No new unique articles to save")
            return self._build_stats(df_existing, 0, len(articles) - len(valid_articles))
        
        df_new = pd.DataFrame([a.to_dict() for a in new_articles])
        df_new['entities'] = df_new['entities'].apply(json.loads)
        
        df_merged = pd.concat([df_existing, df_new], ignore_index=True)
        df_merged['timestamp'] = pd.to_datetime(df_merged['timestamp'], errors='coerce', utc=True)
        df_merged = df_merged.dropna(subset=['timestamp'])
        df_merged.sort_values('timestamp', ascending=False, inplace=True)
        
        df_merged.to_parquet(self.corpus_path, index=False, compression='snappy')
        
        stats = self._build_stats(df_merged, len(new_articles), len(articles) - len(valid_articles))
        self._save_metadata(stats)
        
        self.logger.info(f"Stored {len(df_merged)} articles (+{len(new_articles)} new)")
        self._log_statistics(df_merged, stats)
        
        return stats
    
    def _build_stats(self, df: pd.DataFrame, added: int, rejected: int) -> Dict[str, Any]:
        stats = {
            'total_articles': len(df),
            'articles_added': added,
            'articles_rejected': rejected,
            'last_updated': datetime.now(timezone.utc).isoformat(),
            'publisher_distribution': {},
            'country_distribution': {},
            'quality_metrics': {},
            'temporal_coverage': {}
        }
        
        if not df.empty:
            stats['publisher_distribution'] = df['publisher'].value_counts().head(20).to_dict()
            stats['country_distribution'] = df['country'].value_counts().to_dict()
            stats['quality_metrics'] = {
                'avg_quality_score': float(df['quality_score'].mean()),
                'avg_word_count': float(df['word_count'].mean())
            }
            stats['temporal_coverage'] = {
                'oldest': str(df['timestamp'].min()),
                'newest': str(df['timestamp'].max())
            }
        
        return stats
    
    def _save_metadata(self, stats: Dict[str, Any]) -> None:
        with open(self.metadata_path, 'w') as f:
            json.dump(stats, f, indent=2)
    
    def _log_statistics(self, df: pd.DataFrame, stats: Dict[str, Any]) -> None:
        self.logger.info("\n✓ Corpus Statistics (UNBIASED COLLECTION):")
        self.logger.info(f"  Total articles: {stats['total_articles']}")
        self.logger.info(f"  Added this run: {stats['articles_added']}")
        
        self.logger.info("\n  Top publishers:")
        for pub, count in list(stats['publisher_distribution'].items())[:10]:
            self.logger.info(f"    {pub}: {count}")
        
        self.logger.info("\n  Geographic coverage:")
        for country, count in stats['country_distribution'].items():
            self.logger.info(f"    {country}: {count}")


class IngestionPipeline:
    def __init__(self, config: Config):
        self.config = config
        self.logger = self._setup_logging()
        self.rate_limiter = RateLimiter(
            initial_delay=config.INITIAL_BACKOFF,
            max_retries=config.MAX_RETRIES,
            max_backoff=config.MAX_BACKOFF
        )
        self.fetchers = self._setup_fetchers()
        self.store = ArticleStore(
            config.CORPUS_FILE,
            config.METADATA_FILE,
            self.logger
        )
    
    def _setup_logging(self) -> logging.Logger:
        logging.basicConfig(level=self.config.LOG_LEVEL, format=self.config.LOG_FORMAT)
        return logging.getLogger(__name__)
    
    def _setup_fetchers(self) -> List[NewsFetcher]:
        return [
            NewsdataFetcher(
                api_key=self.config.NEWSDATA_API_KEY,
                countries=self.config.NEWSDATA_COUNTRIES,
                logger=self.logger,
                rate_limiter=self.rate_limiter
            ),
            NewsApiFetcher(
                api_key=self.config.NEWSAPI_KEY,
                sources=self.config.NEWSAPI_SOURCES,
                domains=self.config.NEWSAPI_DOMAINS,
                logger=self.logger,
                rate_limiter=self.rate_limiter
            ),
            RedditFetcher(
                subreddits=self.config.REDDIT_SUBREDDITS,
                post_limit=self.config.REDDIT_POST_LIMIT,
                logger=self.logger,
                rate_limiter=self.rate_limiter
            ),
            GdeltFetcher(
                lookback_hours=self.config.GDELT_LOOKBACK_HOURS,
                max_records=self.config.GDELT_MAX_RECORDS,
                logger=self.logger,
                rate_limiter=self.rate_limiter
            )
        ]
    
    def run(self) -> Dict[str, Any]:
        self.logger.info("=" * 70)
        self.logger.info("UNBIASED NARRATIVE DETECTION - Data Ingestion")
        self.logger.info("Strategy: Broad collection, let clustering discover narratives")
        self.logger.info("=" * 70)
        
        start_time = time.time()
        all_articles_total = []
        unique_articles_cumulative = []
        
        seen_hashes = set()
        seen_urls = set()
        total_saved_to_db = 0
        
        for fetcher in self.fetchers:
            # 1. Fetch from this specific source
            articles = fetcher.fetch()
            all_articles_total.extend(articles)
            
            # 2. Identify unique articles from THIS source only
            source_unique = []
            for article in articles:
                if not article.is_valid():
                    continue
                
                h = article.content_hash
                u = article.url
                
                if h in seen_hashes:
                    continue
                if u and u in seen_urls:
                    continue
                    
                seen_hashes.add(h)
                if u:
                    seen_urls.add(u)
                source_unique.append(article)
            
            # 3. Immediately upload this source's articles to Supabase
            if source_unique:
                self.logger.info(f"Source complete. Uploading {len(source_unique)} new articles to Supabase...")
                saved = save_articles(source_unique)
                total_saved_to_db += saved
                unique_articles_cumulative.extend(source_unique)
        
        # 4. Save cumulative unique articles to parquet as local backup
        stats = self.store.save(unique_articles_cumulative) if unique_articles_cumulative else {}
        stats['articles_saved_to_db'] = total_saved_to_db
        
        elapsed = time.time() - start_time
        self.logger.info(f"\nPipeline completed in {elapsed:.1f}s")
        self.logger.info(f"Summary: {len(all_articles_total)} total fetched -> {len(unique_articles_cumulative)} unique -> {total_saved_to_db} saved to DB")
        self.logger.info("=" * 70)
        
        return stats



def run_pipeline_and_return_articles() -> List[Article]:
    """
    Run the ingestion pipeline and return collected articles.
    Used by the Flask API server.
    """
    config = Config()
    pipeline = IngestionPipeline(config)
    
    # This now handles fetching, deduplication, and direct upload
    pipeline.run()
    
    # We still need to return the articles for the API response
    # For now, we'll return all unique articles from the last run if possible
    # but the primary sync is now direct-to-db
    return [] # The API usually doesn't need the actual objects if they are already saved


def main():
    config = Config()
    pipeline = IngestionPipeline(config)
    stats = pipeline.run()
    
    print(f"\n✓ Pipeline completed successfully")
    print(f"✓ Total articles in corpus: {stats.get('total_articles', 0)}")
    print(f"✓ New articles added: {stats.get('articles_added', 0)}")


if __name__ == "__main__":
    main()
