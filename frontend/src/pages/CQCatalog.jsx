import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Editor from "@monaco-editor/react";
import { AlertCircle, Copy, CheckCircle2, Database, Search } from "lucide-react";
import "./CQCatalog.css";

const API_URL = import.meta.env.VITE_API_URL || "";

function CQCatalog() {
  const [cqs, setCqs] = useState([]);
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [activeId, setActiveId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [tab, setTab] = useState("sparql");
  const [copied, setCopied] = useState("");
  const [filter, setFilter] = useState("");

  useEffect(() => {
    let cancelled = false;
    fetch(`${API_URL}/api/cq`)
      .then((response) => {
        if (!response.ok) throw new Error("Gagal memuat daftar CQ.");
        return response.json();
      })
      .then((payload) => {
        if (!cancelled) setCqs(payload);
      })
      .catch((requestError) => {
        if (!cancelled) setError(requestError.message || "Tidak dapat terhubung ke API.");
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const openCq = async (cq) => {
    if (!cq || cq.status !== "active") return;
    setActiveId(cq.cq_id);
    setDetail(null);
    setDetailLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/api/cq/${cq.cq_id}`);
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Gagal memuat CQ.");
      setDetail(payload);
    } catch (requestError) {
      setError(requestError.message || "Tidak dapat terhubung ke API.");
      setActiveId(null);
    } finally {
      setDetailLoading(false);
    }
  };

  const copyQuery = (text, key) => {
    navigator.clipboard?.writeText(text || "");
    setCopied(key);
    setTimeout(() => setCopied(""), 1500);
  };

  const visible = cqs.filter((cq) => {
    const needle = filter.trim().toLowerCase();
    if (!needle) return true;
    return (
      cq.cq_id.toLowerCase().includes(needle) ||
      cq.canonical_question.toLowerCase().includes(needle)
    );
  });

  const current = tab === "sparql" ? detail?.sparql : detail?.cypher;

  return (
    <div className="cq-container">
      <div className="cq-header">
        <div>
          <p className="eyebrow">CATALOG / COMPETENCY QUESTIONS</p>
          <h1>CQ Catalog</h1>
          <p className="cq-intro">
            Daftar 15 Competency Question beserta query SPARQL dan Cypher-nya.
            Pilih salah satu untuk melihat dan menyalin query.
          </p>
        </div>
        <div className="cq-search">
          <Search className="icon-small" />
          <input
            type="text"
            placeholder="Cari CQ atau pertanyaan…"
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
          />
        </div>
      </div>

      {error && (
        <div className="error-message">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      <div className="cq-layout">
        <aside className="cq-sidebar">
          {isLoading && <p className="cq-empty">Memuat…</p>}
          {!isLoading && visible.length === 0 && (
            <p className="cq-empty">Tidak ada CQ yang cocok.</p>
          )}
          <ul className="cq-list">
            {visible.map((cq) => {
              const inactive = cq.status !== "active";
              return (
                <li key={cq.cq_id}>
                  <button
                    className={`cq-item${activeId === cq.cq_id ? " active" : ""}${inactive ? " disabled" : ""}`}
                    onClick={() => openCq(cq)}
                    disabled={inactive}
                    title={inactive ? "Nonaktif: class/property belum ada di ontology" : cq.canonical_question}
                  >
                    <span className="cq-item-id">{cq.cq_id}</span>
                    <span className="cq-item-text">{cq.canonical_question}</span>
                    {inactive && <span className="cq-badge-inactive">inactive</span>}
                  </button>
                </li>
              );
            })}
          </ul>
        </aside>

        <section className="cq-detail">
          {!activeId && !detailLoading && (
            <div className="cq-placeholder">
              <Database size={28} />
              <p>Pilih salah satu CQ di kiri untuk melihat query-nya.</p>
            </div>
          )}
          {detailLoading && <div className="cq-placeholder"><p>Memuat query…</p></div>}

          {detail && (
            <>
              <div className="cq-detail-header">
                <span className="cq-detail-badge">{detail.cq_id}</span>
                <h2>{detail.canonical_question}</h2>
              </div>

              <div className="cq-query-block">
                <div className="cq-query-tabs" role="tablist">
                  <button
                    role="tab"
                    aria-selected={tab === "sparql"}
                    className={`cq-tab${tab === "sparql" ? " active" : ""}`}
                    onClick={() => setTab("sparql")}
                  >
                    SPARQL
                    <span className="cq-tab-source">Fuseki</span>
                  </button>
                  <button
                    role="tab"
                    aria-selected={tab === "cypher"}
                    className={`cq-tab${tab === "cypher" ? " active" : ""}`}
                    onClick={() => setTab("cypher")}
                  >
                    Cypher
                    <span className="cq-tab-source">Neo4j</span>
                  </button>
                  <button className="cq-copy" onClick={() => copyQuery(current, tab)}>
                    {copied === tab ? (
                      <>
                        <CheckCircle2 size={16} /> Tersalin
                      </>
                    ) : (
                      <>
                        <Copy size={16} /> Copy query
                      </>
                    )}
                  </button>
                </div>
                <Editor
                  height="320px"
                  language={tab === "sparql" ? "sql" : "plaintext"}
                  theme="vs-dark"
                  value={current || ""}
                  options={{
                    readOnly: true,
                    minimap: { enabled: false },
                    fontSize: 13,
                    padding: { top: 14 },
                    scrollBeyondLastLine: false,
                    wordWrap: "on",
                  }}
                />
              </div>

              {detail.result_columns?.length > 0 && (
                <div className="cq-columns">
                  <p className="cq-columns-title">Kolom hasil</p>
                  <div className="cq-columns-list">
                    {detail.result_columns.map((column) => (
                      <span
                        key={column.name}
                        className={`cq-column${column.filterable ? " filterable" : ""}`}
                        title={column.filterable ? "Bisa difilter" : "Tidak bisa difilter"}
                      >
                        {column.name}
                        <span className="cq-column-type">{column.type}</span>
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <Link
                to="/ask"
                className="cq-ask-link"
              >
                Tanya pakai bahasa alami →
              </Link>
            </>
          )}
        </section>
      </div>
    </div>
  );
}

export default CQCatalog;