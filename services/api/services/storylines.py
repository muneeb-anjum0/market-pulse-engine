"""Source-diverse breaking-story clusters using PostgreSQL cosine comparisons."""
import re
import threading
import time
from collections import Counter, defaultdict
from services.api.services.narrative import plain_text
from services.shared.feeds import get_feeds

LOCK = threading.Lock()
CACHE = {'at':0, 'suggestions':[]}
SQL = """WITH recent AS MATERIALIZED (
 SELECT a.id,a.title,a.source,COALESCE(a.published_at,a.scraped_at) AS event_at,
        e.sentiment_label,e.embedding
 FROM raw_articles a JOIN enriched_insights e ON e.article_id=a.id
 WHERE a.domain='news' AND COALESCE(a.published_at,a.scraped_at)>=NOW()-INTERVAL '12 hours'
   AND COALESCE(a.published_at,a.scraped_at)<=NOW()+INTERVAL '10 minutes'
 ORDER BY event_at DESC,a.id DESC LIMIT 1200
) SELECT a.id,a.title,a.source,a.event_at,a.sentiment_label,
 b.id AS peer_id,b.title AS peer_title,b.source AS peer_source,
 b.event_at AS peer_event_at,b.sentiment_label AS peer_sentiment_label,
 1-(a.embedding <=> b.embedding) AS similarity
 FROM recent a JOIN recent b ON a.id<b.id AND a.source<>b.source
 WHERE (a.embedding <=> b.embedding)<=0.20
 ORDER BY similarity DESC,a.id,b.id"""


def story_question(headline, anchor):
    topic = plain_text(headline).strip(' .!?')
    topic = re.sub(r'^(?:live updates?|breaking news|analysis|exclusive)[: ]+', '', topic, flags=re.I)
    topic = re.split(r'\s+\|\s+', topic, maxsplit=1)[0]
    topic = re.sub(r'\s+-\s+(?:Reuters|AP News|BBC|CBC|Dawn)$', '', topic, flags=re.I)
    topic = re.sub(r',\s*sources? say$', '', topic, flags=re.I)
    short = topic if len(topic) <= 135 else topic[:135].rsplit(' ', 1)[0]
    passive = re.match(r"^(.{3,100}?)\s+(sued|charged|arrested|accused|killed)\s+(by|over|in|of)\s+(.+)$", short, re.I)
    if passive:
        subject, action, relation, detail = passive.groups()
        plural = ', ' in subject or ' and ' in subject.casefold()
        return f"Why {'were' if plural else 'was'} {subject} {action} {relation} {detail}?"
    incident = re.match(r'^(.{5,100}?\b(?:strike|attack|crash|fire|outage)\b.*?)\s+(?:kills?|injures?|leaves?|disrupts?)\b', short, re.I)
    if incident:
        return f"What happened in the {incident[1]}?"
    planned = re.match(r'^(.{2,70}?) to (pay|launch|release|buy|sell|cut|raise|hold|meet) (.+)$', short)
    if planned:
        return f"Why is {planned[1]} set to {planned[2]} {planned[3]}?"
    questions = (
        'What are the key details of this story?',
        'What is the latest on this development?',
        'What led to this?',
    )
    return f'{short}. {questions[anchor % len(questions)]}'


def cluster(edges, limit=12):
    records, neighbors = {}, defaultdict(set)
    for edge in edges:
        if edge['similarity']<.80 or edge['source']==edge['peer_source']:
            continue
        for prefix, identifier in (('',edge['id']),('peer_',edge['peer_id'])):
            records[identifier] = {key:edge[prefix+key] for key in ('title','source','event_at','sentiment_label')}
        neighbors[edge['id']].add(edge['peer_id'])
        neighbors[edge['peer_id']].add(edge['id'])
    categories = {feed['id']:feed['category'] for feed in get_feeds()}
    ranked = []
    for anchor, peers in neighbors.items():
        ids = {anchor, *peers}
        rows = [records[identifier] for identifier in ids]
        publisher = {'bbc_world':'bbc','bbc_sport':'bbc','dawn_sport':'dawn'}
        source_count = len({publisher.get(row['source'],row['source']) for row in rows})
        if source_count<2:
            continue
        dominant = Counter(row['sentiment_label'] for row in rows).most_common(1)[0][0]
        category = Counter(categories.get(row['source'],'Tech') for row in rows).most_common(1)[0][0]
        newest = max(rows,key=lambda row:row['event_at'])
        ranked.append({'text':story_question(newest['title'], anchor),
                       'headline_key':plain_text(newest['title']).casefold(),
                       'source_count':source_count,'category':category,'dominant_sentiment':dominant,
                       'article_ids':sorted(ids),'sources':sorted({row['source'] for row in rows}),
                       'latest_at':newest['event_at'],'anchor_id':anchor})
    ranked.sort(key=lambda item:(-item['source_count'], -item['latest_at'].timestamp(),item['anchor_id']))
    selected, covered, titles = [], set(), set()
    for item in ranked:
        # A new prompt must introduce at least two unseen members, preventing
        # near-identical star clusters from flooding the radar.
        ids=set(item['article_ids'])
        title=item.pop('headline_key')
        overlaps=any(len(ids & set(previous['article_ids']))/len(ids | set(previous['article_ids']))>=.5 for previous in selected)
        if title in titles or overlaps or len(ids-covered)<2:

            continue
        selected.append(item)
        titles.add(title)
        covered.update(item['article_ids'])
        if len(selected)==limit:
            break
    return selected


def suggestions(query):
    with LOCK:
        if time.time()-CACHE['at']>60:
            CACHE.update(suggestions=cluster(query(SQL)),at=time.time())
        return {'suggestions':CACHE['suggestions'],'generated_at':CACHE['at'],
                'window_hours':12,'similarity_threshold':0.80,'max_prompts':12,
                'note':'Only source-diverse clusters are shown; fewer than five means there are fewer distinct developing storylines right now.'}
