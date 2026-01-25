"""
Flask API Server for Narrative Intelligence System
=================================================
Simplified workflow: ingestion → topic modeling (embeddings + Ollama labels on-the-fly)
"""

from flask import Flask, jsonify, request
from flask_cors import CORS
import time
import logging
import os
import sys
import threading
from functools import wraps

from bertopic_service import run_bertopic, get_topic_summary, get_topic_details, get_emerging_topics
from collect_news import IngestionPipeline, Config
from supabase_client import (
    get_article_count,
    get_recent_articles,
    delete_all_articles
)

# =====================================================================
# APP CONFIGURATION
# =====================================================================

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

# FIX: Set console encoding to UTF-8 on Windows
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass  # Fallback for older Python versions

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("api_server.log", encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

# supabase client initializes on first import/call in supabase_client.py

# Pipeline status tracking
PIPELINE_LOCK = {
    "topics": False,
    "ingestion": False,
    "full_run": False
}

SCHEDULER_STATE = {
    "active": True,
    "interval_seconds": 3600,
    "last_run": None,
    "next_run": None,
    "runs_completed": 0
}

# =====================================================================
# HELPERS
# =====================================================================

def log_request(f):
    """Decorator to log API requests"""
    @wraps(f)
    def wrapper(*args, **kwargs):
        start = time.time()
        logger.info(f"-> {request.method} {request.path}")
        try:
            res = f(*args, **kwargs)
            elapsed = round(time.time() - start, 2)
            logger.info(f"<- {request.method} {request.path} ({elapsed}s)")
            return res
        except Exception as e:
            logger.error(f"X {request.method} {request.path} | {e}", exc_info=True)
            raise
    return wrapper


def validate_limit(default=10, max_value=1000):
    """Validate and sanitize limit parameter"""
    limit = request.args.get("limit", default, type=int)
    return min(max(limit, 1), max_value)

# =====================================================================
# ROUTES
# =====================================================================

@app.route("/", methods=["GET"])
@log_request
def index():
    """API documentation endpoint"""
    return jsonify({
        "service": "Narrative Intelligence API",
        "version": "3.2",
        "description": "Autonomous narrative discovery with keyword-based cluster labeling",
        "workflow": [
            "POST /ingest - Collect news from multiple sources and upload directly to Supabase",
            "POST /topics/run - Discover narratives (Embeddings + Keywords generated cluster on-the-fly)",
            "GET /topics - View discovered narratives",
            "GET /topics/emerging - View narratives emerging from social media",
            "GET /topics/<id> - Get details for specific narrative"
        ],
        "endpoints": {
            "health": "GET /health",
            "scheduler": "GET /scheduler/status",
            "articles": {
                "list": "GET /articles?limit=10",
                "count": "GET /articles/count",
                "delete_all": "DELETE /articles?confirm=true"
            },
            "topics": {
                "run": "POST /topics/run?limit=500",
                "get": "GET /topics",
                "emerging": "GET /topics/emerging",
                "details": "GET /topics/<topic_id>?limit=10"
            }
        },
        "features": [
            "✨ Direct-to-Supabase ingestion (no intermediate steps)",
            "📊 Accurate keyword-based cluster labeling",
            "🔍 Topics emerge naturally from data",
            "⏱️ Hourly momentum & velocity detection",
            "🚀 Automated autonomous discovery pipeline"
        ]
    }), 200


@app.route("/health", methods=["GET"])
@log_request
def health():
    print(">>> HEALTH CHECK TRIGGERED - SERVER IS RUNNING v3.1")
    """Health check endpoint"""
    try:
        article_count = get_article_count()
        
        # Get topic summary
        topic_summary = get_topic_summary()
        total_topics = len([t for t in topic_summary.get('counts', {}).keys() if t != -1])
        
        return jsonify({
            "status": "healthy",
            "articles": article_count,
            "topics_discovered": total_topics,
            "timestamp": time.time(),
            "locks": {
                "ingestion": PIPELINE_LOCK["ingestion"],
                "topics": PIPELINE_LOCK["topics"]
            }
        }), 200
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return jsonify({
            "status": "unhealthy",
            "error": str(e),
            "timestamp": time.time()
        }), 500


# ---------------------------------------------------------------------
# INGESTION
# ---------------------------------------------------------------------

def run_ingestion_background():
    """Run ingestion pipeline in background thread"""
    try:
        logger.info("=" * 60)
        logger.info("STARTING BACKGROUND INGESTION PIPELINE")
        logger.info("=" * 60)

        # Collect articles and upload directly to Firestore
        config = Config()
        pipeline = IngestionPipeline(config)
        stats = pipeline.run()

        logger.info("=" * 60)
        logger.info(f"BACKGROUND INGESTION COMPLETE")
        logger.info(f"Collected: {stats.get('total_articles', 0)} articles")
        logger.info(f"Saved to Firestore: {stats.get('articles_saved_to_db', 0)} articles")
        logger.info("=" * 60)
        
    except Exception as e:
        logger.error(f"Background ingestion failed: {e}", exc_info=True)
    finally:
        PIPELINE_LOCK["ingestion"] = False


@app.route("/ingest", methods=["POST"])
@log_request
def ingest():
    """
    Run the complete ingestion pipeline (runs in background):
    1. Collect articles from news sources
    2. Save to parquet (backup)
    3. Upload directly to Firestore
    """
    if PIPELINE_LOCK["ingestion"]:
        return jsonify({
            "status": "busy",
            "message": "Ingestion pipeline is already running"
        }), 429

    PIPELINE_LOCK["ingestion"] = True
    
    try:
        logger.info("Starting background ingestion pipeline")

        # Start ingestion in background thread
        thread = threading.Thread(
            target=run_ingestion_background,
            daemon=True
        )
        thread.start()

        return jsonify({
            "status": "started",
            "message": "Ingestion pipeline started in background",
            "details": "Articles are being collected and uploaded directly to Supabase",
            "check_status": "Use GET /health to monitor progress",
            "next_step": "POST /topics/run to discover narratives (after ingestion completes)"
        }), 202

    except Exception as e:
        logger.error(f"Failed to start ingestion: {e}", exc_info=True)
        PIPELINE_LOCK["ingestion"] = False
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


@app.route("/articles", methods=["GET"])
@log_request
def articles():
    """
    Get recent articles from Supabase
    Query params:
    - limit: number of articles to return (default: 10, max: 1000)
    """
    try:
        limit = validate_limit()
        articles_list = get_recent_articles(limit)

        # Add engagement metrics for Reddit posts
        for article in articles_list:
            if article.get("source") == "reddit":
                article["engagement"] = {
                    "upvotes": article.get("upvotes", 0),
                    "num_comments": article.get("num_comments", 0)
                }

        return jsonify({
            "status": "success",
            "count": len(articles_list),
            "limit": limit,
            "articles": articles_list
        }), 200

    except Exception as e:
        logger.error(f"Failed to fetch articles: {e}", exc_info=True)
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


@app.route("/articles/count", methods=["GET"])
@log_request
def articles_count():
    """Get total article count"""
    try:
        count = get_article_count()
        return jsonify({
            "status": "success",
            "total_articles": count
        }), 200
    except Exception as e:
        logger.error(f"Failed to count articles: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


@app.route("/articles", methods=["DELETE"])
@log_request
def delete_articles():
    """
    Delete ALL articles from Firestore
    REQUIRES: ?confirm=true query parameter
    WARNING: This is irreversible!
    """
    if request.args.get("confirm") != "true":
        return jsonify({
            "error": "Missing confirmation",
            "message": "Add ?confirm=true to delete all articles"
        }), 400

    try:
        deleted = delete_all_articles()
        logger.warning(f"DELETED {deleted} articles from Supabase")
        
        return jsonify({
            "status": "success",
            "deleted": deleted,
            "message": f"Deleted {deleted} articles from Supabase"
        }), 200

    except Exception as e:
        logger.error(f"Failed to delete articles: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


# ---------------------------------------------------------------------
# TOPICS / NARRATIVES
# ---------------------------------------------------------------------

def run_topics_background(limit):
    """Run topic modeling in background thread"""
    try:
        logger.info(f"Starting background narrative discovery (limit={limit})")
        
        result = run_bertopic(limit=limit)
        
        logger.info(f"Background narrative discovery complete: {result.get('topics_found', 0)} narratives found")
        
    except Exception as e:
        logger.error(f"Background narrative discovery failed: {e}", exc_info=True)
    finally:
        PIPELINE_LOCK["topics"] = False


@app.route("/topics/run", methods=["POST"])
@app.route("/topics/run/", methods=["POST"])
@log_request
def topics_run():
    """
    Discover narratives from articles (runs in background)
    - Embeddings are generated automatically on-the-fly
    - Ollama LLAMA 3.2 generates accurate labels for each narrative
    - Topics emerge naturally from data (no predefined categories)
    
    Query params:
    - limit: max articles to include in clustering (optional)
    """
    if PIPELINE_LOCK["topics"]:
        return jsonify({
            "status": "busy",
            "message": "Narrative discovery is already running"
        }), 429

    PIPELINE_LOCK["topics"] = True
    
    try:
        limit = request.args.get("limit", type=int)
        
        logger.info(f"Starting background narrative discovery (limit={limit})")

        # Start topic modeling in background thread
        thread = threading.Thread(
            target=run_topics_background,
            args=(limit,),
            daemon=True
        )
        thread.start()

        return jsonify({
            "status": "started",
            "message": "Narrative discovery started in background",
            "details": {
                "embeddings": "Generated automatically using sentence-transformers",
                "labeling": "Ollama LLAMA 3.2 analyzes keywords and sample articles",
                "clustering": "BERTopic discovers topics without predefined categories"
            },
            "check_status": "Use GET /health to monitor progress",
            "next_step": "GET /topics to view discovered narratives (after completion)"
        }), 202

    except Exception as e:
        logger.error(f"Failed to start narrative discovery: {e}", exc_info=True)
        PIPELINE_LOCK["topics"] = False
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


@app.route("/topics", methods=["GET"])
@log_request
def topics():
    """Get discovered narratives summary (excludes outliers)"""
    try:
        summary = get_topic_summary()
        
        counts = summary.get('counts', {})
        labels = summary.get('labels', {})

        # Remove outlier topic (-1)
        counts_filtered = {k: v for k, v in counts.items() if k != -1}
        labels_filtered = {k: v for k, v in labels.items() if k != -1}

        if not counts_filtered:
            return jsonify({
                "status": "no_data",
                "message": "No narratives discovered yet. Run POST /topics/run first",
                "narratives": []
            }), 200

        # Build narrative list sorted by article count
        narratives = []
        for topic_id, count in sorted(counts_filtered.items(), key=lambda x: x[1], reverse=True):
            narratives.append({
                "id": topic_id,
                "label": labels_filtered.get(topic_id, f"Narrative {topic_id}"),
                "article_count": count,
                "percentage": round(count / sum(counts_filtered.values()) * 100, 1)
            })

        return jsonify({
            "status": "success",
            "total_narratives": len(narratives),
            "total_articles": sum(counts_filtered.values()),
            "narratives": narratives,
            "note": "Labels and narratives generated via cluster analysis"
        }), 200

    except Exception as e:
        logger.error(f"Failed to get narratives: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


@app.route("/topics/<int:topic_id>", methods=["GET"])
@log_request
def topic_details(topic_id):
    """
    Get detailed information about a specific narrative
    Query params:
    - limit: number of sample articles to return (default: 5, max: 20)
    """
    try:
        limit = min(request.args.get("limit", 5, type=int), 20)
        
        details = get_topic_details(topic_id, limit)
        
        if not details or details.get('sample_count', 0) == 0:
            return jsonify({
                "status": "not_found",
                "message": f"Narrative {topic_id} not found or has no articles"
            }), 404
        
        return jsonify({
            "status": "success",
            **details
        }), 200
        
    except Exception as e:
        logger.error(f"Failed to get narrative details: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


@app.route("/topics/emerging", methods=["GET"])
@log_request
def emerging_topics():
    """
    Get topics that are currently emerging (identified by social media lag)
    Query params:
    - article_limit: number of sample articles per topic (default: 3, max: 10)
    """
    try:
        limit = min(request.args.get("article_limit", 3, type=int), 10)
        emerging = get_emerging_topics(article_limit=limit)
        
        return jsonify({
            "status": "success",
            "count": len(emerging),
            "emerging_topics": emerging
        }), 200
        
    except Exception as e:
        logger.error(f"Failed to get emerging topics: {e}")
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500


@app.route("/scheduler/status", methods=["GET"])
@log_request
def scheduler_status():
    """Get status of the automated background scheduler"""
    return jsonify({
        "status": "success",
        "scheduler": SCHEDULER_STATE,
        "pipeline_locks": PIPELINE_LOCK
    }), 200


# ---------------------------------------------------------------------
# AUTOMATED PIPELINE LOGIC
# ---------------------------------------------------------------------

def run_full_pipeline():
    """Run ingestion followed by topic discovery sequentially"""
    if PIPELINE_LOCK["full_run"]:
        logger.warning("Pipeline run already in progress, skipping scheduler trigger")
        return

    PIPELINE_LOCK["full_run"] = True
    try:
        logger.info(">>> STARTING AUTOMATED HOURLY PIPELINE CYCLE")
        
        # 1. Ingest (uploads directly to Supabase)
        config = Config()
        pipeline = IngestionPipeline(config)
        pipeline.run()
        
        # 2. Discover Topics & Detect Emergence
        run_bertopic(limit=500)
        
        SCHEDULER_STATE["last_run"] = time.time()
        SCHEDULER_STATE["runs_completed"] += 1
        logger.info(">>> AUTOMATED HOURLY PIPELINE CYCLE COMPLETE")
        
    except Exception as e:
        logger.error(f"Automated pipeline failed: {e}", exc_info=True)
    finally:
        PIPELINE_LOCK["full_run"] = False


def automated_scheduler():
    """Background loop that triggers the pipeline every hour"""
    logger.info(f"Automation scheduler started (Interval: {SCHEDULER_STATE['interval_seconds']}s)")
    
    # Wait a bit on startup to let server settle
    time.sleep(10)
    
    while True:
        if SCHEDULER_STATE["active"]:
            SCHEDULER_STATE["next_run"] = time.time() + SCHEDULER_STATE["interval_seconds"]
            run_full_pipeline()
            
        time.sleep(SCHEDULER_STATE["interval_seconds"])


# ---------------------------------------------------------------------
# ERROR HANDLERS
# ---------------------------------------------------------------------

@app.errorhandler(404)
def not_found(e):
    return jsonify({
        "error": "Not Found",
        "message": "The requested endpoint does not exist",
        "status": 404
    }), 404


@app.errorhandler(500)
def internal_error(e):
    logger.error(f"Internal server error: {e}", exc_info=True)
    return jsonify({
        "error": "Internal Server Error",
        "message": "An unexpected error occurred",
        "status": 500
    }), 500


# =====================================================================
# MAIN
# =====================================================================

if __name__ == "__main__":
    port = int(os.getenv("FLASK_PORT", 5000))
    host = os.getenv("FLASK_HOST", "0.0.0.0")
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    logger.info("=" * 60)
    logger.info("Narrative Intelligence API Server v3.2")
    logger.info("Autonomous narrative discovery using BERTopic")
    logger.info(f"Starting server on {host}:{port}")
    logger.info(f"Debug mode: {debug}")
    logger.info("=" * 60)

    # Start automated scheduler in background
    # threading.Thread(target=automated_scheduler, daemon=True).start()

    app.run(
        host=host,
        port=port,
        debug=debug,
        threaded=True,
        use_reloader=False
    )