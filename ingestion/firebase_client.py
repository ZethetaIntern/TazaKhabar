import os
import time
import logging
import random
from typing import List
import pandas as pd
import numpy as np

import firebase_admin
from firebase_admin import credentials, firestore
from google.api_core.exceptions import (
    DeadlineExceeded,
    ServiceUnavailable,
    ResourceExhausted
)

# -------------------------------------------------------------------
# Paths & constants
# -------------------------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

FIREBASE_KEY_PATH = os.path.join(
    BASE_DIR,
    "tazakhabar-f291c-firebase-adminsdk-fbsvc-d1f04e7237.json"
)

COLLECTION_NAME = "news_articles"

# 🔴 Extreme conservative settings to survive tight Firestore quotas
BATCH_LIMIT = 10  # Reduced significantly to prevent timeouts
MAX_BATCH_RETRIES = 5
BATCH_DELAY = 3.0  # Seconds between every batch
QUOTA_BACKOFF_DELAY = 60.0  # Full minute rest after a 429

_db = None
logger = logging.getLogger(__name__)

# -------------------------------------------------------------------
# Firebase init
# -------------------------------------------------------------------

def init_firebase():
    global _db

    if _db is not None:
        return _db

    if not os.path.exists(FIREBASE_KEY_PATH):
        raise FileNotFoundError(
            f"Firebase service account key not found at {FIREBASE_KEY_PATH}"
        )

    if not firebase_admin._apps:
        cred = credentials.Certificate(FIREBASE_KEY_PATH)
        firebase_admin.initialize_app(cred)
        logger.info("Firebase Admin SDK initialized")

    _db = firestore.client()
    return _db


def get_db():
    if _db is None:
        return init_firebase()
    return _db


def convert_to_firestore_compatible(value):
    """Convert numpy/pandas types to Firestore-compatible Python types"""
    if isinstance(value, np.ndarray):
        return value.tolist()
    elif isinstance(value, (np.integer, np.int64, np.int32)):
        return int(value)
    elif isinstance(value, (np.floating, np.float64, np.float32)):
        return float(value)
    elif isinstance(value, np.bool_):
        return bool(value)
    elif isinstance(value, (list, tuple)):
        return [convert_to_firestore_compatible(item) for item in value]
    elif pd.isna(value):
        return None
    else:
        return value


# -------------------------------------------------------------------
# Batch commit with quota handling
# -------------------------------------------------------------------

def _commit_batch_with_retry(batch, batch_num: int):
    backoff = 3.0
    for attempt in range(1, MAX_BATCH_RETRIES + 1):
        try:
            batch.commit()
            logger.info(f"✓ Batch {batch_num} committed successfully")
            return

        except ResourceExhausted:
            logger.warning(f"[Batch {batch_num}] Quota exceeded (429). Sleeping {QUOTA_BACKOFF_DELAY}s...")
            time.sleep(QUOTA_BACKOFF_DELAY)

        except (DeadlineExceeded, ServiceUnavailable) as e:
            logger.warning(f"[Batch {batch_num}] Timeout/Unavailable: {e}. Retrying in {backoff}s...")
            time.sleep(backoff + random.uniform(0.1, 0.5))
            backoff *= 2

        except Exception as e:
            err_msg = str(e).lower()
            if "429" in err_msg or "quota" in err_msg:
                logger.warning(f"[Batch {batch_num}] Quota hit in exception message. Sleeping {QUOTA_BACKOFF_DELAY}s...")
                time.sleep(QUOTA_BACKOFF_DELAY)
                continue
            
            if "deadline" in err_msg or "timeout" in err_msg:
                logger.warning(f"[Batch {batch_num}] Timeout in exception message. Retrying in {backoff}s...")
                time.sleep(backoff)
                backoff *= 2
                continue

            logger.exception(f"[Batch {batch_num}] Unexpected commit error: {e}")
            raise

    raise RuntimeError(f"Batch {batch_num} failed after {MAX_BATCH_RETRIES} attempts")


# -------------------------------------------------------------------
# Save Articles
# -------------------------------------------------------------------

def save_articles(articles: List, batch_delay: float = BATCH_DELAY) -> int:
    if not articles:
        logger.warning("No articles to save")
        return 0

    db = get_db()
    col_ref = db.collection(COLLECTION_NAME)

    batch = db.batch()
    op_count = 0
    saved = 0
    batch_num = 0

    total_batches = (len(articles) + BATCH_LIMIT - 1) // BATCH_LIMIT
    logger.info(f"Saving {len(articles)} articles in {total_batches} batches")

    for idx, article in enumerate(articles):
        try:
            doc_ref = col_ref.document(article.content_hash)

            batch.set(doc_ref, {
                "title": convert_to_firestore_compatible(article.title),
                "description": convert_to_firestore_compatible(article.description),
                "text": convert_to_firestore_compatible(article.full_text),

                "content_hash": article.content_hash,
                "url_hash": article.url_hash,
                "url": article.url,

                "source": article.source,
                "source_type": getattr(article, "source_type", "institutional"),
                "publisher": article.publisher,
                "country": article.country,
                "language": article.language,

                "timestamp": article.timestamp,
                "ingestion_time": article.ingestion_time,

                "entities": convert_to_firestore_compatible(article.entities) if isinstance(article.entities, list) else [],
                "word_count": int(article.word_count),
                "quality_score": float(article.quality_score),

                "is_embedded": False,
                "embedding": None,
                "topic": None,
                "topic_confidence": None
            }, merge=True)

            op_count += 1
            saved += 1

            if op_count == BATCH_LIMIT:
                batch_num += 1
                _commit_batch_with_retry(batch, batch_num)

                logger.info(
                    f"Progress: {saved}/{len(articles)} "
                    f"({batch_num}/{total_batches} batches)"
                )

                batch = db.batch()
                op_count = 0

                if idx < len(articles) - 1:
                    time.sleep(batch_delay)

        except Exception:
            logger.exception(f"Failed to save article {article.content_hash}")

    if op_count > 0:
        batch_num += 1
        _commit_batch_with_retry(batch, batch_num)

    logger.info(f"Finished saving {saved}/{len(articles)} articles")
    return saved


# -------------------------------------------------------------------
# Query helpers
# -------------------------------------------------------------------

def get_article_count() -> int:
    db = get_db()
    col_ref = db.collection(COLLECTION_NAME)

    try:
        result = col_ref.count().get()
        return result[0].value
    except Exception:
        logger.warning("Aggregation count failed, falling back to stream count")
        return sum(1 for _ in col_ref.stream())


def get_recent_articles(limit: int = 10) -> List[dict]:
    db = get_db()

    docs = (
        db.collection(COLLECTION_NAME)
        .order_by("timestamp", direction=firestore.Query.DESCENDING)
        .limit(limit)
        .stream()
    )

    return [{**doc.to_dict(), "id": doc.id} for doc in docs]


def get_unembedded_articles(limit: int = 100) -> List[dict]:
    db = get_db()

    docs = (
        db.collection(COLLECTION_NAME)
        .where("is_embedded", "==", False)
        .limit(limit)
        .stream()
    )

    return [{**doc.to_dict(), "id": doc.id} for doc in docs]


# -------------------------------------------------------------------
# Dangerous utilities
# -------------------------------------------------------------------

def delete_all_articles() -> int:
    db = get_db()
    col_ref = db.collection(COLLECTION_NAME)

    batch = db.batch()
    op_count = 0
    deleted = 0
    batch_num = 0

    for doc in col_ref.stream():
        batch.delete(doc.reference)
        op_count += 1
        deleted += 1

        if op_count == BATCH_LIMIT:
            batch_num += 1
            _commit_batch_with_retry(batch, batch_num)
            batch = db.batch()
            op_count = 0
            time.sleep(BATCH_DELAY)

    if op_count > 0:
        batch_num += 1
        _commit_batch_with_retry(batch, batch_num)

    logger.warning(f"Deleted {deleted} articles from Firestore")
    return deleted
