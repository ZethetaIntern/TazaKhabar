# emerging_topics.py
from datetime import datetime, timedelta
import logging
from supabase_client import get_supabase

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def get_emerging_topics(
    article_limit: int = 3,
    hours_window: int = 12,
    topic_limit: int = 5
):
    """
    Fetch emerging topics from Supabase emerging_news table.
    """

    print("\n>>> get_emerging_topics() STARTED")

    # 1. Init Supabase
    supabase = get_supabase()
    print(">>> Supabase client initialized")

    # 2. Time window
    since_ts = (datetime.utcnow() - timedelta(hours=hours_window)).isoformat()
    print(">>> Fetching rows since:", since_ts)

    # 3. Query Supabase
    response = (
        supabase
        .table("emerging_news")
        .select(
            "topic_id, title, source, power_score, saved_at"
        )
        .eq("emergence_flag", "viral_emerging")
        .gte("saved_at", since_ts)
        .order("power_score", desc=True)
        .order("saved_at", desc=True)
        .limit(200)
        .execute()
    )

    rows = response.data or []
    print(f">>> Rows fetched from Supabase: {len(rows)}")

    if not rows:
        print(">>> NO EMERGING ROWS FOUND")
        return []

    # 4. Group by topic_id
    topics = {}

    for row in rows:
        tid = row["topic_id"]

        if tid not in topics:
            topics[tid] = {
                "topic_id": tid,
                "topic_label": f"Topic {tid}",
                "power_score": row["power_score"],
                "last_seen": row["saved_at"],
                "articles": []
            }

        if len(topics[tid]["articles"]) < article_limit:
            topics[tid]["articles"].append({
                "title": row["title"],
                "source": row["source"],
                "power_score": row["power_score"],
                "saved_at": row["saved_at"]
            })

    # 5. Sort topics
    emerging_topics = sorted(
        topics.values(),
        key=lambda x: (x["power_score"], x["last_seen"]),
        reverse=True
    )

    print(f">>> Unique emerging topics formed: {len(emerging_topics)}")

    print(">>> get_emerging_topics() FINISHED\n")
    return emerging_topics[:topic_limit]
