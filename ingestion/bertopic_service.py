"""
BERTopic Service for Narrative Intelligence - Simplified Version

Uses BERTopic's built-in keyword-based topic labeling.
"""

import numpy as np
import logging
from bertopic import BERTopic
from umap import UMAP
from hdbscan import HDBSCAN
from sklearn.feature_extraction.text import CountVectorizer
from bertopic.representation import KeyBERTInspired
from sentence_transformers import SentenceTransformer
import torch
import random
from datetime import datetime, timezone, timedelta

# Pin seeds for reproducibility
np.random.seed(42)
random.seed(42)
torch.manual_seed(42)
if torch.cuda.is_available():
    torch.cuda.manual_seed_all(42)
import google.generativeai as genai
from supabase_client import get_supabase, update_article_topics, save_topic_metadata
from collect_news import Config

COLLECTION = "news_articles"
TOPIC_METADATA_COLLECTION = "topic_metadata"
logger = logging.getLogger(__name__)


def fetch_articles_and_embed(limit=None):
    """
    Fetch articles from Firebase and generate embeddings on-the-fly.
    
    Returns:
        texts: List of article texts
        embeddings: numpy array of embeddings
        ids: List of document IDs
        metadata: List of dicts with source_type, timestamp, source
        embedding_model: SentenceTransformer model (needed by BERTopic)
    """
    supabase = get_supabase()
    
    logger.info("Fetching articles from Supabase...")
    # Fetch articles where text is not null
    query = supabase.table(COLLECTION).select("*")
    if limit:
        query = query.limit(limit)
    
    response = query.execute()
    docs = response.data if response.data else []
    
    texts, ids, metadata = [], [], []
    
    for d in docs:
        text = d.get("text", "")
        if text.strip():
            texts.append(text)
            ids.append(d.get("content_hash"))
            metadata.append({
                "source_type": d.get("source_type", "institutional"),
                "timestamp": d.get("timestamp"),
                "source": d.get("source", ""),
                "publisher": d.get("publisher", ""),
                "upvotes": d.get("upvotes", 0),
                "num_comments": d.get("num_comments", 0)
            })
    
    logger.info(f"✓ Fetched {len(texts)} articles")
    
    if not texts:
        return [], np.array([]), [], [], None
    
    # Generate embeddings
    logger.info("Generating embeddings on-the-fly...")
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    logger.info(f"  Using device: {device}")
    
    embedding_model = SentenceTransformer("all-MiniLM-L6-v2", device=device)
    embeddings = embedding_model.encode(
        texts,
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True
    )
    
    logger.info(f"✓ Generated {len(embeddings)} embeddings")
    return texts, embeddings, ids, metadata, embedding_model


def build_model(n_documents=None, embedding_model=None):
    """Build BERTopic model optimized for finding topics in small datasets."""
    if n_documents is None:
        n_documents = 100
    
    logger.info(f"Building model for {n_documents} documents...")
    
    # Adaptive parameters
    if n_documents < 100:
        n_neighbors = 5
        n_components = 3
        min_cluster_size = 3
        min_samples = 2
    elif n_documents < 300:
        n_neighbors = 8
        n_components = 4
        min_cluster_size = 6
        min_samples = 3
    else:
        n_neighbors = 12
        n_components = 5
        min_cluster_size = 5
        min_samples = 3
    
    logger.info(f"  - UMAP neighbors: {n_neighbors}")
    logger.info(f"  - UMAP components: {n_components}")
    logger.info(f"  - Min cluster size: {min_cluster_size}")
    logger.info(f"  - Min samples: {min_samples}")
    
    umap_model = UMAP(
        n_neighbors=n_neighbors,
        n_components=n_components,
        min_dist=0.0,
        metric="cosine",
        random_state=42,
        low_memory=True,
        n_jobs=1  # Important: Parallel threads can introduce minor non-determinism
    )
    
    hdbscan_model = HDBSCAN(
        min_cluster_size=min_cluster_size,
        min_samples=min_samples,
        metric="euclidean",
        cluster_selection_method="eom",
        prediction_data=True,
        cluster_selection_epsilon=0.0
    )
    
    # Adaptive vectorizer
    if n_documents < 50:
        min_df = 1
        max_df = 1.0
        ngram_range = (1, 1)
        max_features = 1000
    elif n_documents < 100:
        min_df = 1
        max_df = 0.98
        ngram_range = (1, 2)
        max_features = 2000
    elif n_documents < 300:
        min_df = 2
        max_df = 0.95
        ngram_range = (1, 2)
        max_features = 3000
    else:
        min_df = 3
        max_df = 0.90
        ngram_range = (1, 2)
        max_features = 5000
    
    logger.info(f"  - Vectorizer min_df: {min_df}, max_df: {max_df}")
    
    vectorizer_model = CountVectorizer(
        stop_words="english",
        ngram_range=ngram_range,
        min_df=min_df,
        max_df=max_df,
        max_features=max_features
    )
    
    representation_model = KeyBERTInspired()
    
    model = BERTopic(
        embedding_model=embedding_model,
        umap_model=umap_model,
        hdbscan_model=hdbscan_model,
        vectorizer_model=vectorizer_model,
        representation_model=representation_model,
        calculate_probabilities=True,
        verbose=True,
        nr_topics=None,
        top_n_words=10,
        min_topic_size=min_cluster_size
    )
    
    return model


def generate_topic_label(topic_id, model, sample_articles=None):
    """
    Generate high-quality topic label using Gemini LLM.
    Falls back to keywords if Gemini is not configured or fails.
    """
    if topic_id == -1:
        return "Outliers (Diverse Topics)"
    
    # 1. Prepare keywords for fallback/context
    try:
        topic_words = model.get_topic(topic_id)
        if not topic_words:
            keyword_label = f"Topic {topic_id}"
        else:
            top_keywords = [word for word, score in topic_words[:3]]
            if len(top_keywords) >= 3:
                keyword_label = f"{top_keywords[0].title()}, {top_keywords[1].title()} & {top_keywords[2].title()}"
            else:
                keyword_label = ", ".join([k.title() for k in top_keywords])
    except:
        keyword_label = f"Topic {topic_id}"

    # 2. Try Gemini Labeling
    api_key = getattr(Config, "GEMINI_API_KEY", None)
    if not api_key or api_key == "YOUR_GEMINI_API_KEY_HERE":
        logger.debug(f"Gemini API key not configured, using keyword label for topic {topic_id}")
        return keyword_label

    try:
        genai.configure(api_key=api_key)
        # Use gemini-2.0-flash as it's fast and effective for labeling
        gemini_model = genai.GenerativeModel('gemini-2.0-flash')
        
        # Prepare content context
        context = f"Keywords: {keyword_label}\n"
        if sample_articles:
            context += "Sample Titles:\n"
            for art in sample_articles[:5]:
                context += f"- {art.get('title')}\n"
        
        prompt = f"""
        Analyze the following keywords and news titles belonging to a specific narrative cluster.
        Generate a concise, descriptive, and media-style label for this narrative (max 6 words).
        Provide only the label text, no prefixes like 'Label:' or 'Narrative:'.
        
        {context}
        """
        
        response = gemini_model.generate_content(prompt)
        llm_label = response.text.strip().strip('"').strip("'")
        
        if llm_label and len(llm_label) > 3:
            logger.info(f"  ✓ Gemini labeled Topic {topic_id}: {llm_label}")
            return llm_label
            
    except Exception as e:
        logger.warning(f"Gemini labeling failed for topic {topic_id}: {e}")
        
    return keyword_label


def detect_emerging_topics(topics, metadata, topic_labels, lag_threshold_hours=6):
    """
    Detect emerging topics by comparing when they first appear in social vs institutional sources.
    
    A topic is "emerging" if:
    - Social media discusses it BEFORE institutional news (social leads)
    - The lag is significant (> lag_threshold_hours)
    
    Args:
        topics: List of topic assignments
        metadata: List of dicts with source_type, timestamp
        topic_labels: Dict mapping topic_id to label
        lag_threshold_hours: Minimum hours social must lead to be "emerging"
        
    Returns:
        dict: Emergence analysis per topic
    """
    from collections import defaultdict
    
    # Group articles by topic
    topic_data = defaultdict(lambda: {"social": [], "institutional": []})
    
    for topic, meta in zip(topics, metadata):
        if topic == -1:  # Skip outliers
            continue
        
        source_type = meta.get("source_type")
        if source_type not in ["social", "institutional"]:
            source_type = "institutional"
        timestamp_str = meta.get("timestamp")
        
        if not timestamp_str:
            continue
        
        # Parse timestamp
        try:
            if isinstance(timestamp_str, str):
                # Handle ISO format
                ts = timestamp_str.replace('Z', '+00:00')
                if '+' not in ts and 'T' in ts:
                    ts = ts + '+00:00'
                timestamp = datetime.fromisoformat(ts)
            else:
                timestamp = timestamp_str
        except (ValueError, TypeError):
            continue
        
        topic_data[topic][source_type].append({
            "timestamp": timestamp,
            "source": meta.get("source", ""),
            "publisher": meta.get("publisher", ""),
            "upvotes": meta.get("upvotes", 0),
            "num_comments": meta.get("num_comments", 0)
        })
    
    # Analyze emergence for each topic
    emergence_signals = {}
    
    for topic_id, sources in topic_data.items():
        social_posts = sources["social"]
        news_articles = sources["institutional"]
        
        social_count = len(social_posts)
        news_count = len(news_articles)
        
        # Calculate engagement metrics
        total_upvotes = sum(p["upvotes"] for p in social_posts)
        total_comments = sum(p["num_comments"] for p in social_posts)
        avg_engagement = (total_upvotes + total_comments) / max(social_count, 1)
        
        # Get first appearance timestamps
        social_first = min((p["timestamp"] for p in social_posts), default=None) if social_posts else None
        news_first = min((a["timestamp"] for a in news_articles), default=None) if news_articles else None
        
        # Calculate lag
        lag_hours = None
        emergence_type = "unknown"
        
        if social_first and news_first:
            lag_seconds = (news_first - social_first).total_seconds()
            lag_hours = lag_seconds / 3600
            
            if lag_hours > lag_threshold_hours:
                emergence_type = "emerging"  # Social led significantly
            elif lag_hours < -lag_threshold_hours:
                emergence_type = "institutional_led"  # News led significantly
            else:
                emergence_type = "simultaneous"  # Nearly simultaneous
        elif social_first and not news_first:
            emergence_type = "social_only"  # Only on social media
        elif news_first and not social_first:
            emergence_type = "news_only"  # Only in news
            
        if social_count > 0:
            if avg_engagement > 100:
                emergence_type = f"viral_{emergence_type}" if emergence_type != "unknown" else "viral_social"
            elif social_count > news_count * 5 and news_count > 0:
                emergence_type = "high_buzz_ratio"
        
        # --- NEW: Temporal Velocity Logic ---
        now = datetime.now(timezone.utc)
        recent_window = timedelta(hours=3)
        
        recent_social = [p for p in social_posts if now - p["timestamp"] <= recent_window]
        recent_news = [a for a in news_articles if now - a["timestamp"] <= recent_window]
        
        recent_social_count = len(recent_social)
        recent_news_count = len(recent_news)
        
        # Velocity = What % of total activity happened in the last 3 hours?
        social_velocity = (recent_social_count / social_count) if social_count > 0 else 0
        news_velocity = (recent_news_count / news_count) if news_count > 0 else 0
        
        recent_engagement = sum(p["upvotes"] + p["num_comments"] for p in recent_social)
        engagement_velocity = (recent_engagement / (total_upvotes + total_comments)) if (total_upvotes + total_comments) > 0 else 0
        
        # Calculate Power Score (0-100)
        # Components: 
        # - Time Lag (30%)
        # - Volume Ratio (20%) 
        # - Engagement Intensity (20%)
        # - Velocity/Growth (30%)
        
        lag_score = min(max(lag_hours or 0, 0), 24) / 24 * 30 if lag_hours else 0
        volume_score = min(social_count / max(news_count * 2, 1), 1.0) * 20
        engagement_score = min(avg_engagement / 500, 1.0) * 20
        velocity_score = min((social_velocity + engagement_velocity) * 2, 1.0) * 30 # x2 because 3h is 1/8 of day, 0.5 is very high growth
        
        power_score = round(lag_score + volume_score + engagement_score + velocity_score, 1)
        
        emergence_signals[topic_id] = {
            "topic_label": topic_labels.get(topic_id, f"Topic {topic_id}"),
            "social_count": social_count,
            "news_count": news_count,
            "recent_social_count": recent_social_count,
            "recent_news_count": recent_news_count,
            "volume_ratio": round(social_count / max(news_count, 1), 2),
            "avg_engagement": round(avg_engagement, 1),
            "social_velocity": round(social_velocity, 2),
            "engagement_velocity": round(engagement_velocity, 2),
            "total_upvotes": total_upvotes,
            "total_comments": total_comments,
            "social_first": social_first.isoformat() if social_first else None,
            "news_first": news_first.isoformat() if news_first else None,
            "lag_hours": round(lag_hours, 1) if lag_hours is not None else None,
            "emergence_type": emergence_type,
            "power_score": power_score,
            "is_emerging": power_score > 35 or emergence_type in ["emerging", "social_only"]
        }
    
    return emergence_signals


def run_bertopic(limit=None):
    """
    Run BERTopic with on-the-fly embedding generation and emergence detection.
    
    Args:
        limit: Maximum number of articles to process (None = all)
        
    Returns:
        dict: Statistics about topics found including emergence signals
    """
    # Fetch articles and generate embeddings
    texts, embeddings, ids, metadata, embedding_model = fetch_articles_and_embed(limit)
    
    if not texts:
        raise RuntimeError("No articles found in Firebase.")
    
    if len(texts) < 10:
        raise RuntimeError(f"Insufficient articles. Found {len(texts)}, need at least 10.")
    
    logger.info(f"Starting BERTopic on {len(texts)} articles...")
    
    # Build and fit model
    model = build_model(n_documents=len(texts), embedding_model=embedding_model)
    
    logger.info("Fitting BERTopic model...")
    topics, probs = model.fit_transform(texts, embeddings)
    
    unique_topics = set(t for t in topics if t != -1)
    logger.info(f"Found {len(unique_topics)} topics")
    
    # Generate high-quality labels
    logger.info("Generating topic labels (Gemini AI + Keywords)...")
    topic_labels = {}
    
    # We need to temporarily save topics to Firestore or use in-memory titles to get samples
    # For efficiency, we'll build a quick mapping of topic -> titles
    topic_to_titles = {}
    for text, topic in zip(texts, topics):
        if topic not in topic_to_titles:
            topic_to_titles[topic] = []
        topic_to_titles[topic].append({"title": text.split('\n')[0][:200]}) # Approx title
    
    for topic_id in sorted(set(topics)):
        samples = topic_to_titles.get(topic_id, [])
        label = generate_topic_label(topic_id, model, sample_articles=samples)
        topic_labels[topic_id] = label
        logger.info(f"  Topic {topic_id}: {label}")
    
    # Calculate statistics
    topic_counts = {}
    for t in topics:
        topic_counts[t] = topic_counts.get(t, 0) + 1
    
    largest_topic_pct = max(topic_counts.values()) / len(topics) * 100
    
    # Store results in Supabase
    logger.info("Saving topic assignments and labels to Supabase...")
    
    topic_confidences = []
    topic_label_list = []
    embedding_list = []
    
    for prob, emb in zip(probs, embeddings):
        topic_confidences.append(float(np.max(prob)) if prob is not None else 0.0)
        embedding_list.append(emb.tolist())
    
    # Batch update articles
    update_article_topics(ids, topics, topic_confidences, embedding_list)
    logger.info("✓ Topic assignments and labels saved to Supabase")
    
    # Detect emerging topics
    logger.info("Analyzing topic emergence patterns...")
    emergence_signals = detect_emerging_topics(topics, metadata, topic_labels)
    
    emerging_count = sum(1 for e in emergence_signals.values() if e["is_emerging"])
    logger.info(f"✓ Found {emerging_count} emerging topics")
    
    metadata_to_save = []
    for topic_id, signal in emergence_signals.items():
        # Correctly sum social and news counts for total articles
        total_count = signal.get("social_count", 0) + signal.get("news_count", 0)
        
        metadata_to_save.append({
            "topic_id": int(topic_id),
            "label": signal.get("topic_label"),
            "summary": signal.get("summary", ""),
            "articles_count": total_count,
            "power_score": float(signal.get("power_score", 0.0)),
            "momentum": float(signal.get("momentum", 0.0)),
            "velocity": float(signal.get("velocity", 0.0)),
            "social_volume": int(signal.get("social_count", 0)),
            "institutional_volume": int(signal.get("news_count", 0)),
            "emergence_flag": signal.get("emergence_type", "stable"),
            "last_updated": datetime.now(timezone.utc).isoformat()
        })
    
    save_topic_metadata(metadata_to_save)
    
    # Statistics
    outlier_count = sum(1 for t in topics if t == -1)
    
    # Get keywords for each topic
    topic_keywords = {}
    for topic_id in sorted(set(topics)):
        if topic_id != -1:
            topic_words = model.get_topic(topic_id)
            if topic_words:
                topic_keywords[topic_id] = [word for word, score in topic_words[:5]]
    
    stats = {
        "documents": len(texts),
        "topics_found": len(unique_topics),
        "outliers": outlier_count,
        "outlier_ratio": round(outlier_count / len(topics), 3),
        "largest_topic_size": max(topic_counts.values()),
        "largest_topic_pct": round(largest_topic_pct, 1),
        "topic_distribution": {k: v for k, v in sorted(topic_counts.items())},
        "topic_labels": topic_labels,
        "topic_keywords": topic_keywords,
        "emergence_signals": emergence_signals,
        "emerging_topics_count": emerging_count
    }
    
    logger.info(f"✓ BERTopic Results:")
    logger.info(f"  - Documents: {stats['documents']}")
    logger.info(f"  - Topics found: {stats['topics_found']}")
    logger.info(f"  - Outliers: {stats['outliers']} ({stats['outlier_ratio']*100:.1f}%)")
    logger.info(f"  - Emerging topics: {emerging_count}")
    
    return stats


def get_topic_summary():
    """Get topic distribution with labels from Supabase."""
    supabase = get_supabase()
    
    try:
        # Fetch all articles with a topic assignment
        response = supabase.table(COLLECTION).select("topic, topic_label").not_.is_("topic", "null").execute()
        docs = response.data if response.data else []
    except Exception as e:
        logger.error(f"Supabase summary query failed: {e}")
        docs = []
    
    summary = {}
    topic_labels = {}
    
    for d in docs:
        t = d.get("topic")
        label = d.get("topic_label", f"Topic {t}")
        
        if t is not None:
            summary[t] = summary.get(t, 0) + 1
            topic_labels[t] = label
    
    return {
        "counts": summary,
        "labels": topic_labels
    }


def get_topic_details(topic_id, limit=5):
    """Get sample articles and statistics for a specific topic from Supabase."""
    supabase = get_supabase()
    
    try:
        response = supabase.table(COLLECTION)\
            .select("*")\
            .eq("topic", topic_id)\
            .order("topic_confidence", desc=True)\
            .limit(limit)\
            .execute()
        docs = response.data if response.data else []
    except Exception as e:
        logger.error(f"Supabase topic details query failed: {e}")
        docs = []
    
    samples = []
    confidences = []
    topic_label = None
    
    for d in docs:
        if topic_label is None:
            topic_label = d.get("topic_label", f"Topic {topic_id}")
        
        samples.append({
            "id": d.get("content_hash"),
            "title": d.get("title", "Untitled"),
            "text_preview": d.get("text", "")[:200] + "...",
            "confidence": d.get("topic_confidence"),
            "source": d.get("source")
        })
        
        if d.get("topic_confidence"):
            confidences.append(d["topic_confidence"])
    
    return {
        "topic_id": topic_id,
        "topic_label": topic_label,
        "sample_count": len(samples),
        "samples": samples,
        "avg_confidence": round(np.mean(confidences), 3) if confidences else None,
        "min_confidence": round(min(confidences), 3) if confidences else None,
        "max_confidence": round(max(confidences), 3) if confidences else None
    }


def get_emerging_topics(article_limit=3):
    """Get all topics flagged as emerging from Supabase, with sample articles."""
    from supabase_client import get_topic_metadata
    
    # In Supabase/SQL version, we filter in memory or we could update the SQL client
    # For now, get all and filter to maintain similarity with the Firestore logic
    all_metadata = get_topic_metadata()
    
    emerging = []
    for data in all_metadata:
        # Inclusive filter: any topic with significant power or an emergence flag
        power_score = data.get("power_score") or 0.0
        flag = (data.get("emergence_flag") or "").lower()
        
        if power_score > 30 or (flag and flag not in ["stable", "outlier", "unknown"]):
            topic_id = data.get("topic_id")
            
            # Fetch sample articles for this emerging topic
            details = get_topic_details(topic_id, limit=article_limit)
            data["articles"] = details.get("samples", [])
            data["is_emerging"] = True
            
            emerging.append(data)
    
    # Sort by Power Score (highest power = most emerging/viral)
    emerging.sort(key=lambda x: x.get("power_score") or 0, reverse=True)
    return emerging


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s'
    )
    
    try:
        print("\n" + "="*70)
        print("RUNNING BERTOPIC - TOPIC MODELING + EMERGENCE DETECTION")
        print("="*70 + "\n")
        
        stats = run_bertopic(limit=None)
        
        print("\n" + "="*70)
        print("BERTOPIC RESULTS")
        print("="*70)
        print(f"Documents processed: {stats['documents']}")
        print(f"Topics found: {stats['topics_found']}")
        print(f"Outliers: {stats['outliers']} ({stats['outlier_ratio']*100:.1f}%)")
        print(f"Emerging topics: {stats['emerging_topics_count']}")
        
        print("\n" + "="*70)
        print("DISCOVERED TOPICS")
        print("="*70 + "\n")
        
        for topic_id, label in sorted(stats['topic_labels'].items()):
            if topic_id == -1:
                continue
            count = stats['topic_distribution'].get(topic_id, 0)
            pct = count / stats['documents'] * 100
            print(f"Topic {topic_id}: {label}")
            print(f"  📊 {count} articles ({pct:.1f}%)")
            
            # Print top keywords
            if 'topic_keywords' in stats and topic_id in stats['topic_keywords']:
                keywords = stats['topic_keywords'][topic_id]
                print(f"  🔑 Keywords: {', '.join(keywords)}")
            
            # Print emergence info
            if 'emergence_signals' in stats and topic_id in stats['emergence_signals']:
                e = stats['emergence_signals'][topic_id]
                print(f"  📱 Social: {e['social_count']} | 📰 News: {e['news_count']} | Ratio: {e['volume_ratio']}")
                print(f"  🔥 Engagement: {e['avg_engagement']} (avg) | ⚡ Power Score: {e['power_score']}")
                print(f"  📈 Velocity: Social {int(e['social_velocity']*100)}% | Engage {int(e['engagement_velocity']*100)}% (last 3h)")
                if e['lag_hours'] is not None:
                    if e['lag_hours'] > 0:
                        print(f"  ⏱️  Social led by {e['lag_hours']:.1f}h")
                    else:
                        print(f"  ⏱️  News led by {abs(e['lag_hours']):.1f}h")
                if e['is_emerging']:
                    print(f"  🚀 EMERGING TOPIC")
                print(f"  📋 Type: {e['emergence_type']}")
            print()
        
        outlier_count = stats['topic_distribution'].get(-1, 0)
        if outlier_count > 0:
            outlier_pct = outlier_count / stats['documents'] * 100
            print(f"Topic -1: {stats['topic_labels'].get(-1, 'Outliers')}")
            print(f"  📊 {outlier_count} articles ({outlier_pct:.1f}%)\n")
        
        # Emergence Summary
        if stats.get('emergence_signals'):
            print("="*70)
            print("🚀 EMERGING TOPICS SUMMARY")
            print("="*70 + "\n")
            
            emerging = [
                (tid, e) for tid, e in stats['emergence_signals'].items() 
                if e['is_emerging']
            ]
            
            if emerging:
                for topic_id, e in sorted(emerging, key=lambda x: x[1].get('power_score') or 0, reverse=True):
                    print(f"Topic {topic_id}: {e['topic_label']}")
                    print(f"  Power Score: {e['power_score']} ⚡")
                    print(f"  Growth: Social +{int(e['social_velocity']*100)}% | Engage +{int(e['engagement_velocity']*100)}% (last 3h)")
                    print(f"  Social: {e['social_count']} posts | News: {e['news_count']} articles")
                    if e['lag_hours']:
                        print(f"  Social led by {e['lag_hours']:.1f} hours")
                    elif e['emergence_type'].endswith('social_only'):
                        print(f"  ⚠️  Social-only (not yet in news)")
                    
                    if e.get('articles'):
                        print(f"  📖 Sample Articles:")
                        for art in e['articles']:
                            print(f"    - {art['title']} [{art['source']}]")
                    print()
            else:
                print("No emerging topics detected in this batch.\n")
        
        print("="*70)
        print("✅ Done!")
        print("="*70)
        
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)