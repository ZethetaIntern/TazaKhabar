import firebase_admin
from firebase_admin import credentials, firestore

# Init Firebase once
if not firebase_admin._apps:
    cred = credentials.Certificate(
        "tazakhabar-f291c-firebase-adminsdk-fbsvc-d1f04e7237.json"
    )
    firebase_admin.initialize_app(cred)

db = firestore.client()

# Get all articles (limit to 20 for debugging)
print("🔍 Fetching all articles from Firestore...")
docs = list(db.collection("articles").limit(20).stream())

print(f"\n📊 Total articles fetched: {len(docs)}\n")

if len(docs) == 0:
    print("❌ No articles found in the 'articles' collection!")
else:
    print("📋 Sample articles with their topic values:\n")
    topics_seen = set()
    for doc in docs[:10]:
        data = doc.to_dict()
        topic = data.get("topic")
        topics_seen.add(str(topic))
        title = data.get("title", "No title")[:60]
        print(f"  topic={topic} (type: {type(topic).__name__}) | {title}")
    
    print(f"\n🏷️ Unique topics seen: {topics_seen}")
