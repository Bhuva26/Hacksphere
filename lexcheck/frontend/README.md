# ⚖️ LexCheck — Automated Compliance Checker
## Legal Metrology (Packaged Commodities) Rules, 2011

> AI-powered audit system for e-commerce product listings on Amazon, Flipkart, Meesho, etc.

---

## 🚀 Setup in 5 Minutes

### Step 1 — Backend

```bash
cd backend

# Install dependencies
pip install -r requirements.txt

# Install Tesseract OCR (for image text extraction)
# Ubuntu/Linux:
sudo apt-get install tesseract-ocr tesseract-ocr-hin

# Windows: download from https://github.com/UB-Mannheim/tesseract/wiki

# Set your MongoDB Atlas connection string
export MONGO_URI="mongodb+srv://USERNAME:PASSWORD@cluster0.mongodb.net/lexcheck?retryWrites=true&w=majority"

# Start Flask server
python app.py
# ✅ Running on http://localhost:5000
```

### Step 2 — Frontend

```bash
cd frontend

npm install
npm run dev
# ✅ Dashboard at http://localhost:5173
```

### Step 3 — Load Demo Data (for hackathon demo)

```bash
curl -X POST http://localhost:5000/api/seed
```
OR click **"Load Demo Data"** button in the dashboard.

---

## 📋 CSV Format

Your product URL CSV should look like this:

```csv
url
https://www.amazon.in/dp/B08N5R1TVK
https://www.flipkart.com/some-product/p/itm123
https://www.meesho.com/some-product/p/456
```

Upload via the **"New Scan"** tab in the dashboard.

---

## 🏗️ Full System Architecture

```
CSV / Single URL Input
        │
        ▼
┌─────────────────────┐
│   Web Crawler       │  ← requests + BeautifulSoup
│   (scrape_product)  │    Extracts title, description,
└────────┬────────────┘    specs, seller info
         │
         ▼
┌─────────────────────┐
│   Image OCR Engine  │  ← Tesseract OCR (eng+hin)
│   (run_ocr_on_...)  │    Reads text from product
└────────┬────────────┘    label/packaging images
         │
         ▼
┌─────────────────────┐
│   NLP Extractor     │  ← Regex + Keyword NLP
│   (extract_fields)  │    Extracts MRP value, qty,
└────────┬────────────┘    origin, mfg date
         │
         ▼
┌─────────────────────┐
│   Legal Rule Engine │  ← LM (PC) Rules 2011
│   (check_compliance)│    Validates 6 mandatory
└────────┬────────────┘    fields
         │
         ▼
┌─────────────────────┐
│   MongoDB Atlas     │  ← Stores full audit trail
│   (products_col)    │
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│   REST API (Flask)  │  ← /api/stats, /api/products
│                     │    /api/export, /api/jobs
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│   React Dashboard   │  ← Vite + Recharts
│   (LexCheck UI)     │    Real-time compliance view
└─────────────────────┘
```

---

## ⚖️ Legal Metrology Fields (6 Mandatory)

| Field | Rule | Weight |
|-------|------|--------|
| Manufacturer / Importer Details | Rule 6(1) | 20% |
| Net Quantity | Rule 6(2) | 15% |
| MRP (incl. all taxes) | Rule 6(3) | 25% |
| Date of Manufacture / Import | Rule 6(4) | 15% |
| Country of Origin | Rule 6(5) | 15% |
| Customer Care Details | Rule 6(6) | 10% |

---

## 🔌 API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Health check |
| GET | `/api/stats` | Dashboard statistics |
| GET | `/api/products` | All products (paginated) |
| GET | `/api/products?status=non_compliant` | Filter by status |
| GET | `/api/products?platform=Amazon` | Filter by platform |
| GET | `/api/products?search=amul` | Search by name |
| GET | `/api/products?sort=score_asc` | Sort by score |
| POST | `/api/process` | Scan single URL |
| POST | `/api/upload-csv` | Bulk CSV upload |
| GET | `/api/jobs/:id` | Job progress |
| GET | `/api/export` | Download CSV report |
| POST | `/api/seed` | Load demo data |
| DELETE | `/api/reset` | Clear all data |

---

## 🎯 Hackathon Presentation Script

1. **Open dashboard** → Show KPI cards (total, compliant, non-compliant)
2. **Click Products tab** → Show all 15 products with color-coded scores
3. **Filter by "Non-Compliant"** → Show critical violations
4. **Click any product card** → Detail panel with field-by-field audit
5. **Click New Scan** → Paste a real Amazon URL → watch it analyze
6. **Show Export CSV** → Downloadable compliance report for regulators
7. **Explain the pipeline** → Crawler → OCR → NLP → Rules → Dashboard

---

## 🧰 Tech Stack

- **Backend**: Python, Flask, BeautifulSoup4, Tesseract OCR, Regex NLP
- **Database**: MongoDB Atlas (cloud)
- **Frontend**: React 18, Vite, Recharts
- **Deployment**: Any cloud (AWS/GCP/Azure/Railway)
