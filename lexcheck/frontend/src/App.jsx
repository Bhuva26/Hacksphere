import { useState, useEffect, useRef, useCallback } from "react";
import {
  PieChart, Pie, Cell, Tooltip, ResponsiveContainer,
  BarChart, Bar, XAxis, YAxis, CartesianGrid,
  LineChart, Line, Area, AreaChart
} from "recharts";

// ─── Config ────────────────────────────────────────────────────────────────────
const API = "http://localhost:5000/api";

const FIELD_META = {
  manufacturer:      { label: "Manufacturer / Importer", icon: "🏭", short: "Manufacturer" },
  net_quantity:      { label: "Net Quantity",             icon: "⚖️",  short: "Net Qty" },
  mrp:               { label: "MRP (incl. all taxes)",    icon: "💰", short: "MRP" },
  manufacture_date:  { label: "Date of Manufacture",      icon: "📅", short: "Mfg Date" },
  country_of_origin: { label: "Country of Origin",        icon: "🌏", short: "Origin" },
  customer_care:     { label: "Customer Care Details",    icon: "📞", short: "Cust. Care" },
};

const PLATFORMS = ["All", "Amazon", "Flipkart", "Meesho", "Myntra", "Nykaa", "Snapdeal", "JioMart", "Other"];
const STATUS_MAP = {
  fully_compliant:    { label: "Compliant",     color: "#10b981", bg: "rgba(16,185,129,0.12)", border: "rgba(16,185,129,0.3)" },
  partially_compliant:{ label: "Partial",       color: "#f59e0b", bg: "rgba(245,158,11,0.12)", border: "rgba(245,158,11,0.3)" },
  non_compliant:      { label: "Non-Compliant", color: "#ef4444", bg: "rgba(239,68,68,0.12)",  border: "rgba(239,68,68,0.3)"  },
};
const RISK_MAP = {
  low:      { label: "Low",      color: "#10b981" },
  medium:   { label: "Medium",   color: "#f59e0b" },
  high:     { label: "High",     color: "#ef4444" },
  critical: { label: "Critical", color: "#dc2626" },
};

// ─── Mock data so UI works standalone without backend ────────────────────────
const MOCK_STATS = {
  total: 15,
  avg_compliance_score: 69.4,
  status_counts: { fully_compliant: 5, partially_compliant: 5, non_compliant: 5 },
  risk_counts: { low: 5, medium: 5, high: 3, critical: 2 },
  platforms: [
    { name: "Amazon",   count: 5, avg_score: 89.9 },
    { name: "Flipkart", count: 4, avg_score: 79.2 },
    { name: "Meesho",   count: 3, avg_score: 27.8 },
    { name: "Myntra",   count: 2, avg_score: 83.3 },
    { name: "Nykaa",    count: 1, avg_score: 66.7 },
  ],
  field_violations: { manufacturer: 6, net_quantity: 2, mrp: 1, manufacture_date: 8, country_of_origin: 5, customer_care: 7 },
  recent_scans: []
};

function makeMockProduct(i, title, platform, score, status, risk, violations) {
  const fields = {};
  Object.keys(FIELD_META).forEach(k => {
    fields[k] = {
      label: FIELD_META[k].label,
      present: !violations.includes(k),
      status: violations.includes(k) ? "violation" : "compliant"
    };
  });
  return {
    url: `https://${platform.toLowerCase()}.com/product/${i}`,
    title, platform, image_urls: [], ocr_extracted: false,
    scraped_at: new Date().toISOString(),
    scrape_status: "ok",
    compliance: { fields, compliance_score: score, overall_status: status, risk_level: risk,
                  violations_count: violations.length, violated_fields: violations,
                  total_fields: 6, compliant_fields: 6 - violations.length }
  };
}

const MOCK_PRODUCTS = [
  makeMockProduct(1,  "Amul Butter 500g Pasteurised",                        "Amazon",   100,  "fully_compliant",    "low",      []),
  makeMockProduct(2,  "Maggi 2-Minute Noodles Masala Pack of 12×70g",        "Flipkart", 83.3, "partially_compliant","medium",   ["manufacture_date"]),
  makeMockProduct(3,  "Himalaya Purifying Neem Face Wash 150ml",             "Amazon",   66.7, "partially_compliant","medium",   ["manufacture_date","customer_care"]),
  makeMockProduct(4,  "Generic Silicone Phone Case – No Brand",              "Meesho",   33.3, "non_compliant",      "high",     ["manufacturer","manufacture_date","country_of_origin","customer_care"]),
  makeMockProduct(5,  "Unbranded Mixed Spices Powder 200g",                  "Meesho",   16.7, "non_compliant",      "critical", ["manufacturer","net_quantity","manufacture_date","country_of_origin","customer_care"]),
  makeMockProduct(6,  "Dabur Honey 100% Pure 500g",                          "Amazon",   100,  "fully_compliant",    "low",      []),
  makeMockProduct(7,  "Imported Belgian Dark Chocolate Bar 100g",            "Flipkart", 50.0, "non_compliant",      "high",     ["manufacturer","manufacture_date","customer_care"]),
  makeMockProduct(8,  "Cotton Slim Fit T-Shirt XL Solid Blue",               "Myntra",   83.3, "partially_compliant","medium",   ["manufacture_date"]),
  makeMockProduct(9,  "Organic Ashwagandha Capsules 500mg – 60ct",           "Amazon",   100,  "fully_compliant",    "low",      []),
  makeMockProduct(10, "Fortune Sunflower Refined Oil 1L",                    "Flipkart", 100,  "fully_compliant",    "low",      []),
  makeMockProduct(11, "Lakme Absolute Argan Oil Lip Color Mauve",            "Nykaa",    66.7, "partially_compliant","medium",   ["manufacture_date","net_quantity"]),
  makeMockProduct(12, "Plastic Building Blocks Set for Kids (no label)",     "Snapdeal", 0,    "non_compliant",      "critical", ["manufacturer","net_quantity","mrp","manufacture_date","country_of_origin","customer_care"]),
  makeMockProduct(13, "Patanjali Dant Kanti Toothpaste 200g",                "Amazon",   83.3, "partially_compliant","medium",   ["customer_care"]),
  makeMockProduct(14, "Skin Glow Fairness Cream 50g – Unknown Brand",        "Meesho",   33.3, "non_compliant",      "high",     ["manufacturer","manufacture_date","country_of_origin","customer_care"]),
  makeMockProduct(15, "Tata Salt Iodised 1kg",                               "JioMart",  100,  "fully_compliant",    "low",      []),
];

// ─── Utility helpers ──────────────────────────────────────────────────────────
function scoreColor(n) {
  if (n >= 80) return "#10b981";
  if (n >= 50) return "#f59e0b";
  if (n > 0)   return "#ef4444";
  return "#dc2626";
}

function ScoreRing({ score, size = 56 }) {
  const r = size / 2 - 5;
  const circ = 2 * Math.PI * r;
  const dash = (Math.max(0, score) / 100) * circ;
  const col = scoreColor(score);
  const fs = size < 50 ? 9 : size < 70 ? 11 : 14;
  return (
    <svg width={size} height={size}>
      <circle cx={size/2} cy={size/2} r={r} fill="none" stroke="#1e293b" strokeWidth={4.5} />
      <circle cx={size/2} cy={size/2} r={r} fill="none" stroke={col} strokeWidth={4.5}
        strokeDasharray={`${dash} ${circ}`} strokeLinecap="round"
        transform={`rotate(-90 ${size/2} ${size/2})`}
        style={{ transition: "stroke-dasharray 0.7s ease" }} />
      <text x={size/2} y={size/2+1} textAnchor="middle" dominantBaseline="middle"
        fill={col} fontSize={fs} fontWeight="700" fontFamily="'DM Mono', monospace">
        {score}%
      </text>
    </svg>
  );
}

function Badge({ status }) {
  const m = STATUS_MAP[status] || { label: status, color: "#94a3b8", bg: "transparent", border: "#334155" };
  return (
    <span style={{
      padding: "2px 9px", borderRadius: 20, fontSize: 10, fontWeight: 700,
      background: m.bg, border: `1px solid ${m.border}`, color: m.color,
      letterSpacing: 0.4, textTransform: "uppercase"
    }}>{m.label}</span>
  );
}

function RiskBadge({ risk }) {
  const m = RISK_MAP[risk] || { label: risk, color: "#94a3b8" };
  return (
    <span style={{ fontSize: 10, fontWeight: 700, color: m.color, letterSpacing: 0.4 }}>
      ◆ {m.label.toUpperCase()}
    </span>
  );
}

// ─── Custom Tooltip ────────────────────────────────────────────────────────────
const ChartTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div style={{
      background: "#0f172a", border: "1px solid #1e293b",
      borderRadius: 8, padding: "8px 12px", fontSize: 12
    }}>
      {label && <div style={{ color: "#94a3b8", marginBottom: 4 }}>{label}</div>}
      {payload.map((p, i) => (
        <div key={i} style={{ color: p.color || "#e2e8f0" }}>
          {p.name}: <b>{p.value}</b>
        </div>
      ))}
    </div>
  );
};

// ═══════════════════════════════════════════════════════════════════════════════
// MAIN APP
// ═══════════════════════════════════════════════════════════════════════════════
export default function App() {
  const [view, setView]               = useState("dashboard");
  const [stats, setStats]             = useState(MOCK_STATS);
  const [products, setProducts]       = useState(MOCK_PRODUCTS);
  const [totalProducts, setTotal]     = useState(MOCK_PRODUCTS.length);
  const [detail, setDetail]           = useState(null);
  const [page, setPage]               = useState(1);
  const [statusF, setStatusF]         = useState("All");
  const [platformF, setPlatformF]     = useState("All");
  const [search, setSearch]           = useState("");
  const [sortBy, setSortBy]           = useState("date");
  const [singleUrl, setSingleUrl]     = useState("");
  const [scanMsg, setScanMsg]         = useState("");
  const [scanning, setScanning]       = useState(false);
  const [uploading, setUploading]     = useState(false);
  const [jobId, setJobId]             = useState(null);
  const [jobProgress, setJobProgress] = useState(null);
  const [backendUp, setBackendUp]     = useState(false);
  const fileRef = useRef();

  // ── Try to connect to backend ──────────────────────────────────────────────
  useEffect(() => {
    fetch(`${API}/health`)
      .then(r => r.json())
      .then(() => {
        setBackendUp(true);
        loadStats();
        loadProducts();
      })
      .catch(() => setBackendUp(false));
  }, []);

  async function loadStats() {
    try {
      const r = await fetch(`${API}/stats`);
      const d = await r.json();
      setStats(d);
    } catch (e) { /* use mock */ }
  }

  async function loadProducts() {
    try {
      const params = new URLSearchParams({ page, limit: 20, sort: sortBy });
      if (statusF !== "All") params.set("status", statusF);
      if (platformF !== "All") params.set("platform", platformF);
      if (search) params.set("search", search);

      const r = await fetch(`${API}/products?${params}`);
      const d = await r.json();
      setProducts(d.products);
      setTotal(d.total);
    } catch (e) { /* use mock */ }
  }

  useEffect(() => { if (backendUp) loadProducts(); }, [statusF, platformF, search, sortBy, page]);

  // ── Job polling ────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!jobId) return;
    const interval = setInterval(async () => {
      try {
        const r = await fetch(`${API}/jobs/${jobId}`);
        const d = await r.json();
        setJobProgress(d);
        if (d.status === "done") {
          clearInterval(interval);
          setJobId(null);
          loadStats();
          loadProducts();
          setScanMsg(`✅ Scan complete! ${d.total} products processed.`);
        }
      } catch (e) { clearInterval(interval); }
    }, 2000);
    return () => clearInterval(interval);
  }, [jobId]);

  // ── Single URL scan ────────────────────────────────────────────────────────
  async function handleSingleScan() {
    if (!singleUrl.trim()) return;
    setScanning(true);
    setScanMsg("Scanning…");
    try {
      const r = await fetch(`${API}/process`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: singleUrl.trim() })
      });
      const d = await r.json();
      setScanMsg("✅ Done! Product added.");
      setSingleUrl("");
      loadStats();
      loadProducts();
    } catch (e) {
      setScanMsg("❌ Backend offline — using demo mode");
    }
    setScanning(false);
  }

  // ── CSV Upload ─────────────────────────────────────────────────────────────
  async function handleCsvUpload(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setScanMsg("Uploading CSV…");
    const fd = new FormData();
    fd.append("file", file);
    try {
      const r = await fetch(`${API}/upload-csv`, { method: "POST", body: fd });
      const d = await r.json();
      setJobId(d.job_id);
      setScanMsg(`📂 Processing ${d.urls_count} URLs…`);
    } catch (e) {
      setScanMsg("❌ Backend offline — using demo mode");
    }
    setUploading(false);
  }

  // ── Seed demo ──────────────────────────────────────────────────────────────
  async function seedDemo() {
    try {
      await fetch(`${API}/seed`, { method: "POST" });
      loadStats(); loadProducts();
      setScanMsg("✅ Demo data loaded!");
    } catch (e) { setScanMsg("❌ Backend offline"); }
  }

  // ── Filtered mock products (when backend is off) ───────────────────────────
  const displayProducts = backendUp ? products : MOCK_PRODUCTS.filter(p => {
    const ms = statusF === "All" || p.compliance.overall_status === statusF;
    const mp = platformF === "All" || p.platform === platformF;
    const mq = !search || p.title.toLowerCase().includes(search.toLowerCase());
    return ms && mp && mq;
  });

  const displayStats = stats;

  // ── Chart data prep ────────────────────────────────────────────────────────
  const pieData = [
    { name: "Compliant",  value: displayStats.status_counts?.fully_compliant    || 0, color: "#10b981" },
    { name: "Partial",    value: displayStats.status_counts?.partially_compliant || 0, color: "#f59e0b" },
    { name: "Non-Compliant", value: displayStats.status_counts?.non_compliant   || 0, color: "#ef4444" },
  ];

  const violationBar = Object.entries(displayStats.field_violations || {}).map(([k, v]) => ({
    name: FIELD_META[k]?.short || k, value: v
  })).sort((a, b) => b.value - a.value);

  const platformBar = (displayStats.platforms || []).map(p => ({
    name: p.name, products: p.count, avgScore: p.avg_score
  }));

  const riskData = [
    { name: "Low",      value: displayStats.risk_counts?.low      || 0, color: "#10b981" },
    { name: "Medium",   value: displayStats.risk_counts?.medium   || 0, color: "#f59e0b" },
    { name: "High",     value: displayStats.risk_counts?.high     || 0, color: "#ef4444" },
    { name: "Critical", value: displayStats.risk_counts?.critical || 0, color: "#dc2626" },
  ];

  // ─────────────────────────────────────────────────────────────────────────────
  return (
    <div style={{ minHeight: "100vh", background: "#020817", color: "#e2e8f0",
                  fontFamily: "'IBM Plex Sans', 'Segoe UI', sans-serif" }}>

      {/* Google Fonts */}
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;600&display=swap');
        * { box-sizing: border-box; margin: 0; padding: 0; }
        ::-webkit-scrollbar { width: 6px; } ::-webkit-scrollbar-track { background: #0f172a; }
        ::-webkit-scrollbar-thumb { background: #1e293b; border-radius: 3px; }
        input, select, button { font-family: inherit; }
        .card:hover { border-color: #334155 !important; transform: translateY(-1px); }
        .nav-btn:hover { background: rgba(255,255,255,0.05) !important; color: #e2e8f0 !important; }
        .pcard:hover { border-color: #334155 !important; }
        .action-btn:hover { opacity: 0.85; }
      `}</style>

      {/* ── Sidebar ──────────────────────────────────────────────────────────── */}
      <aside style={{
        position: "fixed", left: 0, top: 0, bottom: 0, width: 230,
        background: "#020817", borderRight: "1px solid #0f172a",
        display: "flex", flexDirection: "column", zIndex: 100
      }}>
        {/* Brand */}
        <div style={{ padding: "22px 20px 20px", borderBottom: "1px solid #0f172a" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div style={{
              width: 38, height: 38, borderRadius: 10, flexShrink: 0,
              background: "linear-gradient(135deg, #1d4ed8 0%, #7c3aed 100%)",
              display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18
            }}>⚖</div>
            <div>
              <div style={{ fontWeight: 800, fontSize: 15, letterSpacing: -0.3, color: "#f1f5f9" }}>
                LexCheck
              </div>
              <div style={{ fontSize: 9, color: "#475569", letterSpacing: 0.8, textTransform: "uppercase", marginTop: 1 }}>
                Compliance AI
              </div>
            </div>
          </div>
          {/* Live indicator */}
          <div style={{ marginTop: 14, display: "flex", alignItems: "center", gap: 6 }}>
            <div style={{
              width: 7, height: 7, borderRadius: "50%",
              background: backendUp ? "#10b981" : "#f59e0b",
              boxShadow: `0 0 6px ${backendUp ? "#10b981" : "#f59e0b"}`
            }} />
            <span style={{ fontSize: 10, color: "#475569" }}>
              {backendUp ? "Backend Connected" : "Demo Mode"}
            </span>
          </div>
        </div>

        {/* Nav */}
        <nav style={{ padding: "12px 10px", flex: 1 }}>
          {[
            { id: "dashboard", icon: "◈", label: "Dashboard" },
            { id: "products",  icon: "◉", label: "Products" },
            { id: "scan",      icon: "⊕", label: "New Scan" },
          ].map(n => (
            <button key={n.id} onClick={() => setView(n.id)}
              className="nav-btn"
              style={{
                width: "100%", display: "flex", alignItems: "center", gap: 10,
                padding: "9px 12px", borderRadius: 8, marginBottom: 3,
                background: view === n.id ? "rgba(29,78,216,0.15)" : "transparent",
                border: `1px solid ${view === n.id ? "rgba(29,78,216,0.35)" : "transparent"}`,
                color: view === n.id ? "#93c5fd" : "#64748b",
                cursor: "pointer", fontSize: 13, fontWeight: view === n.id ? 600 : 400,
                transition: "all 0.15s"
              }}>
              <span style={{ fontSize: 15, opacity: 0.9 }}>{n.icon}</span>
              {n.label}
            </button>
          ))}
        </nav>

        {/* Stats Summary */}
        <div style={{ padding: "14px 14px 20px", borderTop: "1px solid #0f172a" }}>
          <div style={{ fontSize: 9, color: "#334155", letterSpacing: 1, textTransform: "uppercase", marginBottom: 10 }}>
            Summary
          </div>
          {[
            { label: "Total Scanned",   value: displayStats.total || 0,            color: "#e2e8f0" },
            { label: "Avg Score",        value: `${displayStats.avg_compliance_score || 0}%`, color: scoreColor(displayStats.avg_compliance_score || 0) },
            { label: "Violations Found", value: displayStats.status_counts?.non_compliant || 0, color: "#ef4444" },
          ].map(s => (
            <div key={s.label} style={{ display: "flex", justifyContent: "space-between", marginBottom: 7 }}>
              <span style={{ fontSize: 11, color: "#475569" }}>{s.label}</span>
              <span style={{ fontSize: 11, fontWeight: 700, color: s.color,
                             fontFamily: "'IBM Plex Mono', monospace" }}>{s.value}</span>
            </div>
          ))}
        </div>
      </aside>

      {/* ── Main ─────────────────────────────────────────────────────────────── */}
      <main style={{ marginLeft: 230, minHeight: "100vh" }}>

        {/* Top bar */}
        <div style={{
          position: "sticky", top: 0, zIndex: 50,
          background: "rgba(2,8,23,0.92)", backdropFilter: "blur(12px)",
          borderBottom: "1px solid #0f172a", padding: "14px 32px",
          display: "flex", justifyContent: "space-between", alignItems: "center"
        }}>
          <div>
            <h1 style={{ fontSize: 17, fontWeight: 700, color: "#f1f5f9", letterSpacing: -0.3 }}>
              { view === "dashboard" ? "Compliance Overview"
              : view === "products"  ? "Product Listings"
              : "New Scan" }
            </h1>
            <p style={{ fontSize: 11, color: "#334155", marginTop: 2 }}>
              Legal Metrology (Packaged Commodities) Rules, 2011
            </p>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <button onClick={() => { window.open(`${API}/export`, "_blank") }}
              style={{
                padding: "6px 14px", borderRadius: 7, fontSize: 11, fontWeight: 600,
                background: "transparent", border: "1px solid #1e293b",
                color: "#64748b", cursor: "pointer"
              }}>
              ↓ Export CSV
            </button>
            {backendUp && (
              <button onClick={seedDemo}
                style={{
                  padding: "6px 14px", borderRadius: 7, fontSize: 11, fontWeight: 600,
                  background: "rgba(29,78,216,0.15)", border: "1px solid rgba(29,78,216,0.3)",
                  color: "#93c5fd", cursor: "pointer"
                }}>
                Load Demo Data
              </button>
            )}
          </div>
        </div>

        <div style={{ padding: "24px 32px" }}>

          {/* ════════════ DASHBOARD ════════════ */}
          {view === "dashboard" && (
            <>
              {/* KPI Row */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 14, marginBottom: 20 }}>
                {[
                  { label: "Products Scanned",   value: displayStats.total || 0,
                    icon: "◈", col: "#3b82f6",  bg: "rgba(59,130,246,0.08)",  bd: "rgba(59,130,246,0.2)" },
                  { label: "Fully Compliant",     value: displayStats.status_counts?.fully_compliant || 0,
                    icon: "✓", col: "#10b981",  bg: "rgba(16,185,129,0.08)",  bd: "rgba(16,185,129,0.2)" },
                  { label: "Partial Violations",  value: displayStats.status_counts?.partially_compliant || 0,
                    icon: "⚠", col: "#f59e0b",  bg: "rgba(245,158,11,0.08)",  bd: "rgba(245,158,11,0.2)" },
                  { label: "Non-Compliant",       value: displayStats.status_counts?.non_compliant || 0,
                    icon: "✕", col: "#ef4444",  bg: "rgba(239,68,68,0.08)",   bd: "rgba(239,68,68,0.2)"  },
                ].map(c => (
                  <div key={c.label} className="card"
                    style={{ background: c.bg, border: `1px solid ${c.bd}`, borderRadius: 12,
                             padding: "18px 20px", transition: "all 0.2s", cursor: "default" }}>
                    <div style={{ fontSize: 20, color: c.col, marginBottom: 10 }}>{c.icon}</div>
                    <div style={{ fontSize: 30, fontWeight: 800, color: "#f1f5f9", lineHeight: 1,
                                  fontFamily: "'IBM Plex Mono', monospace" }}>{c.value}</div>
                    <div style={{ fontSize: 11, color: "#64748b", marginTop: 5 }}>{c.label}</div>
                  </div>
                ))}
              </div>

              {/* Score banner */}
              <div style={{
                background: "linear-gradient(135deg, rgba(29,78,216,0.1) 0%, rgba(124,58,237,0.1) 100%)",
                border: "1px solid rgba(99,102,241,0.25)", borderRadius: 12,
                padding: "16px 24px", marginBottom: 20,
                display: "flex", alignItems: "center", gap: 20
              }}>
                <ScoreRing score={displayStats.avg_compliance_score || 0} size={80} />
                <div>
                  <div style={{ fontSize: 15, fontWeight: 700, color: "#f1f5f9" }}>
                    Average Platform Compliance Score
                  </div>
                  <div style={{ fontSize: 12, color: "#64748b", marginTop: 3 }}>
                    Across all {displayStats.total} product listings monitored under LM Rules 2011
                  </div>
                  <div style={{ display: "flex", gap: 16, marginTop: 8 }}>
                    {pieData.map(d => (
                      <div key={d.name} style={{ display: "flex", alignItems: "center", gap: 5 }}>
                        <div style={{ width: 7, height: 7, borderRadius: 2, background: d.color }} />
                        <span style={{ fontSize: 11, color: "#94a3b8" }}>{d.name}: </span>
                        <span style={{ fontSize: 11, color: d.color, fontWeight: 700 }}>{d.value}</span>
                      </div>
                    ))}
                  </div>
                </div>
                <div style={{ marginLeft: "auto", textAlign: "right" }}>
                  <div style={{ fontSize: 42, fontWeight: 800,
                                color: scoreColor(displayStats.avg_compliance_score || 0),
                                fontFamily: "'IBM Plex Mono', monospace",
                                lineHeight: 1 }}>
                    {displayStats.avg_compliance_score || 0}%
                  </div>
                  <div style={{ fontSize: 11, color: "#475569", marginTop: 4 }}>
                    Overall Score
                  </div>
                </div>
              </div>

              {/* Charts Row 1 */}
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1.5fr 1fr", gap: 14, marginBottom: 14 }}>
                {/* Pie */}
                <div style={{ background: "#070f1f", border: "1px solid #0f172a", borderRadius: 12, padding: 20 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, color: "#64748b", marginBottom: 14 }}>
                    Compliance Breakdown
                  </div>
                  <div style={{ display: "flex", justifyContent: "center" }}>
                    <PieChart width={160} height={160}>
                      <Pie data={pieData} cx={80} cy={80} innerRadius={50} outerRadius={72}
                        dataKey="value" paddingAngle={4} stroke="none">
                        {pieData.map((e, i) => <Cell key={i} fill={e.color} />)}
                      </Pie>
                      <Tooltip content={<ChartTooltip />} />
                    </PieChart>
                  </div>
                  {pieData.map(d => (
                    <div key={d.name} style={{
                      display: "flex", justifyContent: "space-between",
                      alignItems: "center", marginBottom: 6
                    }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                        <div style={{ width: 8, height: 8, borderRadius: 2, background: d.color }} />
                        <span style={{ fontSize: 11, color: "#64748b" }}>{d.name}</span>
                      </div>
                      <span style={{ fontSize: 12, fontWeight: 700, color: d.color,
                                     fontFamily: "'IBM Plex Mono', monospace" }}>{d.value}</span>
                    </div>
                  ))}
                </div>

                {/* Violations Bar */}
                <div style={{ background: "#070f1f", border: "1px solid #0f172a", borderRadius: 12, padding: 20 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, color: "#64748b", marginBottom: 14 }}>
                    Violations by LM Field
                  </div>
                  <ResponsiveContainer width="100%" height={195}>
                    <BarChart data={violationBar} layout="vertical" barSize={11}
                              margin={{ left: 0, right: 16, top: 0, bottom: 0 }}>
                      <XAxis type="number" hide />
                      <YAxis type="category" dataKey="name" width={90}
                        tick={{ fill: "#475569", fontSize: 10 }} axisLine={false} tickLine={false} />
                      <Tooltip content={<ChartTooltip />} />
                      <Bar dataKey="value" radius={[0, 5, 5, 0]} name="Violations">
                        {violationBar.map((_, i) => (
                          <Cell key={i} fill={`hsl(${10 + i * 15}, 80%, 55%)`} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                {/* Risk distribution */}
                <div style={{ background: "#070f1f", border: "1px solid #0f172a", borderRadius: 12, padding: 20 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, color: "#64748b", marginBottom: 14 }}>
                    Risk Distribution
                  </div>
                  {riskData.map(r => {
                    const max = Math.max(...riskData.map(x => x.value), 1);
                    return (
                      <div key={r.name} style={{ marginBottom: 14 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                          <span style={{ fontSize: 11, color: "#64748b" }}>{r.name} Risk</span>
                          <span style={{ fontSize: 11, fontWeight: 700, color: r.color,
                                         fontFamily: "'IBM Plex Mono', monospace" }}>{r.value}</span>
                        </div>
                        <div style={{ height: 6, background: "#0f172a", borderRadius: 3, overflow: "hidden" }}>
                          <div style={{
                            height: "100%", background: r.color,
                            width: `${(r.value / max) * 100}%`,
                            borderRadius: 3, transition: "width 0.7s ease",
                            boxShadow: `0 0 8px ${r.color}88`
                          }} />
                        </div>
                      </div>
                    );
                  })}
                  <div style={{ marginTop: 16, padding: "10px 12px", background: "#0f172a",
                                borderRadius: 8, border: "1px solid rgba(239,68,68,0.2)" }}>
                    <div style={{ fontSize: 10, color: "#64748b" }}>Critical Products</div>
                    <div style={{ fontSize: 22, fontWeight: 800, color: "#dc2626",
                                  fontFamily: "'IBM Plex Mono', monospace" }}>
                      {displayStats.risk_counts?.critical || 0}
                    </div>
                    <div style={{ fontSize: 10, color: "#ef4444" }}>Require immediate action</div>
                  </div>
                </div>
              </div>

              {/* Platform bar */}
              <div style={{ background: "#070f1f", border: "1px solid #0f172a", borderRadius: 12, padding: 20 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: "#64748b", marginBottom: 14 }}>
                  Compliance by Platform
                </div>
                <ResponsiveContainer width="100%" height={160}>
                  <BarChart data={platformBar} barGap={4} barSize={28}
                            margin={{ top: 0, right: 0, left: -15, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="#0f172a" />
                    <XAxis dataKey="name" tick={{ fill: "#475569", fontSize: 11 }}
                      axisLine={false} tickLine={false} />
                    <YAxis tick={{ fill: "#334155", fontSize: 10 }} axisLine={false} tickLine={false} />
                    <Tooltip content={<ChartTooltip />} />
                    <Bar dataKey="products" name="Products" fill="#1d4ed8" radius={[4,4,0,0]} />
                    <Bar dataKey="avgScore" name="Avg Score" fill="#7c3aed" radius={[4,4,0,0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </>
          )}

          {/* ════════════ PRODUCTS ════════════ */}
          {view === "products" && (
            <>
              {/* Filters */}
              <div style={{ display: "flex", gap: 10, marginBottom: 18, flexWrap: "wrap" }}>
                <input value={search} onChange={e => setSearch(e.target.value)}
                  placeholder="🔍  Search product name…"
                  style={{
                    flex: 1, minWidth: 220, background: "#070f1f",
                    border: "1px solid #0f172a", borderRadius: 8,
                    color: "#e2e8f0", padding: "9px 14px", fontSize: 12, outline: "none"
                  }} />
                <select value={statusF} onChange={e => { setStatusF(e.target.value); setPage(1); }}
                  style={{ background: "#070f1f", border: "1px solid #0f172a", borderRadius: 8,
                           color: "#e2e8f0", padding: "9px 14px", fontSize: 12, outline: "none", cursor: "pointer" }}>
                  <option value="All">All Status</option>
                  <option value="fully_compliant">✓ Compliant</option>
                  <option value="partially_compliant">⚠ Partial</option>
                  <option value="non_compliant">✕ Non-Compliant</option>
                </select>
                <select value={platformF} onChange={e => { setPlatformF(e.target.value); setPage(1); }}
                  style={{ background: "#070f1f", border: "1px solid #0f172a", borderRadius: 8,
                           color: "#e2e8f0", padding: "9px 14px", fontSize: 12, outline: "none", cursor: "pointer" }}>
                  {PLATFORMS.map(p => <option key={p} value={p}>{p === "All" ? "All Platforms" : p}</option>)}
                </select>
                <select value={sortBy} onChange={e => setSortBy(e.target.value)}
                  style={{ background: "#070f1f", border: "1px solid #0f172a", borderRadius: 8,
                           color: "#e2e8f0", padding: "9px 14px", fontSize: 12, outline: "none", cursor: "pointer" }}>
                  <option value="date">Latest First</option>
                  <option value="score_asc">Score ↑</option>
                  <option value="score_desc">Score ↓</option>
                </select>
                <div style={{ padding: "9px 14px", background: "#070f1f", border: "1px solid #0f172a",
                              borderRadius: 8, color: "#475569", fontSize: 12, whiteSpace: "nowrap" }}>
                  {displayProducts.length} results
                </div>
              </div>

              {/* Grid */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))", gap: 12 }}>
                {displayProducts.map((p, i) => (
                  <ProductCard key={i} product={p}
                    selected={detail?.url === p.url}
                    onClick={() => setDetail(detail?.url === p.url ? null : p)} />
                ))}
              </div>

              {displayProducts.length === 0 && (
                <div style={{ textAlign: "center", padding: "60px 20px", color: "#334155" }}>
                  <div style={{ fontSize: 36, marginBottom: 12 }}>◈</div>
                  <div style={{ fontSize: 14 }}>No products match your filters</div>
                </div>
              )}
            </>
          )}

          {/* ════════════ SCAN ════════════ */}
          {view === "scan" && (
            <div style={{ maxWidth: 640 }}>
              <div style={{ background: "#070f1f", border: "1px solid #0f172a", borderRadius: 12, padding: 28, marginBottom: 16 }}>
                <div style={{ fontSize: 14, fontWeight: 700, color: "#f1f5f9", marginBottom: 6 }}>
                  Scan Single Product URL
                </div>
                <div style={{ fontSize: 12, color: "#475569", marginBottom: 18 }}>
                  Paste any Amazon, Flipkart, Meesho, or other e-commerce product URL
                </div>
                <div style={{ display: "flex", gap: 10 }}>
                  <input value={singleUrl} onChange={e => setSingleUrl(e.target.value)}
                    onKeyDown={e => e.key === "Enter" && handleSingleScan()}
                    placeholder="https://www.amazon.in/dp/XXXXXXXXXX"
                    style={{
                      flex: 1, background: "#0f172a", border: "1px solid #1e293b",
                      borderRadius: 8, color: "#e2e8f0", padding: "10px 14px",
                      fontSize: 13, outline: "none"
                    }} />
                  <button onClick={handleSingleScan} disabled={scanning}
                    className="action-btn"
                    style={{
                      padding: "10px 22px", borderRadius: 8, cursor: "pointer",
                      background: scanning ? "#1e293b" : "linear-gradient(135deg, #1d4ed8, #7c3aed)",
                      border: "none", color: "#fff", fontSize: 13, fontWeight: 700,
                      transition: "opacity 0.2s", whiteSpace: "nowrap"
                    }}>
                    {scanning ? "Scanning…" : "Analyze →"}
                  </button>
                </div>
              </div>

              <div style={{ background: "#070f1f", border: "1px solid #0f172a", borderRadius: 12, padding: 28, marginBottom: 16 }}>
                <div style={{ fontSize: 14, fontWeight: 700, color: "#f1f5f9", marginBottom: 6 }}>
                  Bulk Upload CSV
                </div>
                <div style={{ fontSize: 12, color: "#475569", marginBottom: 18 }}>
                  Upload a CSV file with a <code style={{ color: "#93c5fd" }}>url</code> column (50–100 URLs)
                </div>
                <input ref={fileRef} type="file" accept=".csv,.txt"
                  onChange={handleCsvUpload} style={{ display: "none" }} />
                <button onClick={() => fileRef.current?.click()} disabled={uploading}
                  className="action-btn"
                  style={{
                    padding: "11px 24px", borderRadius: 8, cursor: "pointer",
                    background: uploading ? "#1e293b" : "transparent",
                    border: "1px solid #1e293b", color: "#93c5fd",
                    fontSize: 13, fontWeight: 600, transition: "opacity 0.2s"
                  }}>
                  {uploading ? "Uploading…" : "📂 Choose CSV File"}
                </button>

                {/* Job progress */}
                {jobProgress && (
                  <div style={{ marginTop: 16 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 6 }}>
                      <span style={{ color: "#64748b" }}>Processing…</span>
                      <span style={{ color: "#93c5fd", fontFamily: "'IBM Plex Mono', monospace" }}>
                        {jobProgress.processed}/{jobProgress.total}
                      </span>
                    </div>
                    <div style={{ height: 6, background: "#0f172a", borderRadius: 3 }}>
                      <div style={{
                        height: "100%", borderRadius: 3,
                        background: "linear-gradient(90deg, #1d4ed8, #7c3aed)",
                        width: `${(jobProgress.processed / Math.max(jobProgress.total, 1)) * 100}%`,
                        transition: "width 0.5s ease"
                      }} />
                    </div>
                  </div>
                )}
              </div>

              {scanMsg && (
                <div style={{
                  padding: "12px 16px", borderRadius: 8,
                  background: scanMsg.includes("✅") ? "rgba(16,185,129,0.1)" : "rgba(239,68,68,0.1)",
                  border: `1px solid ${scanMsg.includes("✅") ? "rgba(16,185,129,0.3)" : "rgba(239,68,68,0.3)"}`,
                  color: scanMsg.includes("✅") ? "#10b981" : "#ef4444",
                  fontSize: 13
                }}>
                  {scanMsg}
                </div>
              )}

              {/* Field legend */}
              <div style={{ background: "#070f1f", border: "1px solid #0f172a", borderRadius: 12, padding: 24, marginTop: 16 }}>
                <div style={{ fontSize: 13, fontWeight: 700, color: "#f1f5f9", marginBottom: 14 }}>
                  Legal Metrology Fields Checked
                </div>
                {Object.entries(FIELD_META).map(([k, v]) => (
                  <div key={k} style={{
                    display: "flex", gap: 12, alignItems: "center",
                    padding: "9px 12px", background: "#0f172a", borderRadius: 8, marginBottom: 6
                  }}>
                    <span style={{ fontSize: 16 }}>{v.icon}</span>
                    <div>
                      <div style={{ fontSize: 12, fontWeight: 600, color: "#e2e8f0" }}>{v.label}</div>
                      <div style={{ fontSize: 10, color: "#475569", marginTop: 1 }}>
                        Required under LM (PC) Rules, 2011
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

        </div>
      </main>

      {/* ── Detail Panel ───────────────────────────────────────────────────────── */}
      {detail && (
        <div style={{
          position: "fixed", right: 0, top: 0, bottom: 0, width: 380,
          background: "#030d1e", borderLeft: "1px solid #0f172a",
          overflowY: "auto", zIndex: 200, padding: 24,
          boxShadow: "-8px 0 32px rgba(0,0,0,0.6)"
        }}>
          {/* Header */}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
            <span style={{ fontSize: 12, fontWeight: 700, color: "#475569",
                           textTransform: "uppercase", letterSpacing: 1 }}>
              Product Detail
            </span>
            <button onClick={() => setDetail(null)}
              style={{ background: "#0f172a", border: "1px solid #1e293b", color: "#64748b",
                       width: 28, height: 28, borderRadius: 7, cursor: "pointer", fontSize: 13 }}>
              ✕
            </button>
          </div>

          {/* Title & meta */}
          <div style={{ marginBottom: 20 }}>
            <h2 style={{ fontSize: 14, fontWeight: 700, color: "#f1f5f9", lineHeight: 1.5, marginBottom: 10 }}>
              {detail.title}
            </h2>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              <span style={{ fontSize: 10, padding: "2px 9px", borderRadius: 12,
                             background: "#0f172a", border: "1px solid #1e293b", color: "#64748b" }}>
                {detail.platform}
              </span>
              <Badge status={detail.compliance.overall_status} />
              <RiskBadge risk={detail.compliance.risk_level} />
              {detail.ocr_extracted && (
                <span style={{ fontSize: 10, padding: "2px 9px", borderRadius: 12,
                               background: "rgba(59,130,246,0.1)", border: "1px solid rgba(59,130,246,0.25)",
                               color: "#3b82f6" }}>
                  OCR ✓
                </span>
              )}
            </div>
          </div>

          {/* Score */}
          <div style={{
            display: "flex", justifyContent: "center", padding: "20px 0 16px",
            borderTop: "1px solid #0f172a", borderBottom: "1px solid #0f172a", marginBottom: 20
          }}>
            <div style={{ textAlign: "center" }}>
              <ScoreRing score={detail.compliance.compliance_score} size={110} />
              <div style={{ fontSize: 11, color: "#475569", marginTop: 8 }}>
                {detail.compliance.compliant_fields}/{detail.compliance.total_fields} fields present
              </div>
            </div>
          </div>

          {/* Field checklist */}
          <div style={{ marginBottom: 20 }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: "#475569",
                          textTransform: "uppercase", letterSpacing: 0.8, marginBottom: 10 }}>
              Field-Level Audit
            </div>
            {Object.entries(detail.compliance.fields || {}).map(([key, f]) => (
              <div key={key} style={{
                display: "flex", alignItems: "center", gap: 12,
                padding: "10px 12px", marginBottom: 6, borderRadius: 8,
                background: f.present ? "rgba(16,185,129,0.05)" : "rgba(239,68,68,0.05)",
                border: `1px solid ${f.present ? "rgba(16,185,129,0.2)" : "rgba(239,68,68,0.2)"}`
              }}>
                <div style={{
                  width: 24, height: 24, borderRadius: 6, flexShrink: 0,
                  display: "flex", alignItems: "center", justifyContent: "center",
                  background: f.present ? "rgba(16,185,129,0.15)" : "rgba(239,68,68,0.15)",
                  color: f.present ? "#10b981" : "#ef4444",
                  fontSize: 12, fontWeight: 800
                }}>
                  {f.present ? "✓" : "✕"}
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, color: "#e2e8f0" }}>
                    {FIELD_META[key]?.label || f.label}
                  </div>
                  <div style={{ fontSize: 10, marginTop: 1,
                                color: f.present ? "#10b981" : "#ef4444" }}>
                    {f.present
                      ? `Detected${f.matched_keyword ? ` — "${f.matched_keyword}"` : ""}`
                      : "MISSING — Legal Violation"}
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Extracted values */}
          {Object.keys(detail.compliance.extracted_values || {}).length > 0 && (
            <div style={{ marginBottom: 20 }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: "#475569",
                            textTransform: "uppercase", letterSpacing: 0.8, marginBottom: 10 }}>
                Extracted Values
              </div>
              {Object.entries(detail.compliance.extracted_values).map(([k, v]) => (
                <div key={k} style={{
                  display: "flex", justifyContent: "space-between",
                  padding: "7px 12px", background: "#0f172a",
                  borderRadius: 7, marginBottom: 5
                }}>
                  <span style={{ fontSize: 11, color: "#64748b" }}>{k.replace(/_/g, " ")}</span>
                  <span style={{ fontSize: 11, color: "#93c5fd",
                                 fontFamily: "'IBM Plex Mono', monospace" }}>{v}</span>
                </div>
              ))}
            </div>
          )}

          {/* URL */}
          <div style={{ padding: "12px 14px", background: "#0f172a", borderRadius: 8,
                        border: "1px solid #0f172a" }}>
            <div style={{ fontSize: 10, color: "#334155", marginBottom: 4 }}>Source URL</div>
            <a href={detail.url} target="_blank" rel="noreferrer"
              style={{ fontSize: 11, color: "#3b82f6", wordBreak: "break-all", lineHeight: 1.5 }}>
              {detail.url}
            </a>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Product Card ──────────────────────────────────────────────────────────────
function ProductCard({ product: p, selected, onClick }) {
  const c = p.compliance;
  const sc = scoreColor(c.compliance_score);
  const sm = STATUS_MAP[c.overall_status] || STATUS_MAP.non_compliant;

  return (
    <div onClick={onClick} className="pcard"
      style={{
        background: selected ? "rgba(29,78,216,0.08)" : "#070f1f",
        border: `1px solid ${selected ? "rgba(29,78,216,0.35)" : "#0f172a"}`,
        borderRadius: 12, padding: "14px 16px", cursor: "pointer",
        transition: "all 0.15s"
      }}>
      <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
        <ScoreRing score={c.compliance_score} size={52} />
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#e2e8f0", lineHeight: 1.4,
                        overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {p.title}
          </div>
          <div style={{ display: "flex", gap: 5, flexWrap: "wrap", marginTop: 6 }}>
            <span style={{ fontSize: 9, padding: "1px 7px", borderRadius: 10,
                           background: "#0f172a", color: "#475569", border: "1px solid #1e293b" }}>
              {p.platform}
            </span>
            <span style={{
              fontSize: 9, padding: "1px 7px", borderRadius: 10, fontWeight: 700,
              background: sm.bg, color: sm.color, border: `1px solid ${sm.border}`
            }}>
              {sm.label}
            </span>
            {c.violations_count > 0 && (
              <span style={{ fontSize: 9, padding: "1px 7px", borderRadius: 10,
                             background: "rgba(239,68,68,0.1)", color: "#ef4444" }}>
                {c.violations_count} violation{c.violations_count > 1 ? "s" : ""}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Field dot matrix */}
      <div style={{ display: "flex", gap: 4, alignItems: "center", marginTop: 12,
                    paddingTop: 10, borderTop: "1px solid #0f172a" }}>
        {Object.entries(c.fields || {}).map(([key, f]) => (
          <div key={key} title={`${FIELD_META[key]?.short}: ${f.present ? "✓" : "MISSING"}`}
            style={{
              width: 20, height: 20, borderRadius: 5,
              background: f.present ? "rgba(16,185,129,0.15)" : "rgba(239,68,68,0.15)",
              border: `1px solid ${f.present ? "rgba(16,185,129,0.35)" : "rgba(239,68,68,0.35)"}`,
              display: "flex", alignItems: "center", justifyContent: "center",
              fontSize: 9, color: f.present ? "#10b981" : "#ef4444"
            }}>
            {f.present ? "✓" : "✕"}
          </div>
        ))}
        <span style={{ fontSize: 10, color: "#334155", marginLeft: 4 }}>
          {c.compliant_fields}/{c.total_fields}
        </span>
        {p.ocr_extracted && (
          <span style={{ fontSize: 9, color: "#3b82f6", marginLeft: "auto" }}>OCR</span>
        )}
      </div>
    </div>
  );
}
