"""
Real NLP Implementation for Legal Metrology Compliance Checker
"""

import asyncio
import spacy
import nltk
from nltk.tokenize import word_tokenize, sent_tokenize
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer
import re
from typing import Dict, List, Any, Optional, Tuple
import logging
from collections import Counter

from ..utils.logger import get_logger

logger = get_logger(__name__)


class RealNLPProcessor:
    """Real NLP processor for legal metrology field extraction"""
    
    def __init__(self):
        """Initialize NLP processor"""
        self.nlp = None
        self.lemmatizer = WordNetLemmatizer()
        self.stop_words = set(stopwords.words('english'))
        
        # Load spaCy model
        try:
            self.nlp = spacy.load('en_core_web_sm')
            logger.info("spaCy model loaded successfully")
        except Exception as e:
            logger.error(f"Failed to load spaCy model: {str(e)}")
            self.nlp = None
    
    async def __aenter__(self):
        """Async context manager entry"""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        return
    
    def _preprocess_text(self, text: str) -> str:
        """
        Preprocess text for NLP analysis
        
        Args:
            text: Raw text to preprocess
            
        Returns:
            Preprocessed text
        """
        if not text:
            return ""
        
        # Convert to lowercase
        text = text.lower()
        
        # Remove special characters but keep important ones
        text = re.sub(r'[^\w\s\-\.\,\:\;\(\)\[\]\/\₹]', ' ', text)
        
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text.strip())
        
        # Tokenize and remove stopwords
        tokens = word_tokenize(text)
        tokens = [token for token in tokens if token not in self.stop_words and len(token) > 1]
        
        # Lemmatize
        tokens = [self.lemmatizer.lemmatize(token) for token in tokens]
        
        return ' '.join(tokens)
    
    def _extract_entities_spacy(self, text: str) -> Dict[str, List[str]]:
        """
        Extract entities using spaCy
        
        Args:
            text: Text to analyze
            
        Returns:
            Dictionary of entities by type
        """
        if not self.nlp:
            return {}
        
        try:
            doc = self.nlp(text)
            entities = {
                'PERSONS': [],
                'ORGANIZATIONS': [],
                'LOCATIONS': [],
                'PRODUCTS': [],
                'QUANTITIES': [],
                'PRICES': [],
                'DATES': []
            }
            
            for ent in doc.ents:
                if ent.label_ == 'PERSON':
                    entities['PERSONS'].append(ent.text)
                elif ent.label_ == 'ORG':
                    entities['ORGANIZATIONS'].append(ent.text)
                elif ent.label_ == 'GPE':
                    entities['LOCATIONS'].append(ent.text)
                elif ent.label_ == 'PRODUCT':
                    entities['PRODUCTS'].append(ent.text)
            
            # Extract quantities and prices using custom patterns
            # Quantities
            quantity_patterns = [
                r'\b(\d+(?:\.\d+)?)\s*(?:g|kg|ml|l|pcs|units|grams|kilograms|milliliters|liters|pieces)\b',
                r'\b(\d+(?:\.\d+)?)\s*(?:gram|kilogram|milliliter|liter|piece)\b'
            ]
            
            for pattern in quantity_patterns:
                matches = re.findall(pattern, text.lower())
                entities['QUANTITIES'].extend(matches)
            
            # Prices
            price_patterns = [
                r'\b(?:₹|rs\.?|inr|mrp|price)\s*[:\-]?\s*(\d+(?:,\d{3})?(?:\.\d{2})?)\b',
                r'\b(\d+(?:,\d{3})?(?:\.\d{2})?)\s*(?:₹|rs\.?|inr)\b'
            ]
            
            for pattern in price_patterns:
                matches = re.findall(pattern, text.lower())
                entities['PRICES'].extend(matches)
            
            # Dates
            date_patterns = [
                r'\b(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b',
                r'\b(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b'
            ]
            
            for pattern in date_patterns:
                matches = re.findall(pattern, text.lower())
                entities['DATES'].extend(matches)
            
            return entities
            
        except Exception as e:
            logger.error(f"Error extracting entities with spaCy: {str(e)}")
            return {}
    
    def _extract_patterns_nltk(self, text: str) -> Dict[str, List[str]]:
        """
        Extract patterns using NLTK and regex
        
        Args:
            text: Text to analyze
            
        Returns:
            Dictionary of extracted patterns
        """
        patterns = {
            'manufacturer_patterns': [
                r'(?:manufactured\s+by|manufacturer|mfg\.?|made\s+by|produced\s+by)\s*[:\-]?\s*([a-z0-9\s&]+(?:\s+(?:ltd|pvt|ltd\.|inc|corp|limited))?)',
                r'(?:brand|marketer|seller)\s*[:\-]?\s*([a-z0-9\s&]+)',
                r'([a-z0-9\s&]+(?:\s+(?:ltd|pvt|ltd\.|inc|corp|limited))?)\s*(?:manufactures|produces|makes)'
            ],
            'address_patterns': [
                r'([a-z0-9\s,\-\s\/\.]+\s*[a-z0-9\s]+\s*\d{6})',
                r'(?:address|unit|factory|plant)\s*[:\-]?\s*([a-z0-9\s,\-\s\/\.]+)',
                r'([a-z\s]+,\s*[a-z\s]+\s*[a-z]+\s*\d{6})'
            ],
            'contact_patterns': [
                r'([a-z0-9@.\-]+\.[a-z]{2,})',
                r'(\+91[-\s]?[0-9]{10})',
                r'([0-9]{3}[-\s]?[0-9]{3}[-\s]?[0-9]{4})',
                r'(customer\s+care|support|helpline|contact)\s*[:\-]?\s*([a-z0-9@.\-]+|[0-9\-\s0-9]+)'
            ],
            'legal_patterns': [
                r'(?:legal\s+metrology|packaged\s+commodities|weights?\s+and\s+measures?)\s*(?:rules?|regulations?|act\s*\d{4})',
                r'(?:declaration|required|mandatory|compulsory)\s*[:\-]?\s*([a-z\s]+)',
                r'(?:net\s+quantity|mrp|maximum\s+retail\s+price|country\s+of\s+origin|date\s+of\s+manufacture)\s*[:\-]?\s*([a-z0-9\s,\.]+)'
            ]
        }
        
        extracted = {}
        
        for pattern_type, pattern_list in patterns.items():
            matches = []
            for pattern in pattern_list:
                found = re.findall(pattern, text.lower())
                matches.extend(found)
            extracted[pattern_type] = list(set(matches))  # Remove duplicates
        
        return extracted
    
    def _classify_text_type(self, text: str) -> str:
        """
        Classify the type of text (product description, specifications, etc.)
        
        Args:
            text: Text to classify
            
        Returns:
            Text type classification
        """
        if not text:
            return "empty"
        
        text_lower = text.lower()
        
        # Check for different text types
        if any(keyword in text_lower for keyword in ['specification', 'specifications', 'specs', 'technical']):
            return "specifications"
        elif any(keyword in text_lower for keyword in ['description', 'features', 'about', 'overview']):
            return "description"
        elif any(keyword in text_lower for keyword in ['ingredient', 'composition', 'contains', 'nutrition']):
            return "ingredients"
        elif any(keyword in text_lower for keyword in ['direction', 'usage', 'how to', 'instruction']):
            return "instructions"
        elif any(keyword in text_lower for keyword in ['warning', 'caution', 'important', 'note']):
            return "warnings"
        elif any(keyword in text_lower for keyword in ['manufacturer', 'brand', 'made by']):
            return "manufacturer_info"
        elif any(keyword in text_lower for keyword in ['weight', 'quantity', 'volume', 'size']):
            return "quantity_info"
        elif any(keyword in text_lower for keyword in ['price', 'mrp', 'cost', 'rate']):
            return "price_info"
        else:
            return "general"
    
    def _calculate_confidence_score(self, extracted_data: Dict[str, Any]) -> float:
        """
        Calculate confidence score for extracted data
        
        Args:
            extracted_data: Dictionary of extracted fields
            
        Returns:
            Confidence score (0-1)
        """
        if not extracted_data:
            return 0.0
        
        score = 0.0
        total_weight = 0.0
        
        # Check for key fields
        field_weights = {
            'manufacturer_name': 0.3,
            'manufacturer_address': 0.2,
            'net_quantity': 0.25,
            'mrp': 0.15,
            'manufacture_date': 0.1,
            'country_of_origin': 0.1,
            'customer_care': 0.05
        }
        
        for field, weight in field_weights.items():
            if field in extracted_data and extracted_data[field]:
                score += weight
            total_weight += weight
        
        # Bonus for entity extraction
        if 'entities' in extracted_data:
            entities = extracted_data['entities']
            if entities.get('ORGANIZATIONS'):
                score += 0.1
            if entities.get('QUANTITIES'):
                score += 0.1
            if entities.get('PRICES'):
                score += 0.1
            total_weight += 0.3
        
        # Normalize score
        confidence = score / total_weight if total_weight > 0 else 0.0
        
        return min(confidence, 1.0)
    
    async def extract_legal_fields(self, text: str, context: str = "") -> Dict[str, Any]:
        """
        Extract legal metrology fields from text
        
        Args:
            text: Text to analyze
            context: Additional context (URL, page title, etc.)
            
        Returns:
            Dictionary with extracted legal fields and metadata
        """
        try:
            logger.info(f"Extracting legal fields from text ({len(text)} chars)")
            
            # Preprocess text
            processed_text = self._preprocess_text(text)
            
            # Extract entities using spaCy
            entities = self._extract_entities_spacy(processed_text)
            
            # Extract patterns using NLTK
            patterns = self._extract_patterns_nltk(processed_text)
            
            # Classify text type
            text_type = self._classify_text_type(text)
            
            # Combine and prioritize extractions
            extracted_fields = {}
            
            # Extract manufacturer name
            manufacturer_candidates = []
            
            # From entities
            manufacturer_candidates.extend(entities.get('ORGANIZATIONS', []))
            
            # From patterns
            for pattern_match in patterns.get('manufacturer_patterns', []):
                if len(pattern_match) > 2:  # Ensure it's not just a company suffix
                    manufacturer_candidates.append(pattern_match)
            
            if manufacturer_candidates:
                # Choose best candidate (longest, most complete)
                extracted_fields['manufacturer_name'] = max(manufacturer_candidates, key=len)
            
            # Extract manufacturer address
            address_candidates = patterns.get('address_patterns', [])
            if address_candidates:
                extracted_fields['manufacturer_address'] = address_candidates[0]  # Take first match
            
            # Extract net quantity
            quantity_candidates = entities.get('QUANTITIES', [])
            if quantity_candidates:
                # Clean and format quantity
                quantity = re.sub(r'[^\d.]', '', quantity_candidates[0])
                extracted_fields['net_quantity'] = f"{quantity} units"
            
            # Extract MRP
            price_candidates = entities.get('PRICES', [])
            if price_candidates:
                # Clean and format MRP
                price = re.sub(r'[^\d.]', '', price_candidates[0])
                if price:
                    try:
                        price_float = float(price)
                        extracted_fields['mrp'] = f"₹{price_float:.2f}"
                    except:
                        extracted_fields['mrp'] = f"₹{price}"
            
            # Extract manufacture date
            date_candidates = entities.get('DATES', [])
            if date_candidates:
                # Standardize date format
                date_match = re.search(r'(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})', date_candidates[0])
                if date_match:
                    day, month, year = date_match.groups()
                    extracted_fields['manufacture_date'] = f"{day}-{month}-{year}"
            
            # Extract country of origin
            location_candidates = entities.get('LOCATIONS', [])
            if location_candidates:
                # Filter for country names
                countries = ['india', 'china', 'usa', 'uk', 'germany', 'japan', 'korea']
                for location in location_candidates:
                    if location.lower() in countries:
                        extracted_fields['country_of_origin'] = location.title()
                        break
            
            # Extract customer care
            contact_candidates = patterns.get('contact_patterns', [])
            if contact_candidates:
                # Separate email and phone
                contact_info = contact_candidates[0]
                email_match = re.search(r'[a-z0-9@.\-]+\.[a-z]{2,}', contact_info)
                phone_match = re.search(r'[0-9]{10,}', contact_info)
                
                if email_match and phone_match:
                    extracted_fields['customer_care'] = f"{email_match.group()}, {phone_match.group()}"
                elif email_match:
                    extracted_fields['customer_care'] = email_match.group()
                elif phone_match:
                    extracted_fields['customer_care'] = phone_match.group()
            
            # Calculate confidence
            confidence = self._calculate_confidence_score(extracted_fields)
            
            # Add metadata
            result = {
                'extracted_fields': extracted_fields,
                'entities': entities,
                'patterns': patterns,
                'text_type': text_type,
                'confidence': confidence,
                'processing_method': 'spacy + nltk + regex',
                'text_length': len(text),
                'processed_text_length': len(processed_text)
            }
            
            logger.info(f"Extracted {len(extracted_fields)} legal fields with confidence {confidence:.2f}")
            return result
            
        except Exception as e:
            logger.error(f"Error extracting legal fields: {str(e)}")
            return {
                'error': str(e),
                'extracted_fields': {},
                'confidence': 0.0
            }
    
    async def process_product_text(self, text_data: Dict[str, str], context: str = "") -> Dict[str, Any]:
        """
        Process multiple text sources for a product
        
        Args:
            text_data: Dictionary with different text sources
            context: Additional context
            
        Returns:
            Combined extraction results
        """
        try:
            logger.info(f"Processing product text from {len(text_data)} sources")
            
            all_extracted_fields = {}
            all_entities = {}
            combined_text = ""
            total_confidence = 0.0
            source_count = 0
            
            # Process each text source
            for source_name, text in text_data.items():
                if not text:
                    continue
                
                source_count += 1
                combined_text += text + " "
                
                # Extract fields from this source
                result = await self.extract_legal_fields(text, context)
                
                if 'error' not in result:
                    extracted_fields = result['extracted_fields']
                    entities = result['entities']
                    confidence = result['confidence']
                    
                    # Merge with existing fields
                    for field, value in extracted_fields.items():
                        if field not in all_extracted_fields or (value and len(value) > len(all_extracted_fields.get(field, ""))):
                            all_extracted_fields[field] = value
                    
                    # Merge entities
                    for entity_type, entities_list in entities.items():
                        if entity_type not in all_entities:
                            all_entities[entity_type] = []
                        all_entities[entity_type].extend(entities_list)
                    
                    total_confidence += confidence
            
            # Calculate overall confidence
            overall_confidence = total_confidence / source_count if source_count > 0 else 0.0
            
            # Clean up combined text
            combined_text = combined_text.strip()
            
            result = {
                'extracted_fields': all_extracted_fields,
                'entities': all_entities,
                'combined_text': combined_text,
                'sources_processed': source_count,
                'overall_confidence': overall_confidence,
                'processing_method': 'spacy + nltk + regex',
                'context': context
            }
            
            logger.info(f"Processed {source_count} text sources, overall confidence: {overall_confidence:.2f}")
            return result
            
        except Exception as e:
            logger.error(f"Error processing product text: {str(e)}")
            return {
                'error': str(e),
                'extracted_fields': {},
                'overall_confidence': 0.0
            }
    
    def analyze_text_quality(self, text: str) -> Dict[str, Any]:
        """
        Analyze the quality of text for OCR/NLP processing
        
        Args:
            text: Text to analyze
            
        Returns:
            Quality analysis results
        """
        if not text:
            return {
                'quality_score': 0.0,
                'issues': ['Empty text'],
                'recommendations': ['Check image quality and OCR settings']
            }
        
        issues = []
        score = 100.0
        
        # Check text length
        if len(text) < 10:
            issues.append('Very short text')
            score -= 30
        elif len(text) < 50:
            issues.append('Short text may affect accuracy')
            score -= 15
        
        # Check for special characters
        special_char_ratio = len(re.sub(r'[a-zA-Z0-9\s]', '', text)) / len(text)
        if special_char_ratio > 0.3:
            issues.append('High special character ratio')
            score -= 20
        
        # Check for common OCR errors
        ocr_error_patterns = [
            r'[1l!]',
            r'[0o]',
            r'[5s]',
            r'[8b]',
            r'[g9]',
            r'[2z]'
        ]
        
        for pattern in ocr_error_patterns:
            if re.search(pattern, text):
                issues.append('Potential OCR character confusion')
                score -= 10
        
        # Check language detection (basic)
        if not any(char in text.lower() for char in ['the', 'and', 'or', 'but', 'in', 'on', 'at', 'to']):
            issues.append('Missing common words')
            score -= 5
        
        # Ensure score doesn't go negative
        score = max(0, score)
        
        recommendations = []
        if score < 70:
            recommendations.append('Consider manual review of extracted text')
        if special_char_ratio > 0.2:
            recommendations.append('Improve image preprocessing for OCR')
        
        return {
            'quality_score': score,
            'issues': issues,
            'recommendations': recommendations,
            'text_length': len(text),
            'special_char_ratio': special_char_ratio
        }


# Factory function
def create_real_nlp_processor() -> RealNLPProcessor:
    """Create real NLP processor instance"""
    return RealNLPProcessor()
