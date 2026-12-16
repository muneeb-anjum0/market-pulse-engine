from uuid import uuid4

DOMAINS = ('news', 'research')
REFRESH_QUEUE = 'refresh:jobs'


def version_key(domain):
    return 'rag:version:' + domain


def revisions(domains):
    return {version_key(domain): uuid4().hex for domain in domains}
