import numpy as np
import logging
from bertopic import BERTopic
from umap import UMAP
from hdbscan import HDBSCAN
from sklearn.feature_extraction.text import CountVectorizer
from bertopic.representation import KeyBERTInspired
import time
from datetime import datetime, timezone, timedelta
from collections import defaultdict

import requests
import json
import re

logger = logging.getLogger(__name__)

def clean_text(text, source_type="institutional"):
    """Remove boilerplate and repetitive noise from text before clustering"""
    if not text:
        return ""
        
    # Remove boilerplate titles for comments/social posts
    # e.g., "Comment on video ...", "Comment on r/stocks post ..."
    text = re.sub(r'Comment on (video|r/\w+|post) [\w-]+', '', text, flags=re.IGNORECASE)
    
    # Remove metadata tags like [CORE_SILVER CONTEXT]
    text = re.sub(r'\[[A-Z_]+ CONTEXT\]', '', text)
    
    # Remove excessive punctuation and special chars
    text = text.replace('"', '').replace('*', '').replace('#', '')
    
    # Remove generic filler words often found in noise clusters
    generic_noise = r'\b(today|video|post|comment|thanks|lol|just|like|think|really)\b'
    if source_type != "institutional":
        text = re.sub(generic_noise, '', text, flags=re.IGNORECASE)
        
    # Clean up whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    return text

_embedding_model = None

def get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer
        import torch
        device = 'cuda' if torch.cuda.is_available() else 'cpu'
        logger.info(f"Loading embedding model on {device}...")
        _embedding_model = SentenceTransformer("all-MiniLM-L6-v2", device=device)
    return _embedding_model

_ollama_model = "llama3.2"

def query_ollama(prompt, model=_ollama_model):
    """Simple wrapper for Ollama generate API"""
    try:
        url = "http://localhost:11434/api/generate"
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False
        }
        response = requests.post(url, json=payload, timeout=90)
        response.raise_for_status()
        return response.json().get("response", "").strip()
    except Exception as e:
        logger.warning(f"Ollama query failed: {e}")
        return None

def fetch_articles_and_embed(limit=None):
    from supabase_client import get_supabase
    
    supabase = get_supabase()
    columns = "text, content_hash, source_type, timestamp, source, publisher, upvotes, num_comments"
    
    logger.info("Fetching articles from Supabase...")
    
    all_docs = []
    batch_size = 500
    offset = 0
    max_retries = 3
    
    while True:
        range_end = offset + batch_size - 1
        if limit and range_end >= limit:
            range_end = limit - 1
        
        for attempt in range(max_retries):
            try:
                query = (supabase.table("news_articles")
                        .select(columns)
                        .order("timestamp", desc=True)
                        .range(offset, range_end))
                
                response = query.execute()
                batch_data = response.data if response.data else []
                all_docs.extend(batch_data)
                
                logger.info(f"  ✓ Batch {offset}-{range_end}: {len(batch_data)} items (total: {len(all_docs)})")
                break
                
            except Exception as e:
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt
                    logger.warning(f"  ⚠ Batch failed (attempt {attempt+1}/{max_retries}): {e}")
                    time.sleep(wait_time)
                else:
                    logger.error(f"  ✗ Batch failed after {max_retries} attempts")
                    raise
        
        if limit and len(all_docs) >= limit:
            all_docs = all_docs[:limit]
            break
            
        if len(batch_data) < batch_size:
            break
            
        offset += batch_size
        
        if len(all_docs) > 100000:
            logger.warning(f"  ⚠ Safety limit reached")
            break

    texts, ids, metadata = [], [], []
    source_counts = {"institutional": 0, "social": 0, "comment": 0}
    
    for d in all_docs:
        raw_text = d.get("text", "")
        source_type = d.get("source_type", "institutional")
        cleaned = clean_text(raw_text, source_type)
        
        if cleaned and len(cleaned) > 20:
            texts.append(cleaned)
            ids.append(d.get("content_hash"))
            
            source_type = d.get("source_type", "institutional")
            source_counts[source_type] = source_counts.get(source_type, 0) + 1
            
            metadata.append({
                "source_type": source_type,
                "timestamp": d.get("timestamp"),
                "source": d.get("source", ""),
                "publisher": d.get("publisher", ""),
                "author": d.get("author", ""),
                "parent_id": d.get("parent_id"),
                "upvotes": d.get("upvotes", 0),
                "num_comments": d.get("num_comments", 0)
            })
    
    logger.info(f"✓ Fetched {len(texts)} articles: {source_counts['institutional']} inst | {source_counts['social']} social | {source_counts['comment']} comments")
    
    if not texts:
        return [], np.array([]), [], [], None
    
    logger.info("Generating embeddings...")
    embedding_model = get_embedding_model()
    
    embeddings_list = []
    embed_batch_size = 64
    
    for i in range(0, len(texts), embed_batch_size):
        batch_texts = texts[i:i + embed_batch_size]
        batch_embeddings = embedding_model.encode(
            batch_texts,
            batch_size=64,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True
        )
        embeddings_list.append(batch_embeddings)
        
        if (i + embed_batch_size) % 320 == 0:
            logger.info(f"  Embedded {min(i + embed_batch_size, len(texts))}/{len(texts)} documents")
    
    embeddings = np.vstack(embeddings_list)
    logger.info(f"✓ Generated {len(embeddings)} embeddings")
    
    return texts, embeddings, ids, metadata, embedding_model

def build_model(n_documents=None, embedding_model=None):
    if n_documents is None:
        n_documents = 100
    
    logger.info(f"Building model for {n_documents} documents...")
    
    if n_documents < 200:
        n_neighbors, n_components, min_cluster_size, min_samples = 10, 5, 5, 2
        min_df, max_df, ngram_range, max_features = 1, 1.0, (1, 1), 1000
    elif n_documents < 500:
        n_neighbors, n_components, min_cluster_size, min_samples = 15, 5, 10, 5
        min_df, max_df, ngram_range, max_features = 1, 0.95, (1, 2), 3000
    elif n_documents < 2000:
        n_neighbors, n_components, min_cluster_size, min_samples = 20, 10, 15, 8
        min_df, max_df, ngram_range, max_features = 2, 0.90, (1, 2), 5000
    else:
        n_neighbors, n_components, min_cluster_size, min_samples = 25, 10, 25, 10
        min_df, max_df, ngram_range, max_features = 2, 0.85, (1, 2), 10000
    
    umap_model = UMAP(
        n_neighbors=n_neighbors,
        n_components=n_components,
        min_dist=0.0,
        metric="cosine",
        random_state=42,
        low_memory=True,
        n_jobs=1
    )
    
    hdbscan_model = HDBSCAN(
        min_cluster_size=min_cluster_size,
        min_samples=min_samples,
        metric="euclidean",
        cluster_selection_method="eom",
        prediction_data=True
    )
    
    # Enhanced stopwords and noise filtering for vectorizer
    vectorizer_model = CountVectorizer(
        stop_words="english",
        ngram_range=ngram_range,
        min_df=min_df,
        max_df=max_df,
        max_features=max_features,
        token_pattern=r"(?u)\b[a-zA-Z]{3,}\b" # Ignore numbers and very short words
    )
    
    model = BERTopic(
        embedding_model=embedding_model,
        umap_model=umap_model,
        hdbscan_model=hdbscan_model,
        vectorizer_model=vectorizer_model,
        representation_model=KeyBERTInspired(),
        calculate_probabilities=True,
        verbose=True,
        nr_topics="auto",
        top_n_words=10,
        min_topic_size=min_cluster_size
    )
    
    return model

def generate_topic_label_with_llm(topic_id, model, sample_articles=None):
    if topic_id == -1:
        return "Outliers (Diverse Topics)"
    
    if sample_articles:
        try:
            titles = [a.get('title', '') for a in sample_articles[:15]]
            titles_text = "\n".join([f"{i+1}. {t[:150]}" for i, t in enumerate(titles) if t])
            
            prompt = f"""[INST] You are a professional news editor. Analyze these titles and create ONE concise 3-5 word headline that covers the main theme.
Rules:
- NO numbering, NO list, NO preamble.
- Return ONLY the text of the label.
- Max 50 characters.

Titles:
{titles_text}
[/INST]

Label:"""
            
            label = query_ollama(prompt)
            if label:
                label = label.replace('"', '').replace('*', '').replace('\n', ' ')
                # Noise check: if label is just meta-talk, try again or return fallback
                noise_tokens = ["comment", "video", "post", "title", "analyzing", "titles", "topic"]
                if any(nt.lower() in label.lower() for nt in noise_tokens) and len(label.split()) < 3:
                     logger.warning(f"Ollama generated noisy label: {label}")
                elif 5 < len(label) < 60:
                    return label
        except Exception as e:
            logger.warning(f"Ollama label failed: {e}")

    try:
        topic_words = model.get_topic(topic_id)
        if not topic_words:
            return f"Topic {topic_id}"
        top_keywords = [word for word, score in topic_words[:3]]
        if len(top_keywords) >= 3:
            return f"{top_keywords[0].title()}, {top_keywords[1].title()} & {top_keywords[2].title()}"
        return ", ".join([k.title() for k in top_keywords])
    except:
        return f"Topic {topic_id}"

def generate_topic_narrative_with_llm(topic_id, model, texts, topics, metadata, topic_label):
    if topic_id == -1:
        return "A diverse collection of items that don't fit into specific narrative patterns."
    
    topic_articles = []
    for text, topic, meta in zip(texts, topics, metadata):
        if topic == topic_id:
            source_type = meta.get("source_type", "institutional")
            if source_type == "comment":
                title = f"Comment: {text[:100]}..."
            else:
                lines = text.split('\n')
                title = lines[0][:200] if lines else text[:200]
            
            topic_articles.append({
                "title": title,
                "text": text,
                "source_type": source_type,
                "publisher": meta.get("publisher", ""),
                "upvotes": meta.get("upvotes", 0),
                "author": meta.get("author", "")
            })
    
    if not topic_articles:
        return "No articles found for this topic cluster."
    
    try:
        institutional = [a for a in topic_articles if a['source_type'] == 'institutional']
        social_and_comments = [a for a in topic_articles if a['source_type'] in ['social', 'comment']]
        
        news_samples = [a['text'][:800] for a in institutional[:5]]
        social_samples = [a['text'][:500] for a in social_and_comments[:8]]
        
        context_parts = []
        if news_samples:
            context_parts.append("NEWS:\n" + "\n---\n".join(news_samples))
        if social_samples:
            context_parts.append("COMMUNITY:\n" + "\n---\n".join(social_samples))
        
        context = "\n\n".join(context_parts)
        
        prompt = f"""[INST] You are a friendly neighbors who is great at explaining news. Tell me the story of this topic: '{topic_label}'.

Explain it in two simple paragraphs so even a layman can understand.
Paragraph 1: Start with "Here's the gist:" and explain what's happening in clear, simple words.
Paragraph 2: Explain why this matters to an average person and what people are saying about it.

Rules:
- NO jargon. NO complex financial terms.
- Use a helpful, conversational tone.
- Return ONLY the two-paragraph story.

{context}
[/INST]

Story:"""
        
        summary = query_ollama(prompt)
        if summary:
            return summary.replace('*', '')
    except Exception as e:
        logger.warning(f"Ollama summary failed for topic {topic_id}: {e}")

    try:
        topic_words = model.get_topic(topic_id)
        keywords = [word for word, score in topic_words[:5]] if topic_words else []
    except:
        keywords = []
    
    comments = [a for a in topic_articles if a["source_type"] == "comment"]
    social_posts = [a for a in topic_articles if a["source_type"] == "social"]
    institutional = [a for a in topic_articles if a["source_type"] == "institutional"]
    
    keyword_str = ", ".join(keywords[:3]) if keywords else "various themes"
    summary = f"'{topic_label}' cluster has {len(topic_articles)} items focused on {keyword_str}."
    
    if institutional and (social_posts or comments):
        community_items = len(social_posts) + len(comments)
        ratio = community_items / len(institutional)
        if ratio > 2:
            summary += f" Community engagement is {ratio:.1f}x higher than news coverage."
    
    if comments:
        top_comment = sorted(comments, key=lambda x: x["upvotes"], reverse=True)[0]
        snippet = top_comment["text"][:150].strip()
        author = top_comment.get("author", "user")
        summary += f' Top comment from {author}: "{snippet}..."'
    
    return summary

def detect_emerging_topics(topics, metadata, topic_labels, lag_threshold_hours=6):
    topic_data = defaultdict(lambda: {"social": [], "institutional": []})
    
    for topic, meta in zip(topics, metadata):
        if topic == -1:
            continue
        
        stype = meta.get("source_type", "institutional")
        if stype == "comment":
            stype = "social"
        elif stype not in ["social", "institutional"]:
            stype = "institutional"
            
        timestamp_str = meta.get("timestamp")
        if not timestamp_str:
            continue
        
        try:
            if isinstance(timestamp_str, str):
                ts = timestamp_str.replace('Z', '+00:00')
                if '+' not in ts and 'T' in ts:
                    ts = ts + '+00:00'
                timestamp = datetime.fromisoformat(ts)
            else:
                timestamp = timestamp_str
        except (ValueError, TypeError):
            continue
        
        topic_data[topic][stype].append({
            "timestamp": timestamp,
            "source": meta.get("source", ""),
            "publisher": meta.get("publisher", ""),
            "upvotes": meta.get("upvotes", 0),
            "num_comments": meta.get("num_comments", 0)
        })
    
    emergence_signals = {}
    now = datetime.now(timezone.utc)
    recent_window = timedelta(hours=3)
    
    for topic_id, sources in topic_data.items():
        social_posts = sources["social"]
        news_articles = sources["institutional"]
        
        social_count = len(social_posts)
        news_count = len(news_articles)
        
        total_upvotes = sum(p["upvotes"] for p in social_posts)
        total_comments = sum(p["num_comments"] for p in social_posts)
        avg_engagement = (total_upvotes + total_comments) / max(social_count, 1)
        
        social_first = min((p["timestamp"] for p in social_posts), default=None) if social_posts else None
        news_first = min((a["timestamp"] for a in news_articles), default=None) if news_articles else None
        
        lag_hours = None
        emergence_type = "unknown"
        
        if social_first and news_first:
            lag_seconds = (news_first - social_first).total_seconds()
            lag_hours = lag_seconds / 3600
            
            if lag_hours > lag_threshold_hours:
                emergence_type = "emerging"
            elif lag_hours < -lag_threshold_hours:
                emergence_type = "institutional_led"
            else:
                emergence_type = "simultaneous"
        elif social_first and not news_first:
            emergence_type = "social_only"
        elif news_first and not social_first:
            emergence_type = "news_only"
            
        if social_count > 0:
            if avg_engagement > 100:
                emergence_type = f"viral_{emergence_type}" if emergence_type != "unknown" else "viral_social"
            elif social_count > news_count * 5 and news_count > 0:
                emergence_type = "high_buzz_ratio"
        
        recent_social = [p for p in social_posts if now - p["timestamp"] <= recent_window]
        recent_news = [a for a in news_articles if now - a["timestamp"] <= recent_window]
        
        social_velocity = (len(recent_social) / social_count) if social_count > 0 else 0
        
        recent_engagement = sum(p["upvotes"] + p["num_comments"] for p in recent_social)
        engagement_velocity = (recent_engagement / (total_upvotes + total_comments)) if (total_upvotes + total_comments) > 0 else 0
        
        lag_score = min(max(lag_hours or 0, 0), 24) / 24 * 30 if lag_hours else 0
        volume_score = min(social_count / max(news_count * 2, 1), 1.0) * 20
        engagement_score = min(avg_engagement / 500, 1.0) * 20
        velocity_score = min((social_velocity + engagement_velocity) * 2, 1.0) * 30
        
        power_score = round(lag_score + volume_score + engagement_score + velocity_score, 1)
        
        emergence_signals[topic_id] = {
            "topic_label": topic_labels.get(topic_id, f"Topic {topic_id}"),
            "social_count": social_count,
            "news_count": news_count,
            "recent_social_count": len(recent_social),
            "recent_news_count": len(recent_news),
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
    from supabase_client import update_article_topics, save_topic_metadata
    
    texts, embeddings, ids, metadata, embedding_model = fetch_articles_and_embed(limit)
    
    if not texts:
        raise RuntimeError("No articles found in database.")
    
    if len(texts) < 10:
        raise RuntimeError(f"Insufficient articles. Found {len(texts)}, need at least 10.")
    
    source_counts = {"institutional": 0, "social": 0, "comment": 0}
    for meta in metadata:
        stype = meta.get("source_type", "institutional")
        source_counts[stype] = source_counts.get(stype, 0) + 1
    
    logger.info(f"Starting BERTopic on {len(texts)} articles")
    
    # Identify institutional (news) vs non-institutional (social/comment)
    news_indices = [i for i, m in enumerate(metadata) if m.get("source_type") == "institutional"]
    social_indices = [i for i, m in enumerate(metadata) if m.get("source_type") != "institutional"]
    
    if news_indices and len(news_indices) > 30:
        logger.info(f"Using {len(news_indices)} news articles as centroids...")
        model = build_model(n_documents=len(news_indices), embedding_model=embedding_model)
        
        news_texts = [texts[i] for i in news_indices]
        news_embeddings = embeddings[news_indices]
        
        # Fit on news only to establish centroids
        logger.info("Fitting model on news articles...")
        topics_news, probs_news = model.fit_transform(news_texts, news_embeddings)
        
        # Transform social/comments to map them to news clusters
        logger.info(f"Mapping {len(social_indices)} social items to news centroids...")
        social_texts = [texts[i] for i in social_indices]
        social_embeddings = embeddings[social_indices]
        topics_social, probs_social = model.transform(social_texts, social_embeddings)
        
        # Reassemble results in original order
        topics = [0] * len(texts)
        if probs_news is not None:
            probs = np.zeros((len(texts), probs_news.shape[1])) if len(probs_news.shape) > 1 else [0.0] * len(texts)
        else:
            probs = [None] * len(texts)
            
        for i, idx in enumerate(news_indices):
            topics[idx] = topics_news[i]
            if probs_news is not None:
                probs[idx] = probs_news[i]
            
        for i, idx in enumerate(social_indices):
            topics[idx] = topics_social[i]
            if probs_social is not None:
                probs[idx] = probs_social[i]
        
    else:
        logger.info("Fitting on all documents (standard mode because of insufficient news)...")
        model = build_model(n_documents=len(texts), embedding_model=embedding_model)
        topics, probs = model.fit_transform(texts, embeddings)
    
    unique_topics = set(t for t in topics if t != -1)
    logger.info(f"Found {len(unique_topics)} topics")
    
    topic_composition = defaultdict(lambda: {"institutional": 0, "social": 0, "comment": 0})
    for topic, meta in zip(topics, metadata):
        stype = meta.get("source_type", "institutional")
        topic_composition[topic][stype] += 1
    
    logger.info("Generating topic labels with LLM...")
    topic_labels = {}
    
    topic_to_titles = {}
    for text, topic in zip(texts, topics):
        if topic not in topic_to_titles:
            topic_to_titles[topic] = []
        topic_to_titles[topic].append({"title": text.split('\n')[0][:200]})
    
    for topic_id in sorted(set(topics)):
        samples = topic_to_titles.get(topic_id, [])
        label = generate_topic_label_with_llm(topic_id, model, sample_articles=samples)
        topic_labels[topic_id] = label
        logger.info(f"  Topic {topic_id}: {label}")
    
    topic_counts = {}
    for t in topics:
        topic_counts[t] = topic_counts.get(t, 0) + 1
    
    logger.info("Saving topic assignments to Supabase...")
    
    topic_confidences = []
    embedding_list = []
    
    for prob, emb in zip(probs, embeddings):
        topic_confidences.append(float(np.max(prob)) if prob is not None else 0.0)
        embedding_list.append(emb.tolist())
    
    update_article_topics(ids, topics, topic_confidences, embedding_list)
    logger.info("✓ Topic assignments saved")
    
    logger.info("Analyzing emergence patterns...")
    emergence_signals = detect_emerging_topics(topics, metadata, topic_labels)
    
    emerging_count = sum(1 for e in emergence_signals.values() if e["is_emerging"])
    logger.info(f"✓ Found {emerging_count} emerging topics")
    
    logger.info("Generating LLM narratives...")
    
    topic_summaries = {}
    for topic_id in sorted(set(topics)):
        summary = generate_topic_narrative_with_llm(
            topic_id, model, texts, topics, metadata, 
            topic_labels.get(topic_id, f"Topic {topic_id}")
        )
        topic_summaries[topic_id] = summary
    
    # 1. Prepare Metadata and Apply Quality Filters
    metadata_to_save = []
    topics_to_keep = set()
    
    for topic_id, signal in emergence_signals.items():
        if topic_id == -1: continue
        
        total_count = signal.get("social_count", 0) + signal.get("news_count", 0)
        summary = topic_summaries.get(topic_id, "")
        label = signal.get("topic_label", "").lower()
        
        # QUALITY FILTER: Discard noisy social-only topics
        if signal.get("news_count", 0) == 0:
             is_template = "focused on" in summary.lower() and len(summary) < 200
             is_meta_label = any(nt in label for nt in ["comment", "video", "post", "title"])
             is_low_volume = total_count < 15
             
             if is_template or is_meta_label or is_low_volume:
                 logger.info(f"  ! Filtering noisy social topic {topic_id} | Label: {label} | Count: {total_count}")
                 continue
                 
        metadata_to_save.append({
            "topic_id": int(topic_id),
            "label": signal.get("topic_label"),
            "summary": summary,
            "articles_count": total_count,
            "power_score": float(signal.get("power_score", 0.0)),
            "momentum": float(signal.get("social_velocity", 0.0)),
            "velocity": float(signal.get("engagement_velocity", 0.0)),
            "social_volume": int(signal.get("social_count", 0)),
            "institutional_volume": int(signal.get("news_count", 0)),
            "emergence_flag": signal.get("emergence_type", "stable"),
            "last_updated": datetime.now(timezone.utc).isoformat()
        })
        topics_to_keep.add(int(topic_id))
    
    # 2. Save Topic Metadata FIRST (satisfies Foreign Key)
    from supabase_client import save_topic_metadata
    save_topic_metadata(metadata_to_save)
    
    # 3. Save Emerging Articles ONLY for kept topics
    from supabase_client import save_emerging_articles
    emerging_articles_to_save = []
    
    for topic_id, signal in emergence_signals.items():
        # Only save articles if the topic wasn't filtered out
        if int(topic_id) in topics_to_keep and signal.get("is_emerging"):
            topic_docs = []
            for tid, aid, text, meta in zip(topics, ids, texts, metadata):
                if tid == topic_id:
                    stype = meta.get("source_type", "institutional")
                    display_title = text.split('\n')[0][:200]
                    
                    if stype == "comment" and "Comment on" in display_title:
                        display_title = text[:150].strip() + "..."
                    
                    topic_docs.append({
                        "content_hash": aid,
                        "title": display_title,
                        "source": meta.get("source", ""),
                        "power_score": signal.get("power_score", 0.0),
                        "emergence_flag": signal.get("emergence_type", "stable"),
                        "topic_id": int(topic_id),
                        "saved_at": datetime.now(timezone.utc).isoformat(),
                        "is_inst": 1 if stype == "institutional" else 0,
                        "text_len": len(text)
                    })
            
            # SORTING LOGIC:
            # 1. Institutional news first (is_inst=1)
            # 2. Then by content length (proxy for quality/detail)
            topic_docs.sort(key=lambda x: (x["is_inst"], x["text_len"]), reverse=True)
            
            # Remove helper fields and add to save list
            for d in topic_docs[:15]:
                d.pop("is_inst", None)
                d.pop("text_len", None)
                emerging_articles_to_save.append(d)
            
    if emerging_articles_to_save:
        save_emerging_articles(emerging_articles_to_save)
    
    outlier_count = sum(1 for t in topics if t == -1)
    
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
        "largest_topic_pct": round(max(topic_counts.values()) / len(topics) * 100, 1),
        "topic_distribution": {k: v for k, v in sorted(topic_counts.items())},
        "topic_labels": topic_labels,
        "topic_keywords": topic_keywords,
        "topic_summaries": topic_summaries,
        "topic_composition": {k: dict(v) for k, v in topic_composition.items()},
        "emergence_signals": emergence_signals,
        "emerging_topics_count": emerging_count,
        "source_breakdown": source_counts
    }
    
    logger.info(f"✓ Complete: {stats['documents']} docs, {stats['topics_found']} topics, {emerging_count} emerging")
    
    return stats

def get_topic_summary():
    from supabase_client import get_supabase
    
    supabase = get_supabase()
    
    try:
        response = supabase.table("news_articles").select("topic").not_.is_("topic", "null").execute()
        docs = response.data if response.data else []
    except Exception as e:
        logger.error(f"Query failed: {e}")
        docs = []
    
    summary = {}
    topic_labels = {}
    
    for d in docs:
        t = d.get("topic")
        label = d.get("topic_label", f"Topic {t}")
        
        if t is not None:
            summary[t] = summary.get(t, 0) + 1
            topic_labels[t] = label
    
    return {"counts": summary, "labels": topic_labels}

def get_topic_details(topic_id, limit=5):
    from supabase_client import get_supabase
    
    supabase = get_supabase()
    
    try:
        response = supabase.table("news_articles")\
            .select("*")\
            .eq("topic", topic_id)\
            .order("topic_confidence", desc=True)\
            .limit(limit)\
            .execute()
        docs = response.data if response.data else []
    except Exception as e:
        logger.error(f"Query failed: {e}")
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
    from supabase_client import get_topic_metadata
    
    all_metadata = get_topic_metadata()
    
    emerging = []
    for data in all_metadata:
        power_score = data.get("power_score") or 0.0
        flag = (data.get("emergence_flag") or "").lower()
        
        if power_score > 30 or (flag and flag not in ["stable", "outlier", "unknown"]):
            topic_id = data.get("topic_id")
            
            details = get_topic_details(topic_id, limit=article_limit)
            data["articles"] = details.get("samples", [])
            data["is_emerging"] = True
            
            emerging.append(data)
    
    emerging.sort(key=lambda x: x.get("power_score") or 0, reverse=True)
    return emerging