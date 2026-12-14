"""Conservative source checks; these do not prove semantic entailment."""
import re
from urllib.parse import urlsplit


def plain(value):
    return ' '.join(str(value).replace(chr(0x2014),', ').replace(chr(0x2013),' to ').split())


def validate_line(line, articles):
    ids = [int(value)-1 for value in re.findall(r'\[(\d+)\]',line)]
    if not ids or any(index<0 or index>=len(articles) for index in ids):
        return None
    claim = plain(re.sub(r'\[\d+\]','',line)).strip(' -*•').replace('**','').replace('`','')
    if not claim or 'http' in claim.lower():
        return None
    evidence = ' '.join(articles[index]['title']+' '+articles[index].get('summary','') for index in ids)
    numbers = set(re.findall(r'(?<!\w)\d+(?:[.,]\d+)*(?:%|[A-Za-z]+)?',claim.lower()))
    if not numbers <= set(re.findall(r'(?<!\w)\d+(?:[.,]\d+)*(?:%|[A-Za-z]+)?',evidence.lower())):
        return None
    words = set(re.findall(r'[a-z]{4,}',claim.lower()))
    support = set(re.findall(r'[a-z]{4,}',evidence.lower()))
    if len(words)<3 or len(words & support)/len(words)<.45:
        return None
    citations = []
    for index in dict.fromkeys(ids):
        article = articles[index]
        if urlsplit(article['url']).scheme not in {'http','https'}:
            return None
        citations.append({'article_id':article['id'],'title':plain(article['title']),'url':article['url']})
    markdown = claim+' '+ ' '.join('['+citation['title'].replace('[','').replace(']','')+']('+citation['url'].replace('(','%28').replace(')','%29')+')' for citation in citations)
    return {'claim':claim,'citations':citations,'markdown':markdown}
