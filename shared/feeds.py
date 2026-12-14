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


for feed in FEEDS:
    feed['category'] = 'Markets' if feed['id'] in {'marketwatch', 'cnbc_tech'} else 'Tech'

FEEDS.extend([
    {'id':'dawn','name':'Dawn','short_name':'Dawn','category':'Pakistan','urls':['https://www.dawn.com/feeds/home']},
    {'id':'geo_news','name':'Geo News','short_name':'Geo News','category':'Pakistan','urls':['https://www.geo.tv/rss/1/1']},
    {'id':'express_tribune','name':'The Express Tribune','short_name':'Express Tribune','category':'Pakistan','urls':['https://tribune.com.pk/feed/home']},
    {'id':'the_news','name':'The News International','short_name':'The News','category':'Pakistan','urls':['https://www.thenews.com.pk/rss/1/1']},
    {'id':'business_recorder','name':'Business Recorder','short_name':'Business Recorder','category':'Pakistan','urls':['https://www.brecorder.com/feeds/latest-news']},
    {'id':'al_jazeera','name':'Al Jazeera English','short_name':'Al Jazeera','category':'World/Middle East','urls':['https://www.aljazeera.com/xml/rss/all.xml']},
    {'id':'bbc_world','name':'BBC World','short_name':'BBC World','category':'World/Middle East','urls':['https://feeds.bbci.co.uk/news/world/rss.xml']},
    {'id':'npr_world','name':'NPR World','short_name':'NPR World','category':'World/Middle East','urls':['https://feeds.npr.org/1004/rss.xml']},
    {'id':'nyt_world','name':'New York Times World','short_name':'NYT World','category':'World/Middle East','urls':['https://rss.nytimes.com/services/xml/rss/nyt/World.xml']},
    {'id':'jerusalem_post','name':'The Jerusalem Post','short_name':'Jerusalem Post','category':'World/Middle East','urls':['https://www.jpost.com/rss/rssfeedsfrontpage.aspx']},
    {'id':'middle_east_monitor','name':'Middle East Monitor','short_name':'Middle East Monitor','category':'World/Middle East','urls':['https://www.middleeastmonitor.com/feed/']},
    {'id':'middle_east_eye','name':'Middle East Eye','short_name':'Middle East Eye','category':'World/Middle East','urls':['https://www.middleeasteye.net/rss']},
    {'id':'espn','name':'ESPN Top Headlines','short_name':'ESPN','category':'Sports','urls':['https://www.espn.com/espn/rss/news']},
    {'id':'bbc_sport','name':'BBC Sport','short_name':'BBC Sport','category':'Sports','urls':['https://feeds.bbci.co.uk/sport/rss.xml']},
    {'id':'dawn_sport','name':'Dawn Sport','short_name':'Dawn Sport','category':'Sports','urls':['https://www.dawn.com/feeds/sport']},
])
