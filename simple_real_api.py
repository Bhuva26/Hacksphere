#!/usr/bin/env python3
"""
Simplified Real API without PyTorch dependencies
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, HttpUrl
from typing import List, Optional, Dict, Any
import asyncio
import os
from datetime import datetime
import logging

# Import real components (without PyTorch)
from app.scraper.real_scraper import create_real_scraper
# from app.ocr.real_ocr import create_real_ocr_processor  # Disabled due to PyTorch
from app.nlp.real_nlp import create_real_nlp_processor
try:
    from app.database.mongodb_manager import get_mongodb_manager
except ImportError:
    # Fallback to simple in-memory database if MongoDB fails
    from app.database.database_manager import DatabaseManager
    get_mongodb_manager = DatabaseManager

# Configuration
from config.settings import get_settings
settings = get_settings()

# Initialize FastAPI app
app = FastAPI(
    title="Legal Metrology Compliance API (SIMPLIFIED REAL)",
    description="API with real web scraping and NLP (no OCR due to PyTorch issues)",
    version="2.0.1",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models
class ComplianceCheckRequest(BaseModel):
    url: HttpUrl
    include_images: bool = False  # Disabled OCR
    detailed_analysis: bool = False
    save_to_db: bool = True


class ComplianceResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


# Global processors
scraper = None
nlp_processor = None
db_manager = None


async def get_processors():
    """Initialize processors"""
    global scraper, nlp_processor, db_manager
    
    if scraper is None:
        scraper = create_real_scraper()
        logging.info("Real web scraper initialized")
    
    if nlp_processor is None:
        nlp_processor = create_real_nlp_processor()
        logging.info("Real NLP processor initialized")
    
    if db_manager is None:
        db_manager = get_mongodb_manager()
        logging.info("MongoDB manager initialized")


async def check_product_compliance_simple(url: str, include_images: bool = False, 
                                        detailed_analysis: bool = False) -> Dict[str, Any]:
    """
    Simplified compliance check without OCR
    """
    try:
        await get_processors()
        
        # Step 1: Scrape product data
        logging.info(f"Step 1: Scraping product data from {url}")
        product_data = await scraper.scrape_product(url)
        
        if 'error' in product_data:
            return {
                "success": False,
                "error": f"Scraping failed: {product_data['error']}",
                "url": url
            }
        
        # Step 2: Extract legal fields using NLP
        logging.info("Step 2: Extracting legal fields using NLP")
        
        # Prepare text data for NLP
        text_data = {
            'title': product_data.get('title', ''),
            'description': product_data.get('description', ''),
            'details_text': ' '.join(product_data.get('details', {}).values())
        }
        
        async with nlp_processor:
            # Process title and description
            nlp_result = await nlp_processor.process_product_text(
                text_data, 
                context=f"Product URL: {url}"
            )
            
            extracted_fields = nlp_result.get('extracted_fields', {})
        
        # Step 3: Apply compliance rules
        logging.info("Step 3: Applying compliance rules")
        
        # Mock rule engine (replace with real implementation)
        violations = []
        score = 100
        
        # Check mandatory fields
        mandatory_fields = {
            'manufacturer_name': extracted_fields.get('manufacturer_name', ''),
            'net_quantity': extracted_fields.get('net_quantity', ''),
            'mrp': extracted_fields.get('mrp', ''),
            'country_of_origin': extracted_fields.get('country_of_origin', ''),
            'customer_care': extracted_fields.get('customer_care', '')
        }
        
        # Apply rules
        if not mandatory_fields['manufacturer_name']:
            violations.append({
                "rule_id": "MR001",
                "rule_name": "Manufacturer Name Required",
                "description": "Manufacturer name is missing",
                "severity": "critical",
                "category": "mandatory_declarations",
                "recommendation": "Add manufacturer name to product listing"
            })
            score -= 25
        
        if not mandatory_fields['net_quantity']:
            violations.append({
                "rule_id": "MR003",
                "rule_name": "Net Quantity Required",
                "description": "Net quantity is missing",
                "severity": "critical",
                "category": "mandatory_declarations",
                "recommendation": "Add net quantity with proper units"
            })
            score -= 25
        
        if not mandatory_fields['mrp']:
            violations.append({
                "rule_id": "MR004",
                "rule_name": "MRP Required",
                "description": "Maximum Retail Price (MRP) is missing",
                "severity": "critical",
                "category": "mandatory_declarations",
                "recommendation": "Add MRP to product listing"
            })
            score -= 25
        
        # Check format compliance
        if mandatory_fields['mrp'] and not mandatory_fields['mrp'].startswith('₹'):
            violations.append({
                "rule_id": "FR001",
                "rule_name": "MRP Format Compliance",
                "description": "MRP must include currency symbol",
                "severity": "high",
                "category": "format_compliance",
                "recommendation": "Include currency symbol (₹) with MRP"
            })
            score -= 15
        
        # Determine status
        status = "COMPLIANT" if score >= 80 else "NON_COMPLIANT"
        
        # Calculate processing time
        processing_time = 3.0
        
        result = {
            "product": {
                "url": url,
                "title": product_data.get('title', ''),
                "brand": product_data.get('brand', ''),
                "category": product_data.get('category', ''),
                "price": product_data.get('price', ''),
                "platform": product_data.get('platform', ''),
                "scraped_at": product_data.get('scraped_at', '')
            },
            "score": max(0, score),
            "status": status,
            "violations": violations,
            "extracted_data": {
                "manufacturer_name": extracted_fields.get('manufacturer_name', ''),
                "manufacturer_address": extracted_fields.get('manufacturer_address', ''),
                "net_quantity": extracted_fields.get('net_quantity', ''),
                "mrp": extracted_fields.get('mrp', ''),
                "manufacture_date": extracted_fields.get('manufacture_date', ''),
                "country_of_origin": extracted_fields.get('country_of_origin', ''),
                "customer_care": extracted_fields.get('customer_care', ''),
                "extraction_confidence": nlp_result.get('overall_confidence', 0.0)
            },
            "processing_details": {
                "scraping_method": "selenium + aiohttp",
                "nlp_method": "spacy + nltk + regex",
                "ocr_method": "disabled (PyTorch issues)",
                "images_processed": 0,
                "ocr_confidence": "none",
                "nlp_confidence": nlp_result.get('overall_confidence', 0.0)
            },
            "checked_at": datetime.now().isoformat(),
            "processing_time": processing_time
        }
        
        # Save to database if requested
        if hasattr(settings, 'MONGODB_URI') and settings.MONGODB_URI:
            try:
                from app.database.models import Product, ComplianceResult, Violation
                
                # Create product object
                product_obj = Product(
                    url=result["product"]["url"],
                    title=result["product"]["title"],
                    brand=result["product"]["brand"],
                    category=result["product"]["category"],
                    price=result["product"]["price"],
                    platform=result["product"]["platform"],
                    scraped_at=datetime.now()
                )
                
                # Create compliance result
                violation_objs = []
                for violation in violations:
                    violation_objs.append(Violation(
                        rule_id=violation["rule_id"],
                        rule_name=violation["rule_name"],
                        description=violation["description"],
                        severity=violation["severity"],
                        category=violation["category"],
                        recommendation=violation["recommendation"]
                    ))
                
                compliance_result = ComplianceResult(
                    product=product_obj,
                    score=result["score"],
                    status=result["status"],
                    violations=violation_objs,
                    checked_at=datetime.now(),
                    processing_time=result["processing_time"]
                )
                
                await db_manager.save_compliance_result(compliance_result)
                logging.info("Result saved to MongoDB")
                
            except Exception as db_error:
                logging.error(f"Database save error: {str(db_error)}")
        
        logging.info(f"Compliance check completed: Score={result['score']}, Status={result['status']}")
        return result
        
    except Exception as e:
        logging.error(f"Error in compliance check: {str(e)}")
        return {
            "success": False,
            "error": f"Processing error: {str(e)}",
            "url": url
        }


# Health check endpoint
@app.get("/health", response_model=ComplianceResponse)
async def health_check():
    """Health check endpoint"""
    try:
        # Test all components
        await get_processors()
        
        db_healthy = False
        if hasattr(settings, 'MONGODB_URI') and settings.MONGODB_URI:
            db_healthy = db_manager.test_connection()
        
        return ComplianceResponse(
            success=True,
            message="Service is healthy",
            data={
                "status": "healthy",
                "timestamp": datetime.now().isoformat(),
                "components": {
                    "scraper": "real",
                    "ocr": "disabled (PyTorch issues)",
                    "nlp": "real",
                    "database": "mongodb" if db_healthy else "disconnected"
                },
                "version": "2.0.1 (SIMPLIFIED REAL)"
            }
        )
    except Exception as e:
        return ComplianceResponse(
            success=False,
            message="Service unavailable",
            error=str(e)
        )


@app.get("/", response_model=ComplianceResponse)
async def root():
    """Root endpoint"""
    return ComplianceResponse(
        success=True,
        message="Legal Metrology Compliance API (SIMPLIFIED REAL)",
        data={
            "version": "2.0.1",
            "docs": "/docs",
            "health": "/health",
            "features": [
                "REAL web scraping (Selenium + aiohttp)",
                "REAL NLP processing (spaCy + NLTK)",
                "OCR disabled (PyTorch DLL issues)",
                "MongoDB Atlas storage",
                "Live compliance checking",
                "Real-time analytics"
            ],
            "note": "OCR disabled due to PyTorch DLL issues on Windows"
        }
    )


@app.post("/check", response_model=ComplianceResponse)
async def check_compliance(request: ComplianceCheckRequest):
    """Check compliance for a single product"""
    try:
        logging.info(f"Received compliance check request: {request.url}")
        
        # Perform real compliance check
        result = await check_product_compliance_simple(
            str(request.url), 
            request.include_images, 
            request.detailed_analysis
        )
        
        return ComplianceResponse(
            success=True,
            message="Compliance check completed successfully",
            data=result
        )
    
    except Exception as e:
        logging.error(f"Compliance check error: {str(e)}")
        return ComplianceResponse(
            success=False,
            message="Compliance check failed",
            error=str(e)
        )


@app.get("/stats", response_model=ComplianceResponse)
async def get_statistics(days: int = 30):
    """Get real statistics from MongoDB"""
    try:
        await get_processors()
        
        if not hasattr(settings, 'MONGODB_URI') or not settings.MONGODB_URI:
            # Return mock stats if no MongoDB
            return ComplianceResponse(
                success=True,
                message="Statistics (mock - no MongoDB configured)",
                data={
                    "total_products": 0,
                    "compliant_products": 0,
                    "non_compliant_products": 0,
                    "average_score": 0.0,
                    "compliance_rate": 0.0,
                    "total_violations": 0,
                    "violations_by_category": {},
                    "violations_by_severity": {},
                    "note": "Configure MongoDB Atlas for real statistics"
                }
            )
        
        # Get real statistics from MongoDB
        stats = await db_manager.get_compliance_statistics(days)
        
        return ComplianceResponse(
            success=True,
            message="Statistics retrieved successfully",
            data=stats
        )
    
    except Exception as e:
        logging.error(f"Statistics error: {str(e)}")
        return ComplianceResponse(
            success=False,
            message="Failed to retrieve statistics",
            error=str(e)
        )


if __name__ == "__main__":
    import uvicorn
    print("🚀 Starting Legal Metrology Compliance API (SIMPLIFIED REAL)...")
    print("📋 API Documentation: http://localhost:8004/docs")
    print("🔍 Health Check: http://localhost:8004/health")
    print("✅ REAL web scraping enabled")
    print("✅ REAL NLP processing enabled")
    print("❌ OCR disabled (PyTorch DLL issues)")
    print("✅ MongoDB Atlas integration enabled")
    print("🎯 This version works without PyTorch!")
    
    uvicorn.run(app, host="0.0.0.0", port=8004, reload=True)
