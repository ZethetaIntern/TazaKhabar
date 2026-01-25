from supabase_client import get_topic_metadata
import json
from datetime import datetime

def view_narratives():
    print("="*80)
    print("DISCOVERED NARRATIVES (From topic_metadata table)")
    print("="*80)
    
    metadata = get_topic_metadata()
    
    if not metadata:
        print("No narrative metadata found in database.")
        return

    for item in metadata:
        power = item.get('power_score', 0)
        label = item.get('label', 'Unknown')
        topic_id = item.get('topic_id')
        summary = item.get('summary', 'No summary generated.')
        
        # Color coding for terminal if possible (power score)
        color_prefix = ""
        if power > 70: color_prefix = "🔥 "
        elif power > 40: color_prefix = "📈 "
        
        print(f"{color_prefix}TOPIC {topic_id}: {label.upper()}")
        print(f"POWER: {power} | ARTICLES: {item.get('articles_count', 0)} | FLAG: {item.get('emergence_flag', 'stable')}")
        print("\nNARRATIVE:")
        print(summary)
        print("\n" + "="*80 + "\n")

if __name__ == "__main__":
    view_narratives()
