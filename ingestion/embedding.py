"""
Embedding Module for Narrative Intelligence System
===================================================
Generate semantic embeddings for news articles using sentence-transformers.
Optimized for BERTopic and financial/geopolitical news analysis.

Architecture:
    Firebase → Embedder → Firebase (with embeddings)
    
Features:
    - Sentence-BERT embeddings (all-MiniLM-L6-v2)
    - Batch processing with progress tracking
    - GPU acceleration support
    - Incremental updates (skip already embedded articles)
    - Error recovery and logging
    - Firestore timeout protection with small batches
"""

import logging
import numpy as np
import time
import json
import os
import pickle
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass
from sentence_transformers import SentenceTransformer
import torch
import faiss

from firebase_client import get_db, COLLECTION_NAME

# =====================================================================
# CONFIGURATION
# =====================================================================

class EmbeddingConfig:
    """Configuration for embedding generation"""
    
    # Model Selection
    MODEL_NAME = "all-MiniLM-L6-v2"
    
    # Batch Processing
    BATCH_SIZE = 32  # Number of articles to embed at once
    FIRESTORE_BATCH_SIZE = 25  # REDUCED: Number of embeddings to save per Firestore batch
    
    # Performance
    USE_GPU = torch.cuda.is_available()
    SHOW_PROGRESS = True
    
    # Firestore
    EMBEDDING_FIELD = "embedding"
    EMBEDDED_FLAG = "is_embedded"
    
    # Retry Logic
    MAX_RETRIES = 3
    RETRY_BACKOFF = 3  # Increased from 2 to 3 seconds
    
    # Logging
    LOG_LEVEL = logging.INFO


# =====================================================================
# DATA MODEL
# =====================================================================

@dataclass
class EmbeddedArticle:
    """Article with embedding"""
    id: str
    text: str
    embedding: np.ndarray
    source: str
    timestamp: str
    
    def to_firestore_dict(self) -> Dict:
        """Convert to Firestore-compatible format"""
        return {
            'id': self.id,
            'text': self.text,
            'embedding': self.embedding.tolist(),  # Convert numpy to list
            'source': self.source,
            'timestamp': self.timestamp,
            'is_embedded': True
        }


# =====================================================================
# EMBEDDING GENERATOR
# =====================================================================

class NewsEmbedder:
    """Generate semantic embeddings for news articles"""
    
    def __init__(self, config: EmbeddingConfig = None):
        self.config = config or EmbeddingConfig()
        self.logger = self._setup_logging()
        self.model = self._load_model()
    
    def _setup_logging(self) -> logging.Logger:
        """Configure logging"""
        logging.basicConfig(
            level=self.config.LOG_LEVEL,
            format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
            handlers=[
                logging.StreamHandler(),
                logging.FileHandler("embedding.log", encoding='utf-8')
            ]
        )
        return logging.getLogger(__name__)
    
    def _load_model(self) -> SentenceTransformer:
        """Load sentence-transformer model"""
        self.logger.info(f"Loading model: {self.config.MODEL_NAME}")
        
        device = 'cuda' if self.config.USE_GPU else 'cpu'
        self.logger.info(f"Using device: {device}")
        
        model = SentenceTransformer(self.config.MODEL_NAME, device=device)
        
        embedding_dim = model.get_sentence_embedding_dimension()
        self.logger.info(f"Model loaded. Embedding dimension: {embedding_dim}")
        return model
    
    def embed_text(self, texts: List[str]) -> np.ndarray:
        """
        Generate embeddings for a batch of texts.
        
        Args:
            texts: List of text strings
            
        Returns:
            numpy array of shape (len(texts), embedding_dim)
        """
        if not texts:
            return np.array([])
        
        # Generate embeddings
        embeddings = self.model.encode(
            texts,
            batch_size=self.config.BATCH_SIZE,
            show_progress_bar=self.config.SHOW_PROGRESS,
            convert_to_numpy=True,
            normalize_embeddings=True  # Normalize for cosine similarity
        )
        
        return embeddings
    
    def embed_single(self, text: str) -> np.ndarray:
        """Embed a single text"""
        return self.model.encode(text, convert_to_numpy=True, normalize_embeddings=True)


# =====================================================================
# FIREBASE INTEGRATION
# =====================================================================

class FirebaseEmbeddingService:
    """Service to embed articles stored in Firebase"""
    
    def __init__(self, embedder: NewsEmbedder = None, config: EmbeddingConfig = None):
        self.config = config or EmbeddingConfig()
        self.embedder = embedder or NewsEmbedder(self.config)
        self.logger = logging.getLogger(__name__)
        self.db = get_db()
    
    def get_unembedded_articles(self, limit: Optional[int] = None) -> List[Dict]:
        """
        Fetch articles that haven't been embedded yet.
        
        Args:
            limit: Maximum number of articles to fetch (None = all)
            
        Returns:
            List of article dictionaries
        """
        self.logger.info("Fetching unembedded articles from Firebase...")
        
        col_ref = self.db.collection(COLLECTION_NAME)
        
        articles = []
        
        # Get all articles and filter in Python (more compatible)
        for doc in col_ref.stream():
            article_data = doc.to_dict()
            
            # Check if article is not embedded
            is_embedded = article_data.get(self.config.EMBEDDED_FLAG, False)
            
            if not is_embedded:
                articles.append({**article_data, 'id': doc.id})
                
                if limit and len(articles) >= limit:
                    break
        
        self.logger.info(f"Found {len(articles)} unembedded articles")
        return articles
    
    def get_all_articles(self, limit: Optional[int] = None) -> List[Dict]:
        """
        Fetch all articles from Firebase.
        
        Args:
            limit: Maximum number of articles to fetch
            
        Returns:
            List of article dictionaries
        """
        self.logger.info("Fetching all articles from Firebase...")
        
        col_ref = self.db.collection(COLLECTION_NAME)
        query = col_ref.order_by("timestamp", direction="DESCENDING")
        
        if limit:
            query = query.limit(limit)
        
        articles = []
        for doc in query.stream():
            articles.append({**doc.to_dict(), 'id': doc.id})
        
        self.logger.info(f"Fetched {len(articles)} articles")
        return articles
    
    def save_embeddings(self, embedded_articles: List[Dict[str, Any]]) -> int:
        """
        Save embeddings back to Firebase using very small batches to avoid timeouts.
        
        Args:
            embedded_articles: List of article dictionaries with embeddings
            
        Returns:
            Number of articles updated
        """
        if not embedded_articles:
            self.logger.warning("No embeddings to save")
            return 0

        self.logger.info(f"Saving {len(embedded_articles)} embeddings to Firebase...")
        
        col_ref = self.db.collection(COLLECTION_NAME)
        
        # Use VERY small batches to avoid timeout (25 embeddings per batch)
        # Each embedding is ~384-768 floats = 1.5-3KB per document
        SAFE_BATCH_SIZE = 25  # Reduced from 100 to 25
        saved_count = 0
        failed_count = 0
        
        # Process in smaller batches
        total_batches = (len(embedded_articles) + SAFE_BATCH_SIZE - 1) // SAFE_BATCH_SIZE
        
        for i in range(0, len(embedded_articles), SAFE_BATCH_SIZE):
            batch_articles = embedded_articles[i:i + SAFE_BATCH_SIZE]
            batch_num = (i // SAFE_BATCH_SIZE) + 1
            
            self.logger.info(f"Saving batch {batch_num}/{total_batches} ({len(batch_articles)} embeddings)...")
            
            batch = self.db.batch()
            batch_ops = 0
            
            for article in batch_articles:
                try:
                    content_hash = article.get('content_hash')
                    if not content_hash:
                        self.logger.warning("Article missing content_hash, skipping")
                        continue
                    
                    doc_ref = col_ref.document(content_hash)
                    
                    # Prepare update data - ONLY embedding fields
                    update_data = {
                        self.config.EMBEDDING_FIELD: article['embedding'],
                        self.config.EMBEDDED_FLAG: True
                    }
                    
                    batch.update(doc_ref, update_data)
                    batch_ops += 1
                    
                except Exception as e:
                    self.logger.error(f"Failed to prepare embedding for {content_hash}: {e}")
                    failed_count += 1
            
            # Commit this batch with retry logic and delay between batches
            if batch_ops > 0:
                for attempt in range(self.config.MAX_RETRIES):
                    try:
                        batch.commit()
                        saved_count += batch_ops
                        self.logger.info(f"✓ Batch {batch_num}/{total_batches} committed ({batch_ops} embeddings)")
                        
                        # Add small delay between batches to avoid rate limiting
                        if batch_num < total_batches:
                            time.sleep(0.5)
                        
                        break
                        
                    except Exception as e:
                        error_msg = str(e)
                        
                        if attempt < self.config.MAX_RETRIES - 1:
                            wait_time = (attempt + 1) * self.config.RETRY_BACKOFF
                            self.logger.warning(
                                f"Batch commit failed (attempt {attempt + 1}/{self.config.MAX_RETRIES}), "
                                f"retrying in {wait_time}s... Error: {error_msg}"
                            )
                            time.sleep(wait_time)
                        else:
                            self.logger.error(
                                f"Failed to commit batch {batch_num} after {self.config.MAX_RETRIES} attempts: {error_msg}"
                            )
                            failed_count += batch_ops
        
        self.logger.info(f"Embedding save complete: {saved_count} saved, {failed_count} failed")
        return saved_count
    
    def embed_all_articles(self, 
                          limit: Optional[int] = None,
                          skip_embedded: bool = True) -> Tuple[int, int]:
        """
        Main method: Embed all articles in Firebase.
        
        Args:
            limit: Maximum number of articles to process
            skip_embedded: If True, only process unembedded articles
            
        Returns:
            Tuple of (articles_processed, articles_saved)
        """
        self.logger.info("=" * 70)
        self.logger.info("EMBEDDING PIPELINE - Starting")
        self.logger.info("=" * 70)
        
        start_time = time.time()
        
        # Fetch articles
        if skip_embedded:
            articles = self.get_unembedded_articles(limit)
        else:
            articles = self.get_all_articles(limit)
        
        if not articles:
            self.logger.info("No articles to embed")
            return 0, 0
        
        # Process in batches
        embedded_articles = []
        batch_size = self.config.BATCH_SIZE
        total_batches = (len(articles) + batch_size - 1) // batch_size
        
        for i in range(0, len(articles), batch_size):
            batch = articles[i:i + batch_size]
            batch_num = (i // batch_size) + 1
            
            self.logger.info(f"Processing batch {batch_num}/{total_batches}")
            
            # Extract texts
            texts = [article.get('text', '') for article in batch]
            
            # Generate embeddings
            embeddings = self.embedder.embed_text(texts)
            
            # Prepare articles with embeddings for Firestore
            for article, embedding in zip(batch, embeddings):
                embedded_article = {
                    'content_hash': article.get('content_hash'),
                    'embedding': embedding.tolist(),  # Convert numpy to list
                    'source': article.get('source', 'unknown'),
                    'timestamp': article.get('timestamp', '')
                }
                embedded_articles.append(embedded_article)
        
        # Save to Firebase in small batches
        saved_count = self.save_embeddings(embedded_articles)
        
        elapsed = time.time() - start_time
        self.logger.info("=" * 70)
        self.logger.info(f"EMBEDDING PIPELINE - Complete")
        self.logger.info(f"  Processed: {len(articles)} articles")
        self.logger.info(f"  Saved: {saved_count} embeddings")
        self.logger.info(f"  Failed: {len(articles) - saved_count} embeddings")
        self.logger.info(f"  Time: {elapsed:.1f}s ({len(articles)/elapsed:.1f} articles/sec)")
        self.logger.info("=" * 70)
        
        return len(articles), saved_count


# =====================================================================
# UTILITY FUNCTIONS
# =====================================================================

def get_embedding_stats() -> Dict:
    """Get statistics about embedded articles"""
    db = get_db()
    col_ref = db.collection(COLLECTION_NAME)
    
    total = 0
    embedded = 0
    
    # Count by iterating (more compatible)
    for doc in col_ref.stream():
        total += 1
        data = doc.to_dict()
        if data.get('is_embedded', False):
            embedded += 1
    
    return {
        'total_count': total,
        'embedded_count': embedded,
        'unembedded_count': total - embedded,
        'embedding_coverage': f"{(embedded/total*100):.1f}%" if total > 0 else "0%"
    }


def embed_new_article(text: str, source: str = "manual") -> np.ndarray:
    """
    Utility function to embed a single article.
    Useful for real-time embedding of new articles.
    
    Args:
        text: Article text
        source: Source identifier
        
    Returns:
        Embedding vector (numpy array)
    """
    embedder = NewsEmbedder()
    return embedder.embed_single(text)


# =====================================================================
# CLI INTERFACE
# =====================================================================

def main():
    """Command-line interface for embedding pipeline"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Generate embeddings for news articles in Firebase"
    )
    parser.add_argument(
        '--limit',
        type=int,
        default=None,
        help="Maximum number of articles to process"
    )
    parser.add_argument(
        '--all',
        action='store_true',
        help="Re-embed all articles (including already embedded)"
    )
    parser.add_argument(
        '--stats',
        action='store_true',
        help="Show embedding statistics and exit"
    )
    parser.add_argument(
        '--model',
        type=str,
        default="all-MiniLM-L6-v2",
        help="Sentence-transformer model name"
    )
    parser.add_argument(
        '--batch-size',
        type=int,
        default=100,
        help="Firestore batch size (default: 100)"
    )
    
    args = parser.parse_args()
    
    # Show stats
    if args.stats:
        stats = get_embedding_stats()
        print("\n" + "=" * 50)
        print("EMBEDDING STATISTICS")
        print("=" * 50)
        for key, value in stats.items():
            print(f"  {key}: {value}")
        print("=" * 50 + "\n")
        return
    
    # Configure
    config = EmbeddingConfig()
    config.MODEL_NAME = args.model
    config.FIRESTORE_BATCH_SIZE = args.batch_size
    
    # Run embedding pipeline
    service = FirebaseEmbeddingService(config=config)
    processed, saved = service.embed_all_articles(
        limit=args.limit,
        skip_embedded=not args.all
    )
    
    print(f"\n✓ Embedding complete: {saved}/{processed} articles embedded successfully")


if __name__ == "__main__":
    main()