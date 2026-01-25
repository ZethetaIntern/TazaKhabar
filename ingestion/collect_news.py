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
import feedparser
from enum import Enum
from supabase_client import save_articles


class SourceType(str, Enum):
    INSTITUTIONAL = "institutional"
    SOCIAL = "social"
    COMMENT = "comment"


class Config:
    OUTPUT_DIR = Path("data")
    CORPUS_FILE = OUTPUT_DIR / "news_corpus.parquet"
    METADATA_FILE = OUTPUT_DIR / "ingestion_metadata.json"
    
    NEWSDATA_API_KEY = "pub_205126fb48784716a2ba321540528dab"
    GEMINI_API_KEY = "AIzaSyC8nyakBK7C8y9Vjb-DXEZoTqnUMPeMhrw"
    
    MAX_RETRIES = 3
    INITIAL_BACKOFF = 1.0
    MAX_BACKOFF = 60.0
    
    MIN_TITLE_LENGTH = 15
    MIN_TEXT_LENGTH = 80
    MAX_TEXT_LENGTH = 50000
    
    NEWSDATA_COUNTRIES = ['us', 'in', 'gb']
    
    REDDIT_SUBREDDITS = ['Silverbugs', 'WallStreetSilver', 'Gold', 'PreciousMetals', 'commodities', 'investing', 'stocks']
    REDDIT_POST_LIMIT = 60
    REDDIT_FETCH_COMMENTS = True
    REDDIT_MAX_COMMENTS_PER_POST = 100
    
    YOUTUBE_API_KEY = "AIzaSyCK5atJJwCHZfgd8GSYGUAAIQECEy2fiT0"
    YOUTUBE_CHANNELS = [
        'Bloomberg Television',
        'CNBC',
        'Reuters',
        'Yahoo Finance',
        'Kitco NEWS',
        'Stansberry Research',
        'Peter Schiff',
    ]
    YOUTUBE_SEARCH_QUERIES = [
        'silver price news',
        'silver market analysis',
        'precious metals news',
        'gold silver investing',
        'commodities market update',
    ]
    YOUTUBE_MAX_RESULTS = 50
    YOUTUBE_FETCH_COMMENTS = True
    YOUTUBE_MAX_COMMENTS_PER_VIDEO = 200
    
    QUERY_GROUPS = {
        "core_silver": {
            "keywords": ["silver price", "silver market", "silver mining", "Comex silver"],
            "weight": 1.0
        },
        "macroeconomics": {
            "keywords": ["inflation CPI", "federal reserve interest rates", "US dollar index DXY", "gold price correlation"],
            "weight": 0.6
        },
        "industrial_demand": {
            "keywords": ["solar panel manufacturing", "photovoltaic silver", "EV electronics demand", "semiconductor supply chain"],
            "weight": 0.8
        },
        "geopolitics": {
            "keywords": ["mining strike Mexico", "mining regulations Peru", "polymetallic mine supply", "trade tariffs china"],
            "weight": 0.7
        },
        "current_affairs": {
            "keywords": ["global conflict war", "economic sanctions", "election uncertainty market"],
            "weight": 0.5
        }
    }
    
    SILVER_KEYWORDS = QUERY_GROUPS["core_silver"]["keywords"]
    
    RSS_FEEDS = [
        {"url": "http://www.kitco.com/rss/silver.xml", "source": "Kitco Silver"},
        {"url": "https://www.reutersagency.com/feed/?best-topics=commodities&post_type=best", "source": "Reuters Commodities"},
        {"url": "https://seekingalpha.com/tag/silver.xml", "source": "Seeking Alpha Silver"},
        {"url": "https://www.investing.com/rss/news_95.rss", "source": "Investing.com Silver"}
    ]
    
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
    
    source_type: str = SourceType.INSTITUTIONAL.value
    meta_domain: str = "general"
    
    parent_id: Optional[str] = None
    author: str = ""
    
    upvotes: int = 0
    num_comments: int = 0
    
    word_count: int = 0
    quality_score: float = 0.0
    
    ingestion_time: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    
    @property
    def full_text(self) -> str:
        # Avoid including boilerplate titles for comments in the clusterable text
        if self.source_type == SourceType.COMMENT.value:
            text = self.description
        else:
            text = f"{self.title} {self.description}"
            
        if self.meta_domain != "general":
            text += f" [{self.meta_domain.upper()} CONTEXT]"
            
        # Basic cleanup
        text = text.replace('"', '').replace('*', '').strip()
        return text
    
    @property
    def content_hash(self) -> str:
        if self.source_type == SourceType.COMMENT.value and self.parent_id:
            base = f"{self.parent_id}_{self.description.lower()}_{self.author}"
        else:
            base = f"{self.title.lower()}{self.description.lower()}"
        return hashlib.sha256(base.encode('utf-8')).hexdigest()[:16]
    
    @property
    def url_hash(self) -> Optional[str]:
        if self.url:
            return hashlib.sha256(self.url.encode('utf-8')).hexdigest()[:16]
        return None
    
    def calculate_quality_score(self) -> float:
        score = 0.0
        
        if self.source_type == SourceType.COMMENT.value:
            if len(self.description) >= 20:
                score += 0.5
            if len(self.description) >= 50:
                score += 0.3
            if self.upvotes > 0:
                score += 0.2
            self.quality_score = score
            self.word_count = len(self.description.split())
            return score
        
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
        if self.source_type == SourceType.COMMENT.value:
            if len(self.description) < 15:
                return False
            if len(self.description) > Config.MAX_TEXT_LENGTH:
                return False
            return True
        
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
            'parent_id': self.parent_id,
            'author': self.author,
            'upvotes': self.upvotes,
            'num_comments': self.num_comments,
            'word_count': self.word_count,
            'quality_score': self.quality_score,
            'ingestion_time': self.ingestion_time,
        }
    
    @classmethod
    def from_raw(cls, title: str, description: str = "", url: str = "",
                 source: str = "", publisher: str = "", country: str = "",
                 timestamp: Optional[str] = None,
                 source_type: str = SourceType.INSTITUTIONAL.value,
                 upvotes: int = 0, num_comments: int = 0,
                 meta_domain: str = "general",
                 parent_id: Optional[str] = None,
                 author: str = "") -> 'Article':
        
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
            num_comments=num_comments,
            meta_domain=meta_domain,
            parent_id=parent_id,
            author=author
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
        self.logger.info(f"Fetching from newsdata.io ({len(self.countries)} countries, MULTI-DOMAIN STRATEGY)")
        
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
        def request(query=None):
            params = {
                'apikey': self.api_key,
                'language': 'en',
                'country': country,
                'prioritydomain': 'top',
            }
            if query:
                params['q'] = query
            response = requests.get(self.BASE_URL, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        
        articles = []
        for domain, config in Config.QUERY_GROUPS.items():
            keywords = config["keywords"]
            query = " OR ".join(keywords[:3])
            
            try:
                time.sleep(0.5)
                data = self.rate_limiter.execute_with_retry(
                    lambda: request(query), f"newsdata:{domain}", self.logger
                )
                domain_articles = self._parse_results(data, country, domain)
                articles.extend(domain_articles)
            except Exception as e:
                self.logger.warning(f"Failed fetching domain {domain}: {e}")
                
        return articles

    def _parse_results(self, data: Dict, country: str, domain: str="general") -> List[Article]:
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
                source_type=SourceType.INSTITUTIONAL.value,
                meta_domain=domain
            )
            
            if article.is_valid():
                articles.append(article)
        return articles


class RedditFetcher(NewsFetcher):
    def __init__(self, subreddits: List[str], post_limit: int,
                 fetch_comments: bool, max_comments_per_post: int,
                 logger: logging.Logger, rate_limiter: RateLimiter):
        super().__init__(logger, rate_limiter)
        self.subreddits = subreddits
        self.post_limit = post_limit
        self.fetch_comments = fetch_comments
        self.max_comments_per_post = max_comments_per_post
        self.headers = {"User-Agent": "Mozilla/5.0 (narrative-intelligence-bot/1.0)"}
    
    def fetch(self) -> List[Article]:
        mode = "WITH COMMENTS" if self.fetch_comments else "POSTS ONLY"
        self.logger.info(f"Fetching from Reddit ({len(self.subreddits)} subreddits, {mode})")
        
        articles = []
        for idx, subreddit in enumerate(self.subreddits, 1):
            self.logger.info(f"  Processing r/{subreddit} ({idx}/{len(self.subreddits)})...")
            subreddit_articles = self._safe_fetch(
                lambda s=subreddit: self._fetch_subreddit(s),
                f"reddit:{subreddit}"
            )
            articles.extend(subreddit_articles)
            
            posts = [a for a in subreddit_articles if a.source_type == SourceType.SOCIAL.value]
            comments = [a for a in subreddit_articles if a.source_type == SourceType.COMMENT.value]
            self.logger.info(f"  ✓ r/{subreddit}: {len(posts)} posts, {len(comments)} comments")
        
        total_posts = len([a for a in articles if a.source_type == SourceType.SOCIAL.value])
        total_comments = len([a for a in articles if a.source_type == SourceType.COMMENT.value])
        self.logger.info(f"Reddit total: {total_posts} posts + {total_comments} comments")
        return articles
    
    def _fetch_subreddit(self, subreddit: str) -> List[Article]:
        def request():
            url = f"https://www.reddit.com/r/{subreddit}/hot.json"
            params = {"limit": self.post_limit}
            response = requests.get(url, headers=self.headers, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        
        try:
            data = self.rate_limiter.execute_with_retry(
                request, f"reddit:{subreddit}", self.logger
            )
        except Exception as e:
            self.logger.error(f"Failed to fetch r/{subreddit}: {e}")
            return []
        
        articles = []
        posts_processed = 0
        
        for child in data.get("data", {}).get("children", []):
            post = child.get("data", {})
            
            if post.get("stickied") or post.get("score", 0) < 5:
                continue
            
            title = post.get("title", "")
            selftext = post.get("selftext", "")
            
            if not title or len(title) < 10:
                continue
            
            created_utc = post.get("created_utc", time.time())
            timestamp = datetime.utcfromtimestamp(created_utc).replace(tzinfo=timezone.utc).isoformat()
            post_id = post.get("id", "")
            
            article = Article.from_raw(
                title=title,
                description=selftext[:1000] if selftext else "",
                url=post.get("url", ""),
                source="reddit",
                publisher=f"r/{subreddit}",
                country="",
                timestamp=timestamp,
                source_type=SourceType.SOCIAL.value,
                upvotes=post.get("score", 0),
                num_comments=post.get("num_comments", 0),
                author=post.get("author", "")
            )
            
            if article.is_valid():
                articles.append(article)
                posts_processed += 1
                
                if self.fetch_comments and post.get("num_comments", 0) > 0:
                    comments = self._fetch_post_comments(subreddit, post_id, timestamp)
                    articles.extend(comments)
        
        return articles
    
    def _fetch_post_comments(self, subreddit: str, post_id: str, post_timestamp: str) -> List[Article]:
        def request():
            url = f"https://www.reddit.com/r/{subreddit}/comments/{post_id}.json"
            params = {"limit": self.max_comments_per_post, "sort": "top"}
            response = requests.get(url, headers=self.headers, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        
        try:
            time.sleep(2)
            data = self.rate_limiter.execute_with_retry(
                request, f"reddit:comments:{post_id}", self.logger
            )
            
            comments = []
            if len(data) > 1:
                comment_listing = data[1].get("data", {}).get("children", [])
                
                for child in comment_listing:
                    comment_data = child.get("data", {})
                    body = comment_data.get("body", "")
                    if body and body not in ["[removed]", "[deleted]"]:
                        created_utc = comment_data.get("created_utc", time.time())
                        comment_timestamp = datetime.utcfromtimestamp(created_utc).replace(tzinfo=timezone.utc).isoformat()
                        
                        comment = Article.from_raw(
                            title=f"Comment on r/{subreddit} post {post_id}",
                            description=body,
                            url=f"https://www.reddit.com/r/{subreddit}/comments/{post_id}",
                            source="reddit",
                            publisher=f"r/{subreddit}",
                            country="",
                            timestamp=comment_timestamp,
                            source_type=SourceType.COMMENT.value,
                            upvotes=comment_data.get("score", 0),
                            num_comments=0,
                            parent_id=post_id,
                            author=comment_data.get("author", "")
                        )
                        
                        if comment.is_valid():
                            comments.append(comment)
            
            return comments
            
        except Exception as e:
            self.logger.warning(f"Failed to fetch comments for post {post_id}: {e}")
            return []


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
        
        self.logger.info(f"Fetching from GDELT (last {self.lookback_hours}h, silver-focused)")
        
        articles = self._safe_fetch(
            lambda: self._fetch_silver(),
            "gdelt"
        )
        
        self.logger.info(f"GDELT total: {len(articles)} articles")
        return articles
    
    def _fetch_silver(self) -> List[Article]:
        end_date = datetime.now()
        start_date = end_date - timedelta(hours=self.lookback_hours)
        
        def request():
            filters = self.Filters(
                start_date=start_date.strftime("%Y-%m-%d"),
                end_date=end_date.strftime("%Y-%m-%d"),
                num_records=self.max_records,
                keyword="silver market"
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


class RssFetcher(NewsFetcher):
    def __init__(self, feeds: List[Dict[str, str]], logger: logging.Logger, rate_limiter: RateLimiter):
        super().__init__(logger, rate_limiter)
        self.feeds = feeds
    
    def fetch(self) -> List[Article]:
        self.logger.info(f"Fetching from {len(self.feeds)} RSS feeds")
        
        articles = []
        for feed in self.feeds:
            feed_articles = self._safe_fetch(
                lambda f=feed: self._fetch_feed(f),
                f"rss:{feed['source']}"
            )
            articles.extend(feed_articles)
            self.logger.info(f"  ✓ {feed['source']}: {len(feed_articles)} articles")
        
        self.logger.info(f"RSS total: {len(articles)} articles")
        return articles
    
    def _fetch_feed(self, feed: Dict[str, str]) -> List[Article]:
        def request():
            parsed = feedparser.parse(feed['url'])
            return parsed
        
        data = self.rate_limiter.execute_with_retry(
            request, f"rss:{feed['source']}", self.logger
        )
        
        articles = []
        for entry in data.entries:
            description = entry.get('summary', '')
            if not description and 'content' in entry:
                description = entry.content[0].value
            
            description = re.sub('<[^<]+?>', '', description)
            
            ts = entry.get('published') or entry.get('updated')
            
            article = Article.from_raw(
                title=entry.get('title', ''),
                description=description[:1000] if description else "",
                url=entry.get('link', ''),
                source='rss',
                publisher=feed['source'],
                timestamp=ts,
                source_type=SourceType.INSTITUTIONAL.value
            )
            
            if article.is_valid():
                articles.append(article)
        
        return articles


class YouTubeFetcher(NewsFetcher):
    SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
    VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
    COMMENTS_URL = "https://www.googleapis.com/youtube/v3/commentThreads"
    
    def __init__(self, api_key: str, search_queries: List[str], max_results: int,
                 fetch_comments: bool, max_comments_per_video: int,
                 logger: logging.Logger, rate_limiter: RateLimiter):
        super().__init__(logger, rate_limiter)
        self.api_key = api_key
        self.search_queries = search_queries
        self.max_results = max_results
        self.fetch_comments = fetch_comments
        self.max_comments_per_video = max_comments_per_video
    
    def fetch(self) -> List[Article]:
        if not self.api_key:
            self.logger.warning("YouTube API key not configured. Skipping YouTube.")
            return []
        
        mode = "WITH COMMENTS" if self.fetch_comments else "VIDEOS ONLY"
        self.logger.info(f"Fetching from YouTube ({len(self.search_queries)} queries, {mode})")
        
        articles = []
        for query in self.search_queries:
            query_articles = self._safe_fetch(
                lambda q=query: self._fetch_query(q),
                f"youtube:{query}"
            )
            articles.extend(query_articles)
            
            videos = [a for a in query_articles if a.source_type == SourceType.INSTITUTIONAL.value]
            comments = [a for a in query_articles if a.source_type == SourceType.COMMENT.value]
            self.logger.info(f"  ✓ '{query}': {len(videos)} videos, {len(comments)} comments")
        
        total_videos = len([a for a in articles if a.source_type == SourceType.INSTITUTIONAL.value])
        total_comments = len([a for a in articles if a.source_type == SourceType.COMMENT.value])
        self.logger.info(f"YouTube total: {total_videos} videos + {total_comments} comments")
        return articles
    
    def _fetch_query(self, query: str) -> List[Article]:
        def search_request():
            published_after = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
            
            params = {
                'key': self.api_key,
                'q': query,
                'part': 'snippet',
                'type': 'video',
                'order': 'date',
                'maxResults': self.max_results,
                'publishedAfter': published_after,
                'relevanceLanguage': 'en'
            }
            response = requests.get(self.SEARCH_URL, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        
        data = self.rate_limiter.execute_with_retry(
            search_request, f"youtube:{query}", self.logger
        )
        
        video_ids = [item['id']['videoId'] for item in data.get('items', []) if 'videoId' in item.get('id', {})]
        
        video_stats = {}
        if video_ids:
            video_stats = self._fetch_video_stats(video_ids)
        
        articles = self._parse_results(data, video_stats, query)
        
        if self.fetch_comments:
            for video_id in video_ids:
                comments = self._fetch_video_comments(video_id)
                articles.extend(comments)
        
        return articles
    
    def _fetch_video_stats(self, video_ids: List[str]) -> Dict[str, Dict]:
        def stats_request():
            params = {
                'key': self.api_key,
                'id': ','.join(video_ids),
                'part': 'statistics'
            }
            response = requests.get(self.VIDEOS_URL, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        
        try:
            data = stats_request()
            stats = {}
            for item in data.get('items', []):
                vid_id = item.get('id')
                statistics = item.get('statistics', {})
                stats[vid_id] = {
                    'view_count': int(statistics.get('viewCount', 0)),
                    'like_count': int(statistics.get('likeCount', 0)),
                    'comment_count': int(statistics.get('commentCount', 0))
                }
            return stats
        except Exception as e:
            self.logger.warning(f"Failed to fetch video stats: {e}")
            return {}
    
    def _fetch_video_comments(self, video_id: str) -> List[Article]:
        def request():
            params = {
                'key': self.api_key,
                'videoId': video_id,
                'part': 'snippet',
                'order': 'relevance',
                'maxResults': min(self.max_comments_per_video, 100),
                'textFormat': 'plainText'
            }
            response = requests.get(self.COMMENTS_URL, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        
        try:
            time.sleep(1)
            data = self.rate_limiter.execute_with_retry(
                request, f"youtube:comments:{video_id}", self.logger
            )
            
            comments = []
            for item in data.get('items', []):
                snippet = item.get('snippet', {}).get('topLevelComment', {}).get('snippet', {})
                
                comment_text = snippet.get('textDisplay', '')
                if comment_text and len(comment_text) >= 15:
                    like_count = snippet.get('likeCount', 0)
                    comment = Article.from_raw(
                        title=f"Comment on video {video_id}",
                        description=comment_text,
                        url=f"https://www.youtube.com/watch?v={video_id}",
                        source='youtube',
                        publisher='YouTube',
                        country='',
                        timestamp=snippet.get('publishedAt', ''),
                        source_type=SourceType.COMMENT.value,
                        upvotes=like_count,
                        num_comments=0,
                        parent_id=video_id,
                        author=snippet.get('authorDisplayName', 'Unknown'),
                        meta_domain='core_silver'
                    )
                    
                    if comment.is_valid():
                        comments.append(comment)
            
            return comments[:self.max_comments_per_video]
            
        except Exception as e:
            if 'commentsDisabled' not in str(e):
                self.logger.warning(f"Failed to fetch comments for video {video_id}: {e}")
            return []
    
    def _parse_results(self, data: Dict, video_stats: Dict, query: str) -> List[Article]:
        articles = []
        
        for item in data.get('items', []):
            snippet = item.get('snippet', {})
            video_id = item.get('id', {}).get('videoId', '')
            
            title = snippet.get('title', '')
            description = snippet.get('description', '')
            channel_title = snippet.get('channelTitle', 'Unknown Channel')
            published_at = snippet.get('publishedAt', '')
            
            video_url = f"https://www.youtube.com/watch?v={video_id}" if video_id else ''
            
            stats = video_stats.get(video_id, {})
            upvotes = stats.get('like_count', 0)
            num_comments = stats.get('comment_count', 0)
            
            meta_domain = self._get_meta_domain(query)
            
            article = Article.from_raw(
                title=title,
                description=description[:1000] if description else "",
                url=video_url,
                source='youtube',
                publisher=channel_title,
                country='',
                timestamp=published_at,
                source_type=SourceType.INSTITUTIONAL.value,
                upvotes=upvotes,
                num_comments=num_comments,
                meta_domain=meta_domain
            )
            
            if article.is_valid():
                articles.append(article)
        
        return articles
    
    def _get_meta_domain(self, query: str) -> str:
        query_lower = query.lower()
        if any(kw in query_lower for kw in ['silver', 'gold', 'precious metals']):
            return 'core_silver'
        elif any(kw in query_lower for kw in ['inflation', 'fed', 'interest rate', 'dollar']):
            return 'macroeconomics'
        elif any(kw in query_lower for kw in ['solar', 'ev', 'industrial', 'demand']):
            return 'industrial_demand'
        elif any(kw in query_lower for kw in ['mining', 'supply', 'tariff']):
            return 'geopolitics'
        else:
            return 'general'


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
            self.logger.info(f"Loaded {len(df_existing)} existing articles")
        else:
            df_existing = pd.DataFrame()
            existing_hashes = set()
            self.logger.info("Creating new corpus")
        
        # Deduplication based on hash
        new_unique = []
        for a in articles:
            if a.content_hash not in existing_hashes:
                new_unique.append(a)
                existing_hashes.add(a.content_hash)
        
        if not new_unique:
            self.logger.info("No new unique articles to save")
            return self._build_stats(df_existing, 0, 0)
        
        df_new = pd.DataFrame([a.to_dict() for a in new_unique])
        df_new['entities'] = df_new['entities'].apply(json.loads)
        
        df_merged = pd.concat([df_existing, df_new], ignore_index=True)
        df_merged['timestamp'] = pd.to_datetime(df_merged['timestamp'], errors='coerce', utc=True)
        df_merged = df_merged.dropna(subset=['timestamp'])
        df_merged.sort_values('timestamp', ascending=False, inplace=True)
        
        df_merged.to_parquet(self.corpus_path, index=False, compression='snappy')
        
        stats = self._build_stats(df_merged, len(new_unique), 0)
        self._save_metadata(stats)
        
        self.logger.info(f"Stored {len(df_merged)} total items (+{len(new_unique)} new)")
        return stats
    
    def _build_stats(self, df: pd.DataFrame, added: int, rejected: int) -> Dict[str, Any]:
        stats = {
            'total_articles': len(df),
            'articles_added': added,
            'last_updated': datetime.now(timezone.utc).isoformat(),
            'publisher_distribution': df['publisher'].value_counts().head(20).to_dict() if not df.empty else {}
        }
        return stats
    
    def _save_metadata(self, stats: Dict[str, Any]) -> None:
        with open(self.metadata_path, 'w') as f:
            json.dump(stats, f, indent=2)


class IngestionPipeline:
    def __init__(self, config: Config):
        self.config = config
        self.logger = self._setup_logging()
        self.rate_limiter = RateLimiter(config.INITIAL_BACKOFF, config.MAX_RETRIES, config.MAX_BACKOFF)
        self.fetchers = self._setup_fetchers()
        self.store = ArticleStore(config.CORPUS_FILE, config.METADATA_FILE, self.logger)
    
    def _setup_logging(self) -> logging.Logger:
        logging.basicConfig(level=self.config.LOG_LEVEL, format=self.config.LOG_FORMAT)
        return logging.getLogger(__name__)
    
    def _setup_fetchers(self) -> List[NewsFetcher]:
        return [
            NewsdataFetcher(self.config.NEWSDATA_API_KEY, self.config.NEWSDATA_COUNTRIES, self.logger, self.rate_limiter),
            RedditFetcher(self.config.REDDIT_SUBREDDITS, self.config.REDDIT_POST_LIMIT, self.config.REDDIT_FETCH_COMMENTS, self.config.REDDIT_MAX_COMMENTS_PER_POST, self.logger, self.rate_limiter),
            GdeltFetcher(self.config.GDELT_LOOKBACK_HOURS, self.config.GDELT_MAX_RECORDS, self.logger, self.rate_limiter),
            RssFetcher(self.config.RSS_FEEDS, self.logger, self.rate_limiter),
            YouTubeFetcher(self.config.YOUTUBE_API_KEY, self.config.YOUTUBE_SEARCH_QUERIES, self.config.YOUTUBE_MAX_RESULTS, self.config.YOUTUBE_FETCH_COMMENTS, self.config.YOUTUBE_MAX_COMMENTS_PER_VIDEO, self.logger, self.rate_limiter)
        ]
    
    def run(self) -> Dict[str, Any]:
        self.logger.info("=" * 70)
        self.logger.info("UNBIASED NARRATIVE DETECTION - Data Ingestion")
        self.logger.info("=" * 70)
        
        all_unique_this_run = []
        seen_h = set()
        total_saved = 0
        
        for fetcher in self.fetchers:
            items = fetcher.fetch()
            source_batch = []
            for it in items:
                if not it.is_valid():
                    continue
                h = it.content_hash
                if h in seen_h:
                    continue
                seen_h.add(h)
                source_batch.append(it)
            
            if source_batch:
                saved = save_articles(source_batch)
                total_saved += saved
                all_unique_this_run.extend(source_batch)
        
        stats = self.store.save(all_unique_this_run)
        stats['articles_saved_to_db'] = total_saved
        return stats


def main():
    pipeline = IngestionPipeline(Config())
    pipeline.run()

if __name__ == "__main__":
    main()