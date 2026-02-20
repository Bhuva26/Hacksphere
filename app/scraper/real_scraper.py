"""
Real Web Scraper Implementation for Legal Metrology Compliance Checker
"""

import asyncio
import aiohttp
import json
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
import time
import re
from typing import Dict, Any, Optional, List
from urllib.parse import urlparse
import logging

from ..utils.logger import get_logger
from ..utils.user_agents import get_random_user_agent

logger = get_logger(__name__)


class RealWebScraper:
    """Real web scraper for e-commerce platforms"""
    
    def __init__(self):
        self.session = None
        self.driver = None
        self.request_count = 0
        self.last_request_time = 0
    
    async def __aenter__(self):
        """Async context manager entry"""
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30),
            connector=aiohttp.TCPConnector(limit=5)
        )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        if self.session:
            await self.session.close()
        if self.driver:
            self.driver.quit()
    
    def _get_driver(self) -> webdriver.Chrome:
        """Get Chrome WebDriver with options"""
        options = Options()
        options.add_argument('--headless')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-gpu')
        options.add_argument('--window-size=1920,1080')
        options.add_argument(f'--user-agent={get_random_user_agent()}')
        
        try:
            driver = webdriver.Chrome(options=options)
            return driver
        except Exception as e:
            logger.error(f"Failed to create WebDriver: {str(e)}")
            raise
    
    def _identify_platform(self, url: str) -> str:
        """Identify e-commerce platform from URL"""
        domain = urlparse(url).netloc.lower()
        
        if 'amazon.in' in domain:
            return 'amazon'
        elif 'flipkart.com' in domain:
            return 'flipkart'
        elif 'amazon.com' in domain:
            return 'amazon_us'
        else:
            return 'unknown'
    
    async def _scrape_amazon(self, url: str) -> Dict[str, Any]:
        """Scrape Amazon.in product page"""
        try:
            # Use Selenium for JavaScript-heavy pages
            if not self.driver:
                self.driver = self._get_driver()
            
            logger.info(f"Scraping Amazon product: {url}")
            self.driver.get(url)
            
            # Wait for page to load
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, "productTitle"))
            )
            
            # Extract product information
            soup = BeautifulSoup(self.driver.page_source, 'html.parser')
            
            product_data = {}
            
            # Product title
            try:
                title_elem = self.driver.find_element(By.ID, "productTitle")
                product_data['title'] = title_elem.text.strip()
            except:
                product_data['title'] = ""
            
            # Brand
            try:
                brand_elem = self.driver.find_element(By.CSS_SELECTOR, "#bylineInfo_feature_div a")
                product_data['brand'] = brand_elem.text.strip()
            except:
                product_data['brand'] = ""
            
            # Price
            try:
                price_elem = self.driver.find_element(By.CSS_SELECTOR, ".a-price-whole")
                product_data['price'] = price_elem.text.strip()
            except:
                try:
                    price_elem = self.driver.find_element(By.CSS_SELECTOR, ".a-price .a-offscreen")
                    product_data['price'] = price_elem.text.strip()
                except:
                    product_data['price'] = ""
            
            # Category
            try:
                breadcrumb = self.driver.find_element(By.CSS_SELECTOR, "#wayfinding-breadcrumbs_feature_div ul")
                categories = [li.text.strip() for li in breadcrumb.find_elements(By.TAG_NAME, "li")]
                product_data['category'] = " > ".join(categories[-2:]) if len(categories) > 1 else ""
            except:
                product_data['category'] = ""
            
            # Product images
            try:
                images = []
                img_elements = self.driver.find_elements(By.CSS_SELECTOR, ".landingImage, .itemNoImg, .a-dynamic-image")
                for img in img_elements:
                    img_url = img.get_attribute('src')
                    if img_url and img_url.startswith('http'):
                        images.append(img_url)
                product_data['images'] = images[:5]  # Limit to 5 images
            except:
                product_data['images'] = []
            
            # Product description
            try:
                desc_elem = self.driver.find_element(By.ID, "feature-bullets")
                product_data['description'] = desc_elem.text.strip()
            except:
                product_data['description'] = ""
            
            # Seller information
            try:
                seller_elem = self.driver.find_element(By.CSS_SELECTOR, "#sellerProfileTriggerId a")
                product_data['seller'] = seller_elem.text.strip()
            except:
                product_data['seller'] = ""
            
            # Additional details
            try:
                details = {}
                detail_sections = self.driver.find_elements(By.CSS_SELECTOR, "#detailBullets_feature_div ul li")
                for detail in detail_sections:
                    text = detail.text.strip()
                    if ':' in text:
                        key, value = text.split(':', 1)
                        details[key.strip()] = value.strip()
                product_data['details'] = details
            except:
                product_data['details'] = {}
            
            product_data['platform'] = 'amazon'
            product_data['scraped_at'] = time.strftime('%Y-%m-%dT%H:%M:%S')
            
            logger.info(f"Successfully scraped Amazon product: {product_data.get('title', 'Unknown')}")
            return product_data
            
        except TimeoutException:
            logger.error(f"Timeout scraping Amazon product: {url}")
            return {"error": "Page load timeout"}
        except WebDriverException as e:
            logger.error(f"WebDriver error scraping Amazon: {str(e)}")
            return {"error": f"WebDriver error: {str(e)}"}
        except Exception as e:
            logger.error(f"Error scraping Amazon product: {str(e)}")
            return {"error": str(e)}
    
    async def _scrape_flipkart(self, url: str) -> Dict[str, Any]:
        """Scrape Flipkart product page"""
        try:
            # Use aiohttp for simpler pages
            headers = {'User-Agent': get_random_user_agent()}
            
            async with self.session.get(url, headers=headers) as response:
                if response.status != 200:
                    return {"error": f"HTTP {response.status}"}
                
                html = await response.text()
                soup = BeautifulSoup(html, 'html.parser')
            
            product_data = {}
            
            # Product title
            try:
                title_elem = soup.find('span', {'class': 'B_NuCI'})
                product_data['title'] = title_elem.text.strip() if title_elem else ""
            except:
                product_data['title'] = ""
            
            # Brand
            try:
                brand_elem = soup.find('div', {'class': '_2WkVRV'})
                product_data['brand'] = brand_elem.text.strip() if brand_elem else ""
            except:
                product_data['brand'] = ""
            
            # Price
            try:
                price_elem = soup.find('div', {'class': '_30jeq3'})
                product_data['price'] = price_elem.text.strip() if price_elem else ""
            except:
                product_data['price'] = ""
            
            # Category
            try:
                breadcrumb = soup.find('nav', {'class': '_1mrKx3'})
                if breadcrumb:
                    categories = [a.text.strip() for a in breadcrumb.find_all('a')]
                    product_data['category'] = " > ".join(categories[-2:]) if len(categories) > 1 else ""
                else:
                    product_data['category'] = ""
            except:
                product_data['category'] = ""
            
            # Product images
            try:
                images = []
                img_elements = soup.find_all('img', {'class': '_396cs4'})
                for img in img_elements:
                    img_url = img.get('src')
                    if img_url and img_url.startswith('http'):
                        images.append(img_url)
                product_data['images'] = images[:5]
            except:
                product_data['images'] = []
            
            # Product description
            try:
                desc_elem = soup.find('div', {'class': '_1YokD2'})
                product_data['description'] = desc_elem.text.strip() if desc_elem else ""
            except:
                product_data['description'] = ""
            
            # Seller information
            try:
                seller_elem = soup.find('div', {'class': '_1RL5g7'})
                product_data['seller'] = seller_elem.text.strip() if seller_elem else ""
            except:
                product_data['seller'] = ""
            
            # Additional details
            try:
                details = {}
                detail_table = soup.find('table', {'class': '_14cfVK'})
                if detail_table:
                    rows = detail_table.find_all('tr')
                    for row in rows:
                        cells = row.find_all('td')
                        if len(cells) == 2:
                            key = cells[0].text.strip()
                            value = cells[1].text.strip()
                            details[key] = value
                product_data['details'] = details
            except:
                product_data['details'] = {}
            
            product_data['platform'] = 'flipkart'
            product_data['scraped_at'] = time.strftime('%Y-%m-%dT%H:%M:%S')
            
            logger.info(f"Successfully scraped Flipkart product: {product_data.get('title', 'Unknown')}")
            return product_data
            
        except Exception as e:
            logger.error(f"Error scraping Flipkart product: {str(e)}")
            return {"error": str(e)}
    
    async def _scrape_generic(self, url: str) -> Dict[str, Any]:
        """Generic scraper for unknown platforms"""
        try:
            headers = {'User-Agent': get_random_user_agent()}
            
            async with self.session.get(url, headers=headers) as response:
                if response.status != 200:
                    return {"error": f"HTTP {response.status}"}
                
                html = await response.text()
                soup = BeautifulSoup(html, 'html.parser')
            
            product_data = {}
            
            # Try to extract basic information
            # Title
            title_selectors = ['h1', 'title', '[property="og:title"]']
            for selector in title_selectors:
                elem = soup.select_one(selector) if selector.startswith('[') else soup.find(selector)
                if elem:
                    product_data['title'] = elem.get('content', '') if selector.startswith('[') else elem.text.strip()
                    break
            
            # Images
            img_selectors = ['img[src]', '[property="og:image"]']
            images = []
            for selector in img_selectors:
                elems = soup.select(selector) if selector.startswith('[') else soup.find_all(selector)
                for elem in elems:
                    img_url = elem.get('src') if selector.startswith('[') else elem.get('href', '')
                    if img_url and img_url.startswith('http'):
                        images.append(img_url)
                if images:
                    break
            
            product_data.update({
                'platform': 'unknown',
                'brand': '',
                'category': '',
                'price': '',
                'description': '',
                'seller': '',
                'images': images[:5],
                'details': {},
                'scraped_at': time.strftime('%Y-%m-%dT%H:%M:%S')
            })
            
            logger.info(f"Scraped generic product: {product_data.get('title', 'Unknown')}")
            return product_data
            
        except Exception as e:
            logger.error(f"Error scraping generic product: {str(e)}")
            return {"error": str(e)}
    
    async def _rate_limit(self):
        """Implement rate limiting"""
        current_time = time.time()
        if self.request_count > 0:
            time_since_last = current_time - self.last_request_time
            if time_since_last < 1.0:  # 1 second delay
                await asyncio.sleep(1.0 - time_since_last)
        
        self.request_count += 1
        self.last_request_time = current_time
    
    async def scrape_product(self, url: str) -> Dict[str, Any]:
        """
        Scrape product information from URL
        
        Args:
            url: Product URL to scrape
            
        Returns:
            Dictionary with product information
        """
        await self._rate_limit()
        
        platform = self._identify_platform(url)
        logger.info(f"Scraping {platform} product: {url}")
        
        if platform == 'amazon':
            return await self._scrape_amazon(url)
        elif platform == 'flipkart':
            return await self._scrape_flipkart(url)
        else:
            return await self._scrape_generic(url)
    
    def validate_product_data(self, data: Dict[str, Any]) -> bool:
        """Validate scraped product data"""
        required_fields = ['title', 'platform', 'scraped_at']
        
        for field in required_fields:
            if field not in data or not data[field]:
                logger.warning(f"Missing required field: {field}")
                return False
        
        # Check for errors
        if 'error' in data:
            logger.error(f"Scraping error: {data['error']}")
            return False
        
        return True
    
    async def scrape_batch(self, urls: List[str]) -> List[Dict[str, Any]]:
        """
        Scrape multiple products
        
        Args:
            urls: List of product URLs
            
        Returns:
            List of product data dictionaries
        """
        results = []
        
        for i, url in enumerate(urls):
            logger.info(f"Scraping {i+1}/{len(urls)}: {url}")
            
            try:
                product_data = await self.scrape_product(url)
                
                if self.validate_product_data(product_data):
                    results.append(product_data)
                else:
                    results.append({
                        "url": url,
                        "error": product_data.get("error", "Validation failed"),
                        "scraped_at": time.strftime('%Y-%m-%dT%H:%M:%S')
                    })
                
                # Add delay between requests
                if i < len(urls) - 1:
                    await asyncio.sleep(1.0)
                    
            except Exception as e:
                logger.error(f"Error scraping {url}: {str(e)}")
                results.append({
                    "url": url,
                    "error": str(e),
                    "scraped_at": time.strftime('%Y-%m-%dT%H:%M:%S')
                })
        
        return results


# Factory function
def create_real_scraper() -> RealWebScraper:
    """Create real scraper instance"""
    return RealWebScraper()
