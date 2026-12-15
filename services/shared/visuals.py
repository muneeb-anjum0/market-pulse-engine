import re
from collections import Counter, defaultdict


def plan_visuals(articles):
    outlets = defaultdict(Counter)
    figures = defaultdict(list)
    for row in articles:
        source = row.get('source_name') or row['source']
        outlets[source][row['sentiment_label']] += 1
        excerpt = row['title'] + ' ' + row.get('summary', '')
        for value, metric in re.findall(r'\b(\d[\d,]*(?:\.\d+)?)%\s+(?:of\s+)?([a-z]+(?:\s+[a-z]+){1,2})', excerpt, re.I):
            figures[metric.lower()].append({'value': float(value.replace(',', '')), 'source': source, 'article_id': row['id']})

    visuals = []
    for metric, points in figures.items():
        unique = list({point['source']: point for point in points}.values())
        if len(unique) >= 2 and len({point['value'] for point in unique}) >= 2:
            visuals.append({'type': 'comparison_bar', 'title': 'Reported percentages: ' + metric, 'unit': '%', 'items': unique})
            break
    dominant = {counts.most_common(1)[0][0] for counts in outlets.values()}
    if len(outlets) >= 4 and {'positive', 'negative'} <= dominant:
        visuals.append({'type': 'outlet_matrix', 'title': 'Tone by outlet', 'items': [
            {'source': source, 'counts': dict(counts)} for source, counts in outlets.items()
        ]})
    return visuals
