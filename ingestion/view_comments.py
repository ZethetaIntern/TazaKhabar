from supabase_client import get_supabase
import pandas as pd
from tabulate import tabulate

def view_all_comments():
    supabase = get_supabase()
    
    print("\n🔍 Fetching ALL comments from 'news_articles' table...")
    
    try:
        # Fetch articles where source_type is 'comment'
        response = supabase.table("news_articles").select("*").eq("source_type", "comment").execute()
        
        comments = response.data if response.data else []
        print(f"✅ Found {len(comments)} total comments in database.\n")
        
        if not comments:
            print("❌ No comments found yet. Have you run /ingest?")
            return

        # Convert to DataFrame for pretty display
        df = pd.DataFrame(comments)
        
        # Select relevant columns for inspection
        display_cols = ['publisher', 'author', 'title', 'description', 'upvotes', 'parent_id']
        # Ensure columns exist before filtering
        cols_to_show = [c for c in display_cols if c in df.columns]
        
        # Preview the first 50 comments
        preview = df[cols_to_show].head(50)
        
        # Truncate text for display
        if 'description' in preview.columns:
            preview['description'] = preview['description'].apply(lambda x: (str(x)[:100] + '...') if len(str(x)) > 100 else x)
        if 'title' in preview.columns:
            preview['title'] = preview['title'].apply(lambda x: (str(x)[:40] + '...') if len(str(x)) > 40 else x)
            
        print(tabulate(preview, headers='keys', tablefmt='psql', showindex=False))
        
        if len(df) > 50:
            print(f"\n... and {len(df) - 50} more comments.")

    except Exception as e:
        print(f"❌ Error fetching comments: {e}")

if __name__ == "__main__":
    view_all_comments()
