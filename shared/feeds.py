"""Public feed directory shared by scrapers and the API."""
FEEDS = [
    {'id': 'hackernews', 'name': 'Hacker News', 'short_name': 'Hacker News', 'urls': ['https://hnrss.org/newest?points=15', 'https://hnrss.org/frontpage']},
    {'id': 'huggingface_blog', 'name': 'Hugging Face Blog', 'short_name': 'Hugging Face', 'urls': ['https://huggingface.co/blog/feed.xml']},
    {'id': 'nvidia_developer', 'name': 'NVIDIA Developer Blog', 'short_name': 'NVIDIA Blog', 'urls': ['https://developer.nvidia.com/blog/feed/']},
    {'id': 'techcrunch', 'name': 'TechCrunch', 'short_name': 'TechCrunch', 'urls': ['https://techcrunch.com/feed/']},
    {'id': 'arstechnica', 'name': 'Ars Technica', 'short_name': 'Ars Technica', 'urls': ['https://feeds.arstechnica.com/arstechnica/technology-lab']},
    {'id': 'theverge', 'name': 'The Verge', 'short_name': 'The Verge', 'urls': ['https://www.theverge.com/rss/index.xml']},
    {'id': 'cnbc_tech', 'name': 'CNBC Tech & Markets', 'short_name': 'CNBC Tech', 'urls': ['https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910', 'https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664']},
    {'id': 'marketwatch', 'name': 'MarketWatch Top Stories', 'short_name': 'MarketWatch', 'urls': ['https://feeds.content.dowjones.io/public/rss/mw_topstories']},
    {'id': 'lobsters', 'name': 'Lobsters', 'short_name': 'Lobsters', 'urls': ['https://lobste.rs/rss']},
    {'id': 'devto_ai', 'name': 'Dev.to AI', 'short_name': 'Dev.to', 'urls': ['https://dev.to/feed/tag/ai']},
]
