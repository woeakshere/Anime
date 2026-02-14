import urllib.parse
from bs4 import BeautifulSoup
from curl_cffi import requests
import random

class NyaaScraper:
    BASE_URL = "https://nyaa.si/"
    
    USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ]

    def __init__(self, dns_server="1.1.1.1"):
        # curl_cffi supports impersonating browser fingerprints
        self.session = requests.Session()
        self.dns_server = dns_server

    def search(self, query):
        encoded_query = urllib.parse.quote(query)
        url = f"{self.BASE_URL}?f=0&c=1_2&q={encoded_query}"
        
        headers = {
            "User-Agent": random.choice(self.USER_AGENTS),
            "Accept-Language": "en-US,en;q=0.9",
        }

        try:
            # Using impersonate to mimic a real browser
            response = self.session.get(
                url, 
                impersonate="chrome", 
                headers=headers,
                timeout=15
            )
            
            if response.status_code != 200:
                return []

            soup = BeautifulSoup(response.text, 'html.parser')
            results = []
            
            rows = soup.select('table.torrent-list tbody tr')
            for row in rows:
                cols = row.find_all('td')
                if len(cols) < 2:
                    continue
                    
                title_link = cols[1].find_all('a')[-1]
                title = title_link.get('title') or title_link.text.strip()
                
                links = cols[2].find_all('a')
                torrent_link = self.BASE_URL + links[0].get('href') if len(links) > 0 else None
                magnet_link = links[1].get('href') if len(links) > 1 else None
                
                size = cols[3].text.strip()
                
                results.append({
                    'title': title,
                    'torrent': torrent_link,
                    'magnet': magnet_link,
                    'size': size
                })
                
            return results[:10]
        except Exception as e:
            print(f"Scraper error: {e}")
            return []

if __name__ == "__main__":
    scraper = NyaaScraper()
    print("Scraper with DNS/Stealth initialized.")
