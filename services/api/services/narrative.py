"""Source-grounded narrative fields for the conversational interface."""
from services.shared.article_text import clean_body, publisher
from services.shared.feeds import get_feeds
import re
from html import unescape
from html.parser import HTMLParser


def plain_text(value):
    return ' '.join(unescape(str(value or '')).replace(chr(0x2014), ', ').replace(chr(0x2013), ' to ').split())


class FeedText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {'script', 'style'}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def summary_snippet(body, title, maximum=240):
    parser = FeedText()
    parser.feed(str(body or ''))
    text = clean_body(plain_text(' '.join(parser.parts)))
    if not text:
        text = plain_text(title)
    if len(text) <= maximum:
        return text
    prefix = text[:maximum-3].rsplit(' ', 1)[0].rstrip(' ,;:')
    sentence = re.search(r'^(.{60,}[.!?])\s', prefix)
    return sentence.group(1) if sentence else prefix + '...'


def format_article(article):
    article = dict(article)
    article['title'] = plain_text(article.get('title'))
    if isinstance(article.get('url'), str):
        article['url'] = article['url'].replace(chr(0x2014), '%E2%80%94').replace(chr(0x2013), '%E2%80%93')
    if article.get('domain') == 'news':
        article['source_name'] = publisher(article, {f['id']: f['name'] for f in get_feeds(False)})
    body = article.pop('body', None)
    article['excerpt'] = summary_snippet(body, article['title'], maximum=3000)
    article['summary'] = summary_snippet(body, article['title'], maximum=550)
    for entity in article.get('entities', []):
        entity['text'] = plain_text(entity['text'])
    return article
