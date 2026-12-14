import os
INTERVAL = int(os.getenv('SCRAPE_INTERVAL_SECONDS','90'))
SOURCES = {
'hackernews':['https://hnrss.org/newest?points=15','https://hnrss.org/frontpage'],
 'techcrunch':['https://techcrunch.com/feed/'],
 'arstechnica':['https://feeds.arstechnica.com/arstechnica/technology-lab'],
 'theverge':['https://www.theverge.com/rss/index.xml'],
 'cnbc_tech':[f'https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id={i}' for i in ('19854910','10000664')],
 'lobsters':['https://lobste.rs/rss'],
 'huggingface_blog':['https://huggingface.co/blog/feed.xml'],
 'nvidia_developer':['https://developer.nvidia.com/blog/feed/'],
 'marketwatch':['https://feeds.content.dowjones.io/public/rss/mw_topstories'],
 'devto_ai':['https://dev.to/feed/tag/ai'],
}
USER_AGENT = "linux:market-pulse-engine:v1.0"
