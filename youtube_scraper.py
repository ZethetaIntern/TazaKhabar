import os, json, math, argparse, time
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from googleapiclient.discovery import build

# ---------- Config ----------
NEWS_CHANNELS = {
    # Hindi/English national
    "DD News": "UCZFMm1mMw0F81Z37aaEzTUA",
    "NDTV": "UCZFMm1mMw0F81Z37aaEzTUA",          # sample; replace with exact IDs you want
    "NDTV India": "UC59rD2VHVY5yB7z0i8G6jLA",
    "Aaj Tak": "UCt4t-jeY85JegMlZ-E5UWtA",
    "ABP News": "UCzkf4HkC_QBq3jO8zY4Gf2w",
    "India Today": "UCYPvAwZP8pZhSMW8qs7cVCw",
    "Zee News": "UCZprgd0x1hK1YF1GssE2o8w",
    "News18 India": "UCWW3gHY0PBuPsvt8Gx_nfQA",
    "Times Now": "UC6FJ7cP2t8W-1Jg4V8GfO8w",
    # Regional examples
    "News18 Bangla": "UC3adYv7cUu3GbmKkqvZEB0w",
    "Reporter LIVE": "UCRw0x9_EfawqmgDI2IgQLLg",
}
CHANNEL_TRUST = {name: 0.85 if "NDTV" in name or "India Today" in name else 0.8 for name in NEWS_CHANNELS}
DEFAULT_TRUST = 0.5

DEFAULT_QUERIES = [
    "breaking news India today",
    "latest news India",
    "India politics news",
    "India economy news",
    "India sports news cricket",
    "India weather news",
    "India business news",
    "India technology news",
    "India international news",
    "India stock market news",
    "Delhi Mumbai Bangalore news",
    "India infrastructure development",
    "India education news",
    "India healthcare news",
    "India entertainment bollywood"
]

# ---------- Helpers ----------
def iso(dt: datetime) -> str:
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00","Z")

def dedupe(items):
    seen, out = set(), []
    for it in items:
        vid = it["video_id"]
        if vid in seen: continue
        seen.add(vid)
        out.append(it)
    return out

def chunk(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i+n]

# ---------- API ----------
def build_client():
    load_dotenv()
    key = os.getenv("YOUTUBE_API_KEY")
    if not key:
        raise ValueError("Missing YOUTUBE_API_KEY in environment or .env")
    return build("youtube", "v3", developerKey=key)

# ---------- Fetch via keyword search ----------
def search_news(youtube, queries, region, hours, max_results, languages, pages_per_query=2):
    published_after = iso(datetime.now(timezone.utc) - timedelta(hours=hours))
    items = []

    for q in queries:
        page_token = None
        fetched = 0

        for _ in range(pages_per_query):
            req_params = {
                "q": q,
                "part": "snippet",
                "type": "video",
                "regionCode": region,
                "order": "date",
                "maxResults": min(50, max_results - fetched),
                "publishedAfter": published_after,
            }
            if languages:
                req_params["relevanceLanguage"] = languages[0]
            if page_token:
                req_params["pageToken"] = page_token

            res = youtube.search().list(**req_params).execute()

            for it in res.get("items", []):
                sn = it["snippet"]
                items.append({
                    "video_id": it["id"]["videoId"],
                    "title": sn.get("title", ""),
                    "description": sn.get("description", ""),
                    "channel": sn.get("channelTitle", ""),
                    "channel_id": sn.get("channelId", ""),
                    "published_at": sn.get("publishedAt", ""),
                    "link": f"https://www.youtube.com/watch?v={it['id']['videoId']}",
                    "trust_prior": CHANNEL_TRUST.get(sn.get("channelTitle", "").strip(), DEFAULT_TRUST),
                    "source": "YouTubeSearch",
                    "query": q
                })
                fetched += 1
                if fetched >= max_results:
                    break

            page_token = res.get("nextPageToken")
            if not page_token or fetched >= max_results:
                break

            time.sleep(0.25)  # small delay for quota safety

    return items


# ---------- Fetch latest uploads from trusted channels ----------
def channel_uploads(youtube, hours, per_channel=15):
    published_after = datetime.now(timezone.utc) - timedelta(hours=hours)
    out = []
    # Step 1: get uploads playlist id per channel
    for name, channel_id in NEWS_CHANNELS.items():
        ch_res = youtube.channels().list(part="contentDetails,snippet", id=channel_id).execute()
        if not ch_res.get("items"): continue
        uploads_pl = ch_res["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        # Step 2: pull playlist items (videos)
        page_token, fetched = None, 0
        while True:
            req_params = {
                "part": "snippet,contentDetails",
                "playlistId": uploads_pl,
                "maxResults": min(50, per_channel - fetched)
            }
            if page_token:
                req_params["pageToken"] = page_token
            
            pl_res = youtube.playlistItems().list(**req_params).execute()
            
            for pit in pl_res.get("items", []):
                sn = pit["snippet"]; cd = pit["contentDetails"]
                pub = cd.get("videoPublishedAt") or sn.get("publishedAt")
                if not pub: continue
                # filter by our window
                if datetime.fromisoformat(pub.replace("Z","+00:00")) < published_after:
                    continue
                vid = cd["videoId"]
                out.append({
                    "video_id": vid,
                    "title": sn.get("title",""),
                    "description": sn.get("description",""),
                    "channel": name,
                    "channel_id": channel_id,
                    "published_at": pub,
                    "link": f"https://www.youtube.com/watch?v={vid}",
                    "trust_prior": CHANNEL_TRUST.get(name, 0.85),
                    "source": "YouTubeChannel"
                })
                fetched += 1
                if fetched >= per_channel: break
            page_token = pl_res.get("nextPageToken")
            if not page_token or fetched >= per_channel:
                break
            time.sleep(0.2)
    return out

# ---------- Optional: drop Shorts by duration ----------
def filter_out_shorts(youtube, items, min_seconds=60):
    # Batch video_ids into chunks of 50
    kept = []
    ids = [it["video_id"] for it in items]
    for group in chunk(ids, 50):
        res = youtube.videos().list(part="contentDetails", id=",".join(group)).execute()
        duration_map = {}
        for v in res.get("items", []):
            vid = v["id"]
            # Check if duration exists
            if "duration" not in v.get("contentDetails", {}):
                continue
            iso_dur = v["contentDetails"]["duration"]   # PT1M30S
            # convert ISO 8601 duration to seconds
            sec = 0
            num = ""
            for ch in iso_dur.replace("PT",""):
                if ch.isdigit():
                    num += ch
                else:
                    if ch == "H": sec += int(num) * 3600
                    elif ch == "M": sec += int(num) * 60
                    elif ch == "S": sec += int(num)
                    num = ""
            duration_map[vid] = sec
        for it in items:
            if it["video_id"] in duration_map and duration_map[it["video_id"]] >= min_seconds:
                kept.append(it)
        time.sleep(0.2)
    # Also keep those we didn't get duration for
    seen_ids = {k["video_id"] for k in kept}
    kept += [it for it in items if it["video_id"] not in seen_ids]
    return kept

# ---------- Main ----------
def run(hours=12, region="IN", max_search=60, per_channel=12, no_shorts=True, languages=None):
    youtube = build_client()
    languages = languages or []  # e.g., ["en","hi","bn","ml","te","ta"]
    search_items = search_news(youtube, DEFAULT_QUERIES, region, hours, max_search, languages)
    channel_items = channel_uploads(youtube, hours, per_channel)
    all_items = dedupe(search_items + channel_items)
    if no_shorts and all_items:
        all_items = filter_out_shorts(youtube, all_items, min_seconds=60)
    # Sort newest first
    all_items.sort(key=lambda x: x.get("published_at",""), reverse=True)
    return all_items

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=int, default=12)
    ap.add_argument("--region", default="IN")
    ap.add_argument("--max_search", type=int, default=60)
    ap.add_argument("--per_channel", type=int, default=12)
    ap.add_argument("--no_shorts", action="store_true")
    ap.add_argument("--langs", default="")
    ap.add_argument("--out", default="youtube_news.json")
    args = ap.parse_args()

    langs = [s.strip() for s in args.langs.split(",")] if args.langs else []
    data = run(hours=args.hours, region=args.region, max_search=args.max_search,
               per_channel=args.per_channel, no_shorts=args.no_shorts, languages=langs)

    print(f"✅ Collected {len(data)} videos")
    for v in data[:10]:
        print(f"- {v['title']}  [{v['channel']}]  {v['link']}")

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"💾 Saved to {args.out}")