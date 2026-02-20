"""
LexCheck — Automated Compliance Checker
Legal Metrology (Packaged Commodities) Rules, 2011
"""

from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from pymongo import MongoClient
from bson import ObjectId
from datetime import datetime
import threading
import time
import os
import csv
import io
import json
import certifi
import ssl

app = Flask(__name__)
CORS(app, resources={
    r"/api/*": {
        "origins": ["http://localhost:5173", "http://localhost:3000", "http://localhost:5000"],
        "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        "allow_headers": ["Content-Type", "Authorization"],
        "supports_credentials": True
    }
})

# ─── MongoDB Atlas ─────────────────────────────────────────────────────────────
MONGO_URI = os.environ.get(
    "MONGO_URI",
    "mongodb://localhost:27017/lexcheck"
)

try:
    client = MongoClient(
        MONGO_URI,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=10000
    )
    # Test connection
    client.admin.command('ping')
    db = client["lexcheck"]
    products_col  = db["products"]
    jobs_col      = db["scan_jobs"]
    print("✅ Connected to MongoDB")
except Exception as e:
    print(f"⚠️ MongoDB connection failed: {e}")
    print("🔄 Using in-memory fallback mode")
    # Fallback to in-memory storage
    products_col = []
    jobs_col = []

# ─── In-memory fallback helpers ─────────────────────────────────────────────────
def is_memory_storage():
    return isinstance(products_col, list)

def memory_insert_one(collection, data):
    if isinstance(collection, list):
        data['_id'] = str(len(collection) + 1)
        collection.append(data.copy())
        class Result:
            def __init__(self, inserted_id):
                self.inserted_id = inserted_id
        return Result(data['_id'])
    return collection.insert_one(data)

def memory_find_one(collection, query, projection=None):
    if isinstance(collection, list):
        if '_id' in query:
            for item in collection:
                if str(item.get('_id')) == str(query['_id']):
                    result = item.copy()
                    if projection:
                        for key in list(result.keys()):
                            if key not in projection and key != '_id':
                                result.pop(key, None)
                    return result
        elif 'url' in query:
            for item in collection:
                if item.get('url') == query['url']:
                    result = item.copy()
                    if projection:
                        for key in list(result.keys()):
                            if key not in projection and key != '_id':
                                result.pop(key, None)
                    return result
        return None
    return collection.find_one(query, projection)

def memory_find(collection, query, projection=None):
    if isinstance(collection, list):
        results = collection.copy()
        if projection:
            for item in results:
                for key in list(item.keys()):
                    if key not in projection and key != '_id':
                        item.pop(key, None)
        class Cursor:
            def __init__(self, data):
                self.data = data
            def sort(self, *args):
                return self
            def skip(self, n):
                return self
            def limit(self, n):
                return self.data[:n]
        return Cursor(results)
    return collection.find(query, projection)

def memory_count_documents(collection, query):
    if isinstance(collection, list):
        return len(collection)
    return collection.count_documents(query)

def memory_update_one(collection, query, update):
    if isinstance(collection, list):
        if '_id' in query:
            for item in collection:
                if str(item.get('_id')) == str(query['_id']):
                    if '$inc' in update:
                        for key, val in update['$inc'].items():
                            item[key] = item.get(key, 0) + val
                    elif '$set' in update:
                        item.update(update['$set'])
                    class Result:
                        def __init__(self):
                            self.modified_count = 1
                    return Result()
        return None
    return collection.update_one(query, update)

def memory_aggregate(collection, pipeline):
    if isinstance(collection, list):
        # Simple aggregation for stats
        results = []
        if pipeline and len(pipeline) > 0 and '$group' in pipeline[0]:
            group = pipeline[0]['$group']
            if '_id' in group and group['_id'] == '$compliance.overall_status':
                status_counts = {}
                for item in collection:
                    status = item.get('compliance', {}).get('overall_status', 'unknown')
                    status_counts[status] = status_counts.get(status, 0) + 1
                for status, count in status_counts.items():
                    results.append({'_id': status, 'count': count})
            elif '_id' in group and group['_id'] == '$compliance.risk_level':
                risk_counts = {}
                for item in collection:
                    risk = item.get('compliance', {}).get('risk_level', 'unknown')
                    risk_counts[risk] = risk_counts.get(risk, 0) + 1
                for risk, count in risk_counts.items():
                    results.append({'_id': risk, 'count': count})
            elif '_id' in group and group['_id'] == '$platform':
                platform_data = {}
                for item in collection:
                    platform = item.get('platform', 'unknown')
                    if platform not in platform_data:
                        platform_data[platform] = {'count': 0, 'total_score': 0}
                    platform_data[platform]['count'] += 1
                    platform_data[platform]['total_score'] += item.get('compliance', {}).get('compliance_score', 0)
                for platform, data in platform_data.items():
                    results.append({
                        '_id': platform, 
                        'count': data['count'], 
                        'avg_score': data['total_score'] / data['count'] if data['count'] > 0 else 0
                    })
        return results
    return collection.aggregate(pipeline)

# ─── Legal Metrology Field Definitions ────────────────────────────────────────
REQUIRED_FIELDS = {
    "manufacturer": {
        "label": "Manufacturer / Importer Details",
        "keywords": [
            "manufacturer", "manufactured by", "mfr", "mfg by",
            "marketed by", "imported by", "importer", "brand owner",
            "packed by", "distributed by"
        ],
        "weight": 20  # importance weight for scoring
    },
    "net_quantity": {
        "label": "Net Quantity",
        "keywords": [
            "net qty", "net quantity", "net wt", "net weight",
            "net vol", "net volume", "net content", "nett weight",
            "contents", "pack of", "count"
        ],
        "weight": 15
    },
    "mrp": {
        "label": "MRP (incl. of all taxes)",
        "keywords": [
            "mrp", "m.r.p", "maximum retail price", "max retail price",
            "price incl", "incl. of all taxes", "inclusive of all taxes",
            "₹", "rs.", "inr", "price:"
        ],
        "weight": 25
    },
    "manufacture_date": {
        "label": "Date of Manufacture / Import",
        "keywords": [
            "mfg date", "mfg.", "date of manufacture", "manufactured on",
            "dom:", "production date", "best before", "expiry date",
            "use by", "bb:", "exp:", "exp date", "best by"
        ],
        "weight": 15
    },
    "country_of_origin": {
        "label": "Country of Origin",
        "keywords": [
            "country of origin", "made in", "product of",
            "origin:", "manufactured in", "produced in"
        ],
        "weight": 15
    },
    "customer_care": {
        "label": "Customer Care Details",
        "keywords": [
            "customer care", "helpline", "toll free", "toll-free",
            "1800", "customer service", "contact us", "support",
            "grievance", "consumer care", "call us"
        ],
        "weight": 10
    }
}

# ─── Scraper Module ────────────────────────────────────────────────────────────
def scrape_product(url: str) -> dict:
    """
    Scrapes a product page and returns all extractable text.
    Uses requests + BeautifulSoup with fallback handling.
    """
    try:
        import requests
        from bs4 import BeautifulSoup
        import signal

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-IN,en;q=0.9,hi;q=0.8",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

        # Add timeout to prevent hanging
        resp = requests.get(url, headers=headers, timeout=10)  # Reduced from 20 to 10
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # ── Extract title ──────────────────────────────────────────────────
        title = ""
        for sel in [
            "#productTitle", ".pdp-name", ".product-title",
            "h1.title", "[data-testid='product-title']", "h1"
        ]:
            el = soup.select_one(sel)
            if el:
                title = el.get_text(strip=True)[:200]
                break

        # ── Extract image URLs ─────────────────────────────────────────────
        image_urls = []
        for img in soup.find_all("img"):
            src = img.get("src") or img.get("data-src") or ""
            if src.startswith("http") and any(
                ext in src.lower() for ext in [".jpg", ".jpeg", ".png", ".webp"]
            ):
                image_urls.append(src)
        image_urls = list(set(image_urls))[:8]  # keep first 8 unique

        # ── Extract all structured text ────────────────────────────────────
        for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside"]):
            tag.decompose()

        # Prioritize product-specific sections
        priority_selectors = [
            "#productDescription", "#feature-bullets", "#tech-specs-table",
            "#detailBullets_feature_div", "#prodDetails", ".a-section",
            ".product-description", ".spec-list", ".product-details-content",
            ".pdp-description", ".item-description", "[class*='description']",
            "[class*='specification']", "[class*='detail']"
        ]
        priority_text = ""
        for sel in priority_selectors:
            els = soup.select(sel)
            for el in els:
                priority_text += " " + el.get_text(separator=" ", strip=True)

        full_text = soup.get_text(separator=" ", strip=True)

        # Combine and normalize
        combined = (full_text + " " + priority_text).lower()
        combined = " ".join(combined.split())  # collapse whitespace

        return {
            "title": title or url.split("/")[-1][:100],
            "text": combined,
            "image_urls": image_urls,
            "page_length": len(resp.text),
            "status": "ok"
        }

    except Exception as e:
        return {
            "title": url,
            "text": "",
            "image_urls": [],
            "page_length": 0,
            "status": f"error: {str(e)}"
        }


# ─── OCR Module ────────────────────────────────────────────────────────────────
def run_ocr_on_images(image_urls: list) -> str:
    """
    Downloads product images and runs Tesseract OCR.
    Returns combined extracted text from all images.
    """
    ocr_text = ""
    try:
        import requests
        import pytesseract
        from PIL import Image

        # Configure Tesseract path for Windows
        pytesseract.pytesseract.pytesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

        for img_url in image_urls[:4]:  # OCR up to 4 images
            try:
                resp = requests.get(img_url, timeout=10, stream=True)
                img = Image.open(io.BytesIO(resp.content)).convert("RGB")

                # Resize for better OCR accuracy
                w, h = img.size
                if w < 800:
                    scale = 800 / w
                    img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)

                # Run OCR with Hindi + English support
                text = pytesseract.image_to_string(
                    img,
                    lang="eng+hin",
                    config="--psm 6"
                )
                ocr_text += " " + text.lower()
            except Exception:
                continue

    except ImportError:
        ocr_text = ""  # pytesseract not installed — skip OCR

    return ocr_text.strip()


# ─── NLP Field Extractor ───────────────────────────────────────────────────────
def extract_fields_nlp(text: str) -> dict:
    """
    Uses keyword matching + regex patterns to extract specific field values.
    Can be extended with spaCy NER or BERT-based extraction.
    """
    import re
    extracted = {}

    # MRP extraction
    mrp_match = re.search(
        r"(?:mrp|m\.r\.p|maximum retail price)[^\d₹]*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d{1,2})?)",
        text, re.IGNORECASE
    )
    if mrp_match:
        extracted["mrp_value"] = mrp_match.group(1).replace(",", "")

    # Net quantity extraction
    qty_match = re.search(
        r"(?:net (?:wt|weight|qty|quantity|vol|volume|content)[^\d]*)([\d.]+\s*(?:g|kg|ml|l|oz|lb|pcs|pieces?|count|pack))",
        text, re.IGNORECASE
    )
    if qty_match:
        extracted["quantity_value"] = qty_match.group(1).strip()

    # Country of origin extraction
    origin_match = re.search(
        r"(?:made in|country of origin|product of|manufactured in)\s*:?\s*([A-Za-z ]{2,30})",
        text, re.IGNORECASE
    )
    if origin_match:
        extracted["origin_value"] = origin_match.group(1).strip().title()

    # Manufacture date extraction
    date_match = re.search(
        r"(?:mfg\.?\s*date?|date of manufacture|dom)[^\d]*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}|\w+ \d{4}|\d{2}/\d{4})",
        text, re.IGNORECASE
    )
    if date_match:
        extracted["mfg_date_value"] = date_match.group(1).strip()

    return extracted


# ─── Enhanced Rule Engine ───────────────────────────────────────────────────────────
def check_compliance(text: str, ocr_text: str = "", extracted_values: dict = None) -> dict:
    """
    Enhanced compliance validation using actual field extraction and validation.
    """
    combined = text + " " + ocr_text
    combined_lower = combined.lower()
    
    if extracted_values is None:
        extracted_values = extract_fields_nlp(combined)

    field_results = {}
    total_weight = sum(f["weight"] for f in REQUIRED_FIELDS.values())
    earned_weight = 0

    # Enhanced field validation
    for field_key, field_def in REQUIRED_FIELDS.items():
        found = False
        matched_kw = None
        confidence = 0.0
        
        if field_key == "manufacturer":
            # Look for manufacturer names, brand names, company info
            found, matched_kw, confidence = validate_manufacturer(combined, extracted_values)
        elif field_key == "net_quantity":
            # Look for quantity with valid units
            found, matched_kw, confidence = validate_quantity(combined, extracted_values)
        elif field_key == "mrp":
            # Look for MRP with currency symbols
            found, matched_kw, confidence = validate_mrp(combined, extracted_values)
        elif field_key == "manufacture_date":
            # Look for manufacturing/expiry dates
            found, matched_kw, confidence = validate_date(combined, extracted_values)
        elif field_key == "country_of_origin":
            # Look for country information
            found, matched_kw, confidence = validate_origin(combined, extracted_values)
        elif field_key == "customer_care":
            # Look for contact information
            found, matched_kw, confidence = validate_customer_care(combined, extracted_values)

        if found:
            earned_weight += field_def["weight"]

        field_results[field_key] = {
            "label": field_def["label"],
            "present": found,
            "matched_keyword": matched_kw,
            "status": "compliant" if found else "violation",
            "weight": field_def["weight"],
            "confidence": confidence,
            "extracted_value": extracted_values.get(f"{field_key}_value", "")
        }

    compliance_score = round((earned_weight / total_weight) * 100, 1)
    violated = [k for k, v in field_results.items() if not v["present"]]

    if compliance_score == 100:
        overall_status = "fully_compliant"
        risk_level = "low"
    elif compliance_score >= 66:
        overall_status = "partially_compliant"
        risk_level = "medium"
    elif compliance_score >= 33:
        overall_status = "non_compliant"
        risk_level = "high"
    else:
        overall_status = "non_compliant"
        risk_level = "critical"

    return {
        "fields": field_results,
        "compliance_score": compliance_score,
        "violations_count": len(violated),
        "violated_fields": violated,
        "overall_status": overall_status,
        "risk_level": risk_level,
        "total_fields": len(REQUIRED_FIELDS),
        "compliant_fields": len(REQUIRED_FIELDS) - len(violated)
    }

def validate_manufacturer(text: str, extracted: dict) -> tuple:
    """Enhanced manufacturer validation - more realistic patterns"""
    import re
    
    print(f"🔍 Debug: Checking manufacturer in text: {text[:100]}...")
    
    # More realistic manufacturer patterns - look for brand names directly
    patterns = [
        # Direct brand names (common Indian brands)
        r"\b(amul|nivea|dabur|patanjali|himalaya|fortune|tata|britannia|parle|marico|godrej|itc|hul|p\&g|nestle|unilever)\b",
        # Manufacturer patterns
        r"(?:manufactured by|mfg by|made by|producer)[^\w]*([A-Za-z0-9\s&.,-]{3,50})",
        r"(?:imported by|importer)[^\w]*([A-Za-z0-9\s&.,-]{3,50})",
        r"(?:marketed by|distributed by|packed by)[^\w]*([A-Za-z0-9\s&.,-]{3,50})",
        # Company suffixes
        r"([A-Za-z0-9\s&.,-]{3,30})\s+(?: Pvt\.?|Ltd\.?|Limited|Inc\.?|Corp\.?|LLC|L\.?P\.?)",
        # Any capitalized word that looks like a brand
        r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\s+(?: Pvt\.?|Ltd\.?|Limited|Inc\.?|Corp\.?)",
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            print(f"✅ Found manufacturer: {value}")
            if len(value) > 2 and not any(skip in value.lower() for skip in ['price', 'rs', '₹', 'mrp', 'tax', 'gst']):
                return True, match.group().split(':')[0] if ':' in match.group() else "manufacturer", 0.8
    
    # Check extracted values
    if extracted.get("manufacturer_value"):
        print(f"✅ Found extracted manufacturer: {extracted['manufacturer_value']}")
        return True, "extracted", 0.9
    
    # More lenient check - any capitalized word that could be a brand
    words = re.findall(r'\b[A-Z][a-z]{2,}\b', text)
    if words:
        print(f"🤔 Potential brands found: {words[:3]}")
        # If we find at least 2 capitalized words, assume one is a brand
        if len(words) >= 2:
            return True, "brand_pattern", 0.6
        
    print(f"❌ No manufacturer found")
    return False, None, 0.0

def validate_quantity(text: str, extracted: dict) -> tuple:
    """Enhanced quantity validation - more realistic patterns"""
    import re
    
    print(f"🔍 Debug: Checking quantity in text: {text[:100]}...")
    
    # Valid units as per Legal Metrology Rules
    valid_units = ['g', 'kg', 'ml', 'l', 'pcs', 'pieces', 'count', 'pack', 'oz', 'lb']
    
    # More realistic quantity patterns
    patterns = [
        r"(?:net\s*(?:wt|weight|qty|quantity|content|vol|volume)?)[^\d]*([\d.]+\s*(?:g|kg|ml|l|pcs|pieces|count|pack|oz|lb))",
        r"(?:quantity|content|weight|size)[^\d]*([\d.]+\s*(?:g|kg|ml|l|pcs|pieces|count|pack|oz|lb))",
        r"([\d.]+\s*(?:g|kg|ml|l|pcs|pieces|count|pack|oz|lb))(?:\s*pack|\s*box|\s*bottle)?",
        r"(\d+\s*x\s*\d+)(?:\s*(?:g|kg|ml|l|pcs|pieces|count|pack))",
        # More lenient patterns
        r"(\d+(?:\.\d+)?\s*(?:g|kg|ml|l|pcs|pieces|count|pack|oz|lb))",
        r"(\d+(?:\.\d+)?\s*(?:gram|kilogram|milliliter|liter|piece|count|pack|ounce|pound))",
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            # Check if it has a valid unit
            if any(unit in value.lower() for unit in valid_units):
                print(f"✅ Found quantity: {value}")
                return True, "quantity", 0.9
    
    # Check extracted values
    if extracted.get("quantity_value"):
        print(f"✅ Found extracted quantity: {extracted['quantity_value']}")
        return True, "extracted", 0.9
    
    # Very lenient check - any number with unit
    lenient_match = re.search(r"(\d+(?:\.\d+)?)\s*([a-z]{1,3})", text, re.IGNORECASE)
    if lenient_match:
        number, unit = lenient_match.groups()
        if unit.lower() in valid_units:
            print(f"✅ Found lenient quantity: {number} {unit}")
            return True, "lenient", 0.7
    
    print(f"❌ No quantity found")
    return False, None, 0.0

def validate_mrp(text: str, extracted: dict) -> tuple:
    """Enhanced MRP validation - more realistic patterns"""
    import re
    
    print(f"🔍 Debug: Checking MRP in text: {text[:100]}...")
    
    patterns = [
        r"(?:mrp|m\.r\.p|maximum retail price)[^\d₹]*[₹rs]?\s*([\d,]+(?:\.\d{1,2})?)",
        r"[₹rs]\s*([\d,]+(?:\.\d{1,2})?)\s*(?:incl\.?\s*of\s*taxes?|inclusive)",
        r"price[^\d]*[₹rs]?\s*([\d,]+(?:\.\d{1,2})?)",
        r"[₹rs]?\s*([\d,]+(?:\.\d{1,2})?)\s*(?:mrp|max\s*retail)",
        # More lenient patterns
        r"[₹rs]?\s*([\d,]+(?:\.\d{1,2})?)",
        r"([\d,]+(?:\.\d{1,2})?)\s*(?:rs|rupees)",
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            value = match.group(1).replace(',', '')
            try:
                price = float(value)
                if 0 < price < 100000:  # Reasonable price range
                    print(f"✅ Found MRP: ₹{price}")
                    return True, "mrp", 0.9
            except ValueError:
                continue
    
    # Check extracted values
    if extracted.get("mrp_value"):
        try:
            price = float(extracted["mrp_value"])
            if 0 < price < 100000:
                print(f"✅ Found extracted MRP: ₹{price}")
                return True, "extracted", 0.9
        except ValueError:
            pass
    
    # Very lenient check - any currency symbol with number
    lenient_match = re.search(r"[₹$]?\s*(\d+(?:\.\d{2})?)", text)
    if lenient_match:
        try:
            price = float(lenient_match.group(1))
            if 0 < price < 100000:
                print(f"✅ Found lenient MRP: ₹{price}")
                return True, "lenient", 0.6
        except ValueError:
            pass
    
    print(f"❌ No MRP found")
    return False, None, 0.0

def validate_date(text: str, extracted: dict) -> tuple:
    """Enhanced date validation - more realistic patterns"""
    import re
    
    print(f"🔍 Debug: Checking date in text: {text[:100]}...")
    
    patterns = [
        r"(?:mfg\.?\s*date?|date of manufacture|dom)[^\d]*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"(?:manufacture|production)[^\d]*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"(?:best\s*before|expiry|exp\.?)[^\d]*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"(\w{3,9}\s+\d{4})",  # Month Year format
        # More lenient patterns
        r"(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"(\w{3,9}\s+\d{4})",
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            date_str = match.group(1).strip()
            print(f"✅ Found date: {date_str}")
            return True, "date", 0.8
    
    # Check extracted values
    if extracted.get("mfg_date_value"):
        print(f"✅ Found extracted date: {extracted['mfg_date_value']}")
        return True, "extracted", 0.9
    
    # Very lenient check - any 4-digit year
    year_match = re.search(r"\b(20\d{2})\b", text)
    if year_match:
        print(f"✅ Found year: {year_match.group(1)}")
        return True, "year_only", 0.5
    
    print(f"❌ No date found")
    return False, None, 0.0

def validate_origin(text: str, extracted: dict) -> tuple:
    """Enhanced country of origin validation - more realistic patterns"""
    import re
    
    print(f"🔍 Debug: Checking origin in text: {text[:100]}...")
    
    # Common countries
    countries = ['india', 'china', 'usa', 'uk', 'germany', 'japan', 'korea', 'italy', 'france', 'spain']
    
    patterns = [
        r"(?:made in|country of origin|product of|origin)[^\w]*([A-Za-z ]{2,30})",
        r"(?:manufactured in|produced in)[^\w]*([A-Za-z ]{2,30})",
        # More lenient patterns
        r"\b(made in india|made in china|made in usa|product of india)\b",
        r"\b(india|china|usa|uk|germany|japan|korea|italy|france|spain)\b",
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            country = match.group(1).strip().title()
            if any(c.lower() in country.lower() for c in countries):
                print(f"✅ Found origin: {country}")
                return True, "origin", 0.9
    
    # Check extracted values
    if extracted.get("origin_value"):
        print(f"✅ Found extracted origin: {extracted['origin_value']}")
        return True, "extracted", 0.9
    
    # Very lenient check - any country name
    for country in countries:
        if re.search(rf"\b{country}\b", text, re.IGNORECASE):
            print(f"✅ Found lenient origin: {country.title()}")
            return True, "lenient", 0.6
        
    print(f"❌ No origin found")
    return False, None, 0.0

def validate_customer_care(text: str, extracted: dict) -> tuple:
    """Enhanced customer care validation - more realistic patterns"""
    import re
    
    print(f"🔍 Debug: Checking customer care in text: {text[:100]}...")
    
    patterns = [
        r"(?:customer\s*care|helpline|toll\s*free)[^\d]*(\d{3,}[\-\s]?\d{3,}[\-\s]?\d{4,})",
        r"(?:1800|600|180)[-\s]?(\d{3,}[\-\s]?\d{3,}[\-\s]?\d{4,})",
        r"(?:contact|support|grievance)[^\d]*(\d{3,}[\-\s]?\d{3,}[\-\s]?\d{4,})",
        r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}",  # Email
        # More lenient patterns
        r"\b(\d{10})\b",  # Any 10-digit number
        r"\b(\d{3}[\-\s]\d{3}[\-\s]\d{4})\b",  # Phone format
        r"([a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,})",  # Email
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            print(f"✅ Found customer care: {match.group(1)}")
            return True, "customer care", 0.9
    
    # Very lenient check - any contact-like information
    if re.search(r"\b(contact|support|help|care|email|phone|call)\b", text, re.IGNORECASE):
        print(f"✅ Found contact keywords")
        return True, "contact_keywords", 0.4
    
    print(f"❌ No customer care found")
    return False, None, 0.0


# ─── Main Pipeline ─────────────────────────────────────────────────────────────
def run_pipeline(url: str, job_id: str = None):
    """
    Full pipeline: Crawl → OCR → NLP → Rules → Store
    """
    url = url.strip()
    if not url or not url.startswith("http"):
        return None

    # Skip if already processed
    if memory_find_one(products_col, {"url": url}):
        return None

    # Step 1: Scrape
    scraped = scrape_product(url)

    # Step 2: OCR on product images
    ocr_text = ""
    if scraped["image_urls"]:
        ocr_text = run_ocr_on_images(scraped["image_urls"])

    # Step 3: NLP field extraction
    extracted_values = extract_fields_nlp(scraped["text"] + " " + ocr_text)

    # Step 4: Rule engine compliance check
    compliance = check_compliance(scraped["text"], ocr_text, extracted_values)

    # Add extracted values to fields
    compliance["extracted_values"] = extracted_values

    # Step 5: Build document
    doc = {
        "url": url,
        "title": scraped["title"],
        "platform": detect_platform(url),
        "image_urls": scraped["image_urls"][:3],
        "ocr_extracted": bool(ocr_text),
        "scraped_at": datetime.utcnow(),
        "scrape_status": scraped["status"],
        "compliance": compliance,
        "job_id": job_id
    }

    result = memory_insert_one(products_col, doc)
    doc["_id"] = str(result.inserted_id)
    return doc


def detect_platform(url: str) -> str:
    url_lower = url.lower()
    if "amazon" in url_lower:      return "Amazon"
    if "flipkart" in url_lower:    return "Flipkart"
    if "meesho" in url_lower:      return "Meesho"
    if "myntra" in url_lower:      return "Myntra"
    if "snapdeal" in url_lower:    return "Snapdeal"
    if "nykaa" in url_lower:       return "Nykaa"
    if "jiomart" in url_lower:     return "JioMart"
    return "Other"


# ─── JSON Serializer Helper ────────────────────────────────────────────────────
def serialize(obj):
    if isinstance(obj, ObjectId):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Type {type(obj)} not serializable")


# ═══════════════════════════════════════════════════════════════════════════════
# API ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "time": datetime.utcnow().isoformat()})


# ── Upload CSV ─────────────────────────────────────────────────────────────────
@app.route("/api/upload-csv", methods=["POST"])
def upload_csv():
    """Accept CSV file with product URLs and queue them for processing."""
    if "file" not in request.files:
        return jsonify({"error": "No file field named 'file'"}), 400

    file = request.files["file"]
    content = file.read().decode("utf-8", errors="ignore")
    lines = [l.strip() for l in content.splitlines() if l.strip()]

    urls = []
    # Try CSV with header
    try:
        reader = csv.DictReader(io.StringIO(content))
        for row in reader:
            val = (
                row.get("url") or row.get("URL") or
                row.get("link") or row.get("Link") or
                list(row.values())[0] if row else ""
            )
            if val and val.startswith("http"):
                urls.append(val.strip())
    except Exception:
        pass

    # Fallback: plain list of URLs
    if not urls:
        for line in lines:
            if line.startswith("http"):
                urls.append(line)

    if not urls:
        return jsonify({"error": "No valid URLs found in file"}), 400

    # Create a scan job
    job = {
        "created_at": datetime.utcnow(),
        "total": len(urls),
        "processed": 0,
        "status": "running",
        "urls": urls
    }
    job_result = memory_insert_one(jobs_col, job)
    job_id = str(job_result.inserted_id)

    # Process in background
    def process_all():
        for i, url in enumerate(urls):
            print(f"🔄 Processing URL {i+1}/{len(urls)}: {url}")
            try:
                result = run_pipeline(url, job_id)
                if result:
                    print(f"✅ Processed: {url}")
                else:
                    print(f"⚠️ Skipped (already exists): {url}")
            except Exception as e:
                print(f"❌ Error processing {url}: {str(e)}")
            
            memory_update_one(
                jobs_col,
                {"_id": job_result.inserted_id},
                {"$inc": {"processed": 1}}
            )
            time.sleep(0.3)  
        memory_update_one(
            jobs_col,
            {"_id": job_result.inserted_id},
            {"$set": {"status": "done", "completed_at": datetime.utcnow()}}
        )

    t = threading.Thread(target=process_all, daemon=True)
    t.start()

    return jsonify({
        "message": f"Queued {len(urls)} URLs for processing",
        "job_id": job_id,
        "urls_count": len(urls)
    })


# ── Process Single URL ─────────────────────────────────────────────────────────
@app.route("/api/process", methods=["POST"])
def process_single():
    data = request.json or {}
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"error": "url is required"}), 400

    existing = memory_find_one(products_col, {"url": url}, {"_id": 0})
    if existing:
        return jsonify({"message": "Already processed", "product": existing})

    doc = run_pipeline(url)
    if doc:
        doc.pop("_id", None)
        return jsonify({"message": "Processed", "product": doc})
    return jsonify({"error": "Failed to process URL"}), 500


# ── Get All Products ───────────────────────────────────────────────────────────
@app.route("/api/products", methods=["GET"])
def get_products():
    page          = max(1, int(request.args.get("page", 1)))
    limit         = min(50, int(request.args.get("limit", 20)))
    status_filter = request.args.get("status", "")
    platform      = request.args.get("platform", "")
    risk          = request.args.get("risk", "")
    search        = request.args.get("search", "")
    sort_by       = request.args.get("sort", "date")  # date | score_asc | score_desc

    query = {}
    if status_filter:
        query["compliance.overall_status"] = status_filter
    if platform:
        query["platform"] = platform
    if risk:
        query["compliance.risk_level"] = risk
    if search:
        query["title"] = {"$regex": search, "$options": "i"}

    sort_map = {
        "date":       [("scraped_at", -1)],
        "score_asc":  [("compliance.compliance_score", 1)],
        "score_desc": [("compliance.compliance_score", -1)],
    }
    sort = sort_map.get(sort_by, [("scraped_at", -1)])

    total = products_col.count_documents(query)
    cursor = (
        products_col
        .find(query, {"_id": 0, "compliance.fields": 1, "title": 1, "url": 1,
                      "platform": 1, "scraped_at": 1, "compliance.compliance_score": 1,
                      "compliance.overall_status": 1, "compliance.risk_level": 1,
                      "compliance.violations_count": 1, "compliance.violated_fields": 1,
                      "compliance.total_fields": 1, "compliance.compliant_fields": 1,
                      "image_urls": 1, "ocr_extracted": 1, "scrape_status": 1})
        .sort(sort)
        .skip((page - 1) * limit)
        .limit(limit)
    )

    products = json.loads(json.dumps(list(cursor), default=serialize))
    return jsonify({"products": products, "total": total, "page": page, "pages": -(-total // limit)})


# ── Get Single Product ─────────────────────────────────────────────────────────
@app.route("/api/products/<path:url>", methods=["GET"])
def get_product(url):
    doc = memory_find_one(products_col, {"url": url}, {"_id": 0})
    if not doc:
        return jsonify({"error": "Not found"}), 404
    return jsonify(json.loads(json.dumps(doc, default=serialize)))


# ── Dashboard Stats ────────────────────────────────────────────────────────────
@app.route("/api/stats", methods=["GET"])
def get_stats():
    total = memory_count_documents(products_col, {})

    status_pipeline = [
        {"$group": {"_id": "$compliance.overall_status", "count": {"$sum": 1}}}
    ]
    status_counts = {r["_id"]: r["count"] for r in memory_aggregate(products_col, status_pipeline)}

    risk_pipeline = [
        {"$group": {"_id": "$compliance.risk_level", "count": {"$sum": 1}}}
    ]
    risk_counts = {r["_id"]: r["count"] for r in memory_aggregate(products_col, risk_pipeline)}

    platform_pipeline = [
        {"$group": {"_id": "$platform", "count": {"$sum": 1},
                    "avg_score": {"$avg": "$compliance.compliance_score"}}}
    ]
    platforms = [
        {"name": r["_id"], "count": r["count"], "avg_score": round(r["avg_score"] or 0, 1)}
        for r in memory_aggregate(products_col, platform_pipeline)
    ]

    avg_pipeline = [{"$group": {"_id": None, "avg": {"$avg": "$compliance.compliance_score"}}}]
    avg_result = list(memory_aggregate(products_col, avg_pipeline))
    avg_score = round(avg_result[0]["avg"] if avg_result else 0, 1)

    # Violation counts per field
    field_violations = {}
    for field in REQUIRED_FIELDS:
        field_violations[field] = memory_count_documents(
            products_col,
            {f"compliance.fields.{field}.present": False}
        )

    # Recent scans (last 5)
    recent = list(
        memory_find(products_col, {}, {"_id": 0, "title": 1, "platform": 1,
                               "compliance.compliance_score": 1,
                               "compliance.overall_status": 1, "scraped_at": 1})
    )

    return jsonify({
        "total": total,
        "status_counts": status_counts,
        "risk_counts": risk_counts,
        "platforms": platforms,
        "avg_compliance_score": avg_score,
        "field_violations": field_violations,
        "recent_scans": json.loads(json.dumps(recent, default=serialize))
    })


# ── Job Status ─────────────────────────────────────────────────────────────────
@app.route("/api/jobs/<job_id>", methods=["GET"])
def get_job(job_id):
    try:
        job = memory_find_one(jobs_col, {"_id": ObjectId(job_id)}, {"urls": 0})
    except Exception:
        return jsonify({"error": "Invalid job ID"}), 400
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(json.loads(json.dumps(job, default=serialize)))


# ── Export CSV Report ──────────────────────────────────────────────────────────
@app.route("/api/export", methods=["GET"])
def export_csv():
    status_filter = request.args.get("status", "")
    query = {}
    if status_filter:
        query["compliance.overall_status"] = status_filter

    products = list(memory_find(products_col, query, {"_id": 0}))

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Title", "Platform", "URL", "Compliance Score", "Status", "Risk Level",
        "Violations Count", "Violated Fields",
        "Manufacturer", "Net Quantity", "MRP", "Mfg Date", "Country of Origin", "Customer Care",
        "Scanned At"
    ])

    for p in products:
        c = p.get("compliance", {})
        fields = c.get("fields", {})

        def field_status(key):
            return "✓" if fields.get(key, {}).get("present") else "✗"

        writer.writerow([
            p.get("title", ""),
            p.get("platform", ""),
            p.get("url", ""),
            c.get("compliance_score", 0),
            c.get("overall_status", ""),
            c.get("risk_level", ""),
            c.get("violations_count", 0),
            ", ".join(c.get("violated_fields", [])),
            field_status("manufacturer"),
            field_status("net_quantity"),
            field_status("mrp"),
            field_status("manufacture_date"),
            field_status("country_of_origin"),
            field_status("customer_care"),
            p.get("scraped_at", "")
        ])

    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode("utf-8")),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"compliance_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.csv"
    )


# ── Seed Demo Data ─────────────────────────────────────────────────────────────
@app.route("/api/seed", methods=["POST"])
def seed_demo():
    """Populate DB with realistic demo data for presentation."""
    if not is_memory_storage():
        products_col.drop()
    else:
        products_col.clear()

    demo = [
        {
            "url": "https://www.amazon.in/dp/B08N5R1TVK",
            "title": "Amul Butter – 500g (Pasteurised)",
            "platform": "Amazon",
            "compliance_score": 100,
            "status": "fully_compliant",
            "risk": "low",
            "violations": []
        },
        {
            "url": "https://www.flipkart.com/maggi-noodles/p/itm123",
            "title": "Maggi 2-Minute Noodles Masala – Pack of 12 x 70g",
            "platform": "Flipkart",
            "compliance_score": 83.3,
            "status": "partially_compliant",
            "risk": "medium",
            "violations": ["manufacture_date"]
        },
        {
            "url": "https://www.amazon.in/dp/B07XQJLV3P",
            "title": "Himalaya Purifying Neem Face Wash 150ml",
            "platform": "Amazon",
            "compliance_score": 66.7,
            "status": "partially_compliant",
            "risk": "medium",
            "violations": ["manufacture_date", "customer_care"]
        },
        {
            "url": "https://www.meesho.com/product/generic-phone-case/p/4",
            "title": "Generic Silicone Phone Case (No Brand) – Black",
            "platform": "Meesho",
            "compliance_score": 33.3,
            "status": "non_compliant",
            "risk": "high",
            "violations": ["manufacturer", "manufacture_date", "country_of_origin", "customer_care"]
        },
        {
            "url": "https://www.meesho.com/product/spice-mix/p/5",
            "title": "Unbranded Mixed Spices Powder 200g",
            "platform": "Meesho",
            "compliance_score": 16.7,
            "status": "non_compliant",
            "risk": "critical",
            "violations": ["manufacturer", "net_quantity", "manufacture_date", "country_of_origin", "customer_care"]
        },
        {
            "url": "https://www.amazon.in/dp/B07PLM98VY",
            "title": "Dabur Honey 100% Pure – 500g",
            "platform": "Amazon",
            "compliance_score": 100,
            "status": "fully_compliant",
            "risk": "low",
            "violations": []
        },
        {
            "url": "https://www.flipkart.com/imported-choco/p/itm789",
            "title": "Imported Belgian Dark Chocolate Bar 100g",
            "platform": "Flipkart",
            "compliance_score": 50.0,
            "status": "non_compliant",
            "risk": "high",
            "violations": ["manufacturer", "manufacture_date", "customer_care"]
        },
        {
            "url": "https://www.myntra.com/fashion-tshirt/p/8",
            "title": "Cotton Slim Fit T-Shirt – XL Solid Blue",
            "platform": "Myntra",
            "compliance_score": 83.3,
            "status": "partially_compliant",
            "risk": "medium",
            "violations": ["manufacture_date"]
        },
        {
            "url": "https://www.amazon.in/dp/B09XMT39KL",
            "title": "Organic Ashwagandha Capsules 500mg – 60 Capsules",
            "platform": "Amazon",
            "compliance_score": 100,
            "status": "fully_compliant",
            "risk": "low",
            "violations": []
        },
        {
            "url": "https://www.flipkart.com/sunflower-oil/p/itm456",
            "title": "Fortune Sunflower Refined Oil – 1L",
            "platform": "Flipkart",
            "compliance_score": 100,
            "status": "fully_compliant",
            "risk": "low",
            "violations": []
        },
        {
            "url": "https://www.nykaa.com/lakme-lipstick/p/11",
            "title": "Lakme Absolute Argan Oil Lip Color – Mauve",
            "platform": "Nykaa",
            "compliance_score": 66.7,
            "status": "partially_compliant",
            "risk": "medium",
            "violations": ["manufacture_date", "net_quantity"]
        },
        {
            "url": "https://www.snapdeal.com/china-toy/p/12",
            "title": "Plastic Building Blocks Set for Kids (No brand label)",
            "platform": "Snapdeal",
            "compliance_score": 0,
            "status": "non_compliant",
            "risk": "critical",
            "violations": list(REQUIRED_FIELDS.keys())
        },
        {
            "url": "https://www.amazon.in/dp/B08TR9XZLM",
            "title": "Patanjali Dant Kanti Toothpaste 200g",
            "platform": "Amazon",
            "compliance_score": 83.3,
            "status": "partially_compliant",
            "risk": "medium",
            "violations": ["customer_care"]
        },
        {
            "url": "https://www.meesho.com/lotion/p/14",
            "title": "Skin Glow Fairness Cream 50g (Unknown Brand)",
            "platform": "Meesho",
            "compliance_score": 33.3,
            "status": "non_compliant",
            "risk": "high",
            "violations": ["manufacturer", "manufacture_date", "country_of_origin", "customer_care"]
        },
        {
            "url": "https://www.jiomart.com/tata-salt/p/15",
            "title": "Tata Salt Iodised – 1kg",
            "platform": "JioMart",
            "compliance_score": 100,
            "status": "fully_compliant",
            "risk": "low",
            "violations": []
        },
    ]

    docs = []
    for item in demo:
        violations = item["violations"]
        fields = {}
        for key, fdef in REQUIRED_FIELDS.items():
            present = key not in violations
            fields[key] = {
                "label": fdef["label"],
                "present": present,
                "matched_keyword": fdef["keywords"][0] if present else None,
                "status": "compliant" if present else "violation",
                "weight": fdef["weight"]
            }

        docs.append({
            "url": item["url"],
            "title": item["title"],
            "platform": item["platform"],
            "image_urls": [],
            "ocr_extracted": False,
            "scraped_at": datetime.utcnow(),
            "scrape_status": "ok",
            "compliance": {
                "fields": fields,
                "compliance_score": item["compliance_score"],
                "violations_count": len(violations),
                "violated_fields": violations,
                "overall_status": item["status"],
                "risk_level": item["risk"],
                "total_fields": len(REQUIRED_FIELDS),
                "compliant_fields": len(REQUIRED_FIELDS) - len(violations),
                "extracted_values": {}
            }
        })

    products_col.insert_many(docs)
    return jsonify({"message": f"Seeded {len(docs)} demo products successfully"})


# ── Delete All ────────────────────────────────────────────────────────────────
@app.route("/api/reset", methods=["DELETE"])
def reset():
    products_col.drop()
    jobs_col.drop()
    return jsonify({"message": "Database cleared"})


if __name__ == "__main__":
    app.run(debug=True, port=5000, host="0.0.0.0")
