import firebase_admin
from firebase_admin import credentials, firestore

# Init Firebase once
if not firebase_admin._apps:
    cred = credentials.Certificate(
        "tazakhabar-f291c-firebase-adminsdk-fbsvc-d1f04e7237.json"
    )
    firebase_admin.initialize_app(cred)

db = firestore.client()

def get_articles_by_topic(topic_id: int):
    query = db.collection("news_articles").where("topic", "==", topic_id)

    articles = []
    for doc in query.stream():
        data = doc.to_dict()
        data["doc_id"] = doc.id
        articles.append(data)

    return articles


# 🔍 Test Topic 19
articles = get_articles_by_topic(19)

print(f"🧠 Topic 19 — {len(articles)} articles")
for a in articles[:5]:
    print("-", a.get("title"))
