"""Generate an RSS feed from Bunzl's public newsroom listing."""
import email.utils
import html
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse, unquote
import requests
from bs4 import BeautifulSoup
from xml.etree.ElementTree import Element, SubElement, ElementTree

URL = 'https://www.bunzl.com/newsroom/'
OUTPUT = Path('docs/bunzl.xml')
DATE_PATTERN = re.compile(r'\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+20\d{2})\b', re.I)

def title_from_url(url):
    slug = unquote(urlparse(url).path.rstrip('/').split('/')[-1])
    return slug.replace('-', ' ').capitalize()

def extract_articles(markup):
    soup = BeautifulSoup(markup, 'html.parser')
    found = {}
    for link in soup.select('a[href]'):
        href = urljoin(URL, link.get('href', ''))
        parsed = urlparse(href)
        if parsed.netloc not in ('www.bunzl.com', 'bunzl.com'):
            continue
        path = parsed.path.rstrip('/')
        if not path.startswith('/newsroom/') or path == '/newsroom' or path.count('/') != 2:
            continue
        if href in found:
            continue
        # Look for the date in the closest surrounding article/card container.
        date = None
        for parent in list(link.parents)[:5]:
            if parent.name in ('article', 'li', 'div', 'section'):
                text = parent.get_text(' ', strip=True)
                match = DATE_PATTERN.search(text[:600])
                if match:
                    try:
                        date = datetime.strptime(match.group(1), '%d %b %Y').replace(tzinfo=timezone.utc)
                    except ValueError:
                        try:
                            date = datetime.strptime(match.group(1), '%d %B %Y').replace(tzinfo=timezone.utc)
                        except ValueError:
                            pass
                    if date:
                        break
        # Don't invent a publication date if it can't be found.
        found[href] = {'url': href, 'title': title_from_url(href), 'date': date}
    return sorted(found.values(), key=lambda a: a['date'] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

def build_feed(articles, destination):
    rss = Element('rss', {'version': '2.0'})
    channel = SubElement(rss, 'channel')
    for tag, value in [('title', 'Bunzl newsroom'), ('link', URL), ('description', 'Unofficial feed of Bunzl newsroom articles'), ('language', 'en-gb')]:
        SubElement(channel, tag).text = value
    SubElement(channel, 'lastBuildDate').text = email.utils.format_datetime(datetime.now(timezone.utc))
    for article in articles:
        item = SubElement(channel, 'item')
        SubElement(item, 'title').text = article['title']
        SubElement(item, 'link').text = article['url']
        SubElement(item, 'guid', {'isPermaLink': 'true'}).text = article['url']
        if article['date']:
            SubElement(item, 'pubDate').text = email.utils.format_datetime(article['date'])
    destination.parent.mkdir(parents=True, exist_ok=True)
    ElementTree(rss).write(destination, encoding='utf-8', xml_declaration=True)

def main():
    response = requests.get(URL, headers={'User-Agent': 'BunzlNewsRSSPrototype/1.0 (personal research; daily checks)'}, timeout=30)
    response.raise_for_status()
    articles = extract_articles(response.text)
    if not articles:
        raise RuntimeError('No newsroom articles found. Check website markup, access, or JavaScript rendering. Existing feed left untouched.')
    build_feed(articles, OUTPUT)
    print(f'Wrote {len(articles)} articles to {OUTPUT}')
    for a in articles[:5]:
        print(a['date'].date() if a['date'] else 'date unavailable', a['title'], a['url'])

if __name__ == '__main__':
    main()
