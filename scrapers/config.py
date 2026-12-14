import os
INTERVAL = int(os.getenv('SCRAPE_INTERVAL_SECONDS','90'))
SOURCES = {
'hackernews':['https://hnrss.org/newest?points=15','https://hnrss.org/frontpage'],
 'techcrunch':['https://techcrunch.com/feed/'],
 'arstechnica':['https://feeds.arstechnica.com/arstechnica/technology-lab'],
 'theverge':['https://www.theverge.com/rss/index.xml'],
 'cnbc_tech':[f'https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id={i}' for i in ('19854910','10000664')],
 **{k:[f'https://www.reddit.com/r/{s}/.rss'] for k,s in [('reddit_technology','technology'),('reddit_ml','MachineLearning'),('reddit_localllama','LocalLLaMA'),('reddit_stocks','stocks')]}}

REDDIT_USER_AGENT = "linux:market-pulse-engine:v1.0"
