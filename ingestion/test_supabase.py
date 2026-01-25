from supabase_client import get_supabase

supabase = get_supabase()

print("="*70)
print("DIAGNOSTIC: Checking Comment Storage")
print("="*70 + "\n")

response = supabase.table("news_articles").select("*").execute()
all_articles = response.data

institutional = [a for a in all_articles if a.get("source_type") == "institutional"]
social = [a for a in all_articles if a.get("source_type") == "social"]
comments = [a for a in all_articles if a.get("source_type") == "comment"]

print(f"Database totals:")
print(f"  - Institutional: {len(institutional)}")
print(f"  - Social posts: {len(social)}")
print(f"  - Comments: {len(comments)}")
print(f"  - TOTAL: {len(all_articles)}\n")

if comments:
    print("Sample comments in database:")
    for i, c in enumerate(comments[:5], 1):
        text = c.get("text", c.get("description", ""))[:100]
        desc = c.get("description", "")[:100]
        print(f"  {i}. Text field: '{text}...'")
        print(f"     Desc field: '{desc}...'")
        print(f"     Source: {c.get('source')}, Publisher: {c.get('publisher')}")
        print(f"     Upvotes: {c.get('upvotes')}, Parent: {c.get('parent_id')}\n")
    
    comments_with_text = [c for c in comments if c.get("text") and len(c.get("text", "").strip()) > 0]
    comments_with_desc = [c for c in comments if c.get("description") and len(c.get("description", "").strip()) > 0]
    
    print(f"\n📊 Comment field analysis:")
    print(f"  - Comments with 'text' field: {len(comments_with_text)}")
    print(f"  - Comments with 'description' field: {len(comments_with_desc)}")
    
    if len(comments_with_text) < len(comments):
        print(f"\n⚠️  WARNING: {len(comments) - len(comments_with_text)} comments missing 'text' field!")
        print(f"  This is why BERTopic only sees {len(comments_with_text)} comments!\n")
        print("FIX: Update supabase_client.py save_articles() to map description → text")
else:
    print("❌ NO COMMENTS FOUND IN DATABASE!\n")
    print("This means comments are being filtered out during collection or validation.")

print("\n" + "="*70)
print("Checking validation rules...")
print("="*70 + "\n")

if comments:
    short_comments = [c for c in comments if len(c.get("text", c.get("description", ""))) < 20]
    long_comments = [c for c in comments if len(c.get("text", c.get("description", ""))) > 50000]
    
    print(f"Comments filtered by length:")
    print(f"  - Too short (< 20 chars): {len(short_comments)}")
    print(f"  - Too long (> 50000 chars): {len(long_comments)}")
    
    valid_length_comments = len(comments) - len(short_comments) - len(long_comments)
    print(f"  - Valid length: {valid_length_comments}")

print("\n" + "="*70)