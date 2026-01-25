"""
FastMCP Server for Indian Silver Market (User-Specific)
MCX + NSE Silver Data with Personalized Watchlists
"""

from fastmcp import FastMCP
import yfinance as yf
from datetime import datetime
import json
import os
import pandas as pd
import numpy as np

# Import Echelon Intelligence Bridge
try:
    from bertopic_service import get_emerging_topics
except ImportError:
    get_emerging_topics = None

mcp = FastMCP("India Silver MCP Server")

# -----------------------------
# INDIA SILVER TICKERS
# -----------------------------
INDIA_SILVER_TICKERS = {
    "SILVER.NS": "MCX Silver",
    "SILVERM.NS": "MCX Silver Micro",
    "HINDZINC.NS": "Hindustan Zinc",
    "VEDL.NS": "Vedanta Ltd",
    "NMDC.NS": "NMDC Ltd",
    "RATNAMANI.NS": "Ratnamani Metals"
}

USER_DATA_FILE = "user_data.json"


# -----------------------------
# USER DATA HELPERS
# -----------------------------
def load_user_data():
    if not os.path.exists(USER_DATA_FILE):
        return {}
    with open(USER_DATA_FILE, "r") as f:
        return json.load(f)


def save_user_data(data):
    with open(USER_DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)


# -----------------------------
# INDIA SILVER PRICE (MCX)
# -----------------------------
@mcp.tool()
def get_india_silver_price() -> dict:
    """
    Get current MCX Silver price (INR)
    """
    try:
        ticker = yf.Ticker("SILVER.NS")
        info = ticker.info

        price = info.get("regularMarketPrice")
        prev = info.get("previousClose")

        change = price - prev if price and prev else None
        pct = (change / prev * 100) if change and prev else None

        return {
            "status": "success",
            "market": "MCX India",
            "price_inr": round(price, 2),
            "change": round(change, 2),
            "change_percent": round(pct, 2),
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


# -----------------------------
# INDIA SILVER STOCKS
# -----------------------------
@mcp.tool()
def get_india_silver_stocks() -> dict:
    """
    Get NSE silver-related stocks
    """
    data = {}

    for symbol, name in INDIA_SILVER_TICKERS.items():
        try:
            stock = yf.Ticker(symbol)
            info = stock.info

            price = info.get("regularMarketPrice")
            prev = info.get("previousClose")
            change_pct = ((price - prev) / prev * 100) if price and prev else None

            data[symbol] = {
                "name": name,
                "price_inr": round(price, 2) if price else None,
                "change_percent": round(change_pct, 2) if change_pct else None,
                "volume": info.get("volume")
            }
        except Exception as e:
            data[symbol] = {"error": str(e)}

    return {
        "status": "success",
        "market": "NSE India",
        "stocks": data,
        "timestamp": datetime.now().isoformat()
    }


# -----------------------------
# USER PREFERENCES
# -----------------------------
@mcp.tool()
def set_user_preferences(user_id: str, currency: str = "INR") -> dict:
    """
    Save user preferences
    """
    users = load_user_data()

    users[user_id] = users.get(user_id, {})
    users[user_id]["currency"] = currency
    users[user_id].setdefault("watchlist", [])

    save_user_data(users)

    return {
        "status": "success",
        "message": f"Preferences saved for {user_id}",
        "preferences": users[user_id]
    }


# -----------------------------
# USER WATCHLIST
# -----------------------------
@mcp.tool()
def add_to_watchlist(user_id: str, ticker: str) -> dict:
    """
    Add silver asset to user watchlist
    """
    users = load_user_data()

    users.setdefault(user_id, {"watchlist": []})

    if ticker not in users[user_id]["watchlist"]:
        users[user_id]["watchlist"].append(ticker)

    save_user_data(users)

    return {
        "status": "success",
        "watchlist": users[user_id]["watchlist"]
    }


@mcp.tool()
def get_user_watchlist(user_id: str) -> dict:
    """
    Get real-time prices for user's watchlist
    """
    users = load_user_data()

    watchlist = users.get(user_id, {}).get("watchlist", [])
    results = {}

    for ticker in watchlist:
        try:
            stock = yf.Ticker(ticker)
            info = stock.info

            results[ticker] = {
                "price": info.get("regularMarketPrice"),
                "change_percent": (
                    (info["regularMarketPrice"] - info["previousClose"])
                    / info["previousClose"] * 100
                    if info.get("regularMarketPrice") and info.get("previousClose")
                    else None
                )
            }
        except Exception as e:
            results[ticker] = {"error": str(e)}

    return {
        "status": "success",
        "user_id": user_id,
        "watchlist_data": results,
        "timestamp": datetime.now().isoformat()
    }


# -----------------------------
# MCP RESOURCE
# -----------------------------
@mcp.resource("india://silver/tickers")
def available_india_tickers() -> str:
    return json.dumps(INDIA_SILVER_TICKERS, indent=2)


# -----------------------------
# INTELLIGENCE BRIDGE (ECHELON)
# -----------------------------
@mcp.tool()
def get_silver_narratives() -> str:
    """
    Get qualitative narratives driving the silver market (News + Social).
    Connects to the Echelon Intelligence Database.
    """
    if not get_emerging_topics:
        return "Echelon Intelligence Bridge not linked (ImportError)."
        
    try:
        # Fetch top 5 emerging narratives from Supabase
        narratives = get_emerging_topics(article_limit=3)
        if not narratives:
            return "No active narratives found in Intelligence Database."
            
        report = "ECHELON MARKET INTELLIGENCE REPORT:\n"
        for n in narratives[:5]:
            icon = "🔥" if n['power_score'] > 50 else "📈"
            report += f"\n{icon} {n['topic_label']} (Score: {n['power_score']})"
            report += f"\n   Signal: {n['emergence_type']} | Vol: {n['articles_count']} arts"
            if n['articles']:
                report += f"\n   Headline: {n['articles'][0]['title']}"
        return report
    except Exception as e:
        return f"Error fetching intelligence: {str(e)}"


# -----------------------------
# ARBITRAGE & PARITY CALCULATOR
# -----------------------------
@mcp.tool()
def calculate_silver_parity(custom_duty_percent: float = 15.0) -> dict:
    """
    Calculate Import Parity Price: Global Spot ($/oz) vs MCX (₹/kg).
    """
    try:
        # 1. Get Global Spot (SI=F) & USDINR
        global_silver = yf.Ticker("SI=F") # COMEX Silver Futures
        usdinr = yf.Ticker("INR=X")
        mcx_silver = yf.Ticker("SILVER.NS")
        
        spot_price_usd = global_silver.info.get('regularMarketPrice')
        usd_inr_rate = usdinr.info.get('regularMarketPrice')
        mcx_price_inr = mcx_silver.info.get('regularMarketPrice')
        
        if not (spot_price_usd and usd_inr_rate and mcx_price_inr):
            return {"status": "error", "message": "Could not fetch live rates"}
            
        # Conversion Math
        # 1 Troy Oz = 31.1035 grams
        # 1 Kg = 32.1507 Troy Oz
        
        price_per_kg_usd = spot_price_usd * 32.1507
        base_price_inr = price_per_kg_usd * usd_inr_rate
        
        # Add Duty & GST
        landed_cost_inr = base_price_inr * (1 + custom_duty_percent/100)
        # Add typical premium/bank charges (approx 3%)
        landed_cost_inr *= 1.03
        
        parity_diff = mcx_price_inr - landed_cost_inr
        
        return {
            "status": "success",
            "global_spot_usd": spot_price_usd,
            "usd_inr": usd_inr_rate,
            "theoretical_parity_inr": round(landed_cost_inr, 2),
            "actual_mcx_price": mcx_price_inr,
            "premium_discount_inr": round(parity_diff, 2),
            "arbitrage_signal": "BUY MCX (Discount)" if parity_diff < -1000 else "NEUTRAL"
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


# -----------------------------
# TECHNICAL ANALYSIS
# -----------------------------
@mcp.tool()
def get_silver_technicals(period: str = "1mo") -> dict:
    """
    Get Buy/Sell signals based on RSI and SMA for MCX Silver.
    """
    try:
        ticker = yf.Ticker("SILVER.NS")
        hist = ticker.history(period=period)
        
        if hist.empty:
            return {"status": "error", "message": "No data found"}
            
        # Calculate RSI (14)
        delta = hist['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs)).iloc[-1]
        
        # Calculate SMA
        sma_20 = hist['Close'].rolling(window=20).mean().iloc[-1]
        current_price = hist['Close'].iloc[-1]
        
        signal = "NEUTRAL"
        if rsi < 30: signal = "OVERSOLD (Buy Signal)"
        elif rsi > 70: signal = "OVERBOUGHT (Sell Signal)"
        
        return {
            "status": "success",
            "market": "MCX Silver",
            "current_price": round(current_price, 2),
            "rsi_14": round(rsi, 2),
            "sma_20": round(sma_20, 2),
            "signal": signal,
            "trend": "BULLISH" if current_price > sma_20 else "BEARISH"
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


# -----------------------------
# NEWS SEARCH
# -----------------------------
@mcp.tool()
def search_silver_news(query: str, limit: int = 5) -> str:
    """
    Search the Echelon Intelligence Database for specific news.
    Args:
        query: Search term (e.g., 'solar', 'strike', 'inflation')
    """
    try:
        from supabase_client import get_recent_articles
        articles = get_recent_articles(limit=50) # Fetch more to filter locally
        
        matches = []
        for a in articles:
            if query.lower() in a['title'].lower() or query.lower() in a.get('description', '').lower():
                matches.append(a)
        
        if not matches:
            return f"No articles found matching '{query}'."
            
        result = f"FOUND {len(matches)} ARTICLES MATCHING '{query}' (Top {limit}):\n\n"
        for a in matches[:limit]:
            result += f"- {a['title']}\n"
            result += f"  Source: {a['source']} | {a['timestamp'][:10]}\n"
            
        return result
    except ImportError:
        return "Echelon Intelligence Bridge not linked (Supabase Client Missing)."
    except Exception as e:
        return f"Search failed: {str(e)}"


if __name__ == "__main__":
    mcp.run()
