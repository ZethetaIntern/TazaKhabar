import requests
import feedparser
import json
import time
from bs4 import BeautifulSoup
from typing import List, Dict, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlparse
from datetime import datetime
import hashlib
import logging
import pandas as pd
import os

# -------------------------
# Logging
# -------------------------
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# -------------------------
# Output files (NEW)
# -------------------------
OUTPUT_JSON = "news_articles_latest.json"
OUTPUT_CSV = "news_data.csv"

# -------------------------
# Config
# -------------------------
class NewsScraperConfig:
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (compatible; NarrativeIntelligenceBot/1.0)"
    }

    REQUEST_TIMEOUT = 15
    MAX_WORKERS = 5
    RATE_LIMIT_DELAY = 1

    RSS_SOURCES = {
        "The Hindu": "https://www.thehindu.com/news/national/feeder/default.rss",
        "Indian Express": "https://indianexpress.com/section/india/feed/",
        "Business Standard": "https://www.business-standard.com/rss/home_page_top_stories.rss",
    }

    HTML_SOURCES = {
        "Times of India": {
            "url": "https://timesofindia.indiatimes.com/home/headlines",
            "title_selector": "span.w_tle a",
            "base_url": "https://timesofindia.indiatimes.com"
        },
        "NDTV": {
            "url": "https://www.ndtv.com/latest",
            "title_selector": "h2.newsHdng a, .story__headline a",
            "base_url": "https://www.ndtv.com"
        },
        "India Today": {
            "url": "https://www.indiatoday.in/top-stories",
            "title_selector": "h2 a, .story-headline a",
            "base_url": "https://www.indiatoday.in"
        },
    }

# -------------------------
# Article Model (UPDATED)
# -------------------------
class NewsArticle:
    def __init__(
        self,
        title: str,
        link: str,
        source: str,
        summary: str = "",
        published: Optional[str] = None
    ):
        self.title = self._clean(title)
        self.summary = self._clean(summary)
        self.link = self._validate_url(link)
        self.source = source

        # Normalize timestamp
        self.timestamp = published or datetime.utcnow().isoformat()
        self.scraped_at = datetime.utcnow().isoformat()

        # 🔥 Canonical text field (BERTopic NEEDS THIS)
        self.text = f"{self.title}. {self.summary}".strip()

        self.article_id = self._generate_id()

    def _clean(self, text: str) -> str:
        return " ".join(text.strip().split()) if text else ""

    def _validate_url(self, url: str) -> str:
        try:
            parsed = urlparse(url)
            return url if parsed.scheme else ""
        except Exception:
            return ""

    def _generate_id(self) -> str:
        raw = f"{self.text}{self.source}"
        return hashlib.md5(raw.encode()).hexdigest()[:12]

    def is_valid(self) -> bool:
        return bool(self.text and self.source)

    # JSON view
    def to_dict(self) -> Dict:
        return {
            "id": self.article_id,
            "text": self.text,
            "title": self.title,
            "summary": self.summary,
            "timestamp": self.timestamp,
            "source": self.source,
            "url": self.link,
            "scraped_at": self.scraped_at
        }

    # CSV / ML view
    def to_row(self) -> Dict:
        return {
            "id": self.article_id,
            "text": self.text,
            "timestamp": self.timestamp,
            "source": self.source
        }

# -------------------------
# Scraper
# -------------------------
class OptimizedNewsScraper:
    def __init__(self, config: NewsScraperConfig = None):
        self.config = config or NewsScraperConfig()
        self.session = requests.Session()
        self.session.headers.update(self.config.HEADERS)

    def _make_request(self, url: str):
        time.sleep(self.config.RATE_LIMIT_DELAY)
        try:
            r = self.session.get(url, timeout=self.config.REQUEST_TIMEOUT)
            r.raise_for_status()
            return r
        except Exception as e:
            logger.error(f"Failed to fetch {url}: {e}")
            return None

    def scrape_rss_feed(self, source_name: str, feed_url: str) -> List[NewsArticle]:
        response = self._make_request(feed_url)
        if not response:
            return []

        feed = feedparser.parse(response.content)
        articles = []

        for entry in feed.entries:
            article = NewsArticle(
                title=getattr(entry, "title", ""),
                link=getattr(entry, "link", ""),
                summary=getattr(entry, "summary", ""),
                published=getattr(entry, "published", None),
                source=source_name
            )
            if article.is_valid():
                articles.append(article)

        return articles

    def scrape_html_page(self, source_name: str, cfg: Dict) -> List[NewsArticle]:
        response = self._make_request(cfg["url"])
        if not response:
            return []

        soup = BeautifulSoup(response.text, "html.parser")
        articles = []

        for el in soup.select(cfg["title_selector"]):
            title = el.get_text(strip=True)
            link = el.get("href", "")
            if link.startswith("/"):
                link = urljoin(cfg["base_url"], link)

            article = NewsArticle(title=title, link=link, source=source_name)
            if article.is_valid():
                articles.append(article)

        return articles

    def scrape_all_sources(self) -> List[NewsArticle]:
        jobs = []

        for n, u in self.config.RSS_SOURCES.items():
            jobs.append(("rss", n, u))
        for n, c in self.config.HTML_SOURCES.items():
            jobs.append(("html", n, c))

        articles = []

        with ThreadPoolExecutor(max_workers=self.config.MAX_WORKERS) as executor:
            futures = []
            for j in jobs:
                if j[0] == "rss":
                    futures.append(executor.submit(self.scrape_rss_feed, j[1], j[2]))
                else:
                    futures.append(executor.submit(self.scrape_html_page, j[1], j[2]))

            for f in as_completed(futures):
                articles.extend(f.result())

        # Deduplicate within run
        unique = {a.article_id: a for a in articles}
        return list(unique.values())

# -------------------------
# Storage (CRON-SAFE)
# -------------------------
def load_existing_csv():
    if os.path.exists(OUTPUT_CSV):
        return pd.read_csv(OUTPUT_CSV)
    return pd.DataFrame(columns=["id", "text", "timestamp", "source"])

def save_incremental(articles: List[NewsArticle]):
    df_old = load_existing_csv()
    df_new = pd.DataFrame([a.to_row() for a in articles])

    df_all = pd.concat([df_old, df_new], ignore_index=True)
    df_all.drop_duplicates(subset=["id"], inplace=True)

    df_all.to_csv(OUTPUT_CSV, index=False)
    logger.info(f"📦 CSV stored: {len(df_all)} total articles")

# -------------------------
# MAIN (CRON ENTRYPOINT)
# -------------------------
def main():
    logger.info("🔄 Running news ingestion job")

    scraper = OptimizedNewsScraper()
    articles = scraper.scrape_all_sources()

    if not articles:
        logger.warning("No articles scraped")
        return

    # Save CSV (for BERTopic)
    save_incremental(articles)

    # Save JSON snapshot (for inspection)
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(
            {
                "scraped_at": datetime.utcnow().isoformat(),
                "total_articles": len(articles),
                "articles": [a.to_dict() for a in articles],
            },
            f,
            indent=2,
            ensure_ascii=False,
        )

    logger.info("✅ Ingestion completed")

if __name__ == "__main__":
    main()
