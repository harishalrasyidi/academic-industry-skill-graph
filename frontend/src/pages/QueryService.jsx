import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import Editor from "@monaco-editor/react";
import { AlertCircle, CheckCircle2, Copy, Info, Play, RotateCcw } from "lucide-react";
import "./QueryService.css";

const API_URL = import.meta.env.VITE_API_URL || "";
const EXAMPLE_QUERY = `PREFIX schema: <https://schema.org/>
PREFIX ex: <http://example.org/lod/>

SELECT ?person ?name ?role
WHERE {
  ?person a schema:Person ;
          schema:name ?name ;
          schema:jobTitle ?role .
}
ORDER BY ?name`;

function QueryService({ defaultMode = "nl" }) {
  const [query, setQuery] = useState(EXAMPLE_QUERY);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [mode, setMode] = useState(defaultMode);
  const [nlQuery, setNlQuery] = useState("");
  const [nlOutput, setNlOutput] = useState("sparql");
  const [nlInfo, setNlInfo] = useState(null);
  const [cqQuestions, setCqQuestions] = useState({});
  const [copied, setCopied] = useState("");
  const [executedLang, setExecutedLang] = useState("");
  const [showFullUris, setShowFullUris] = useState(false);
  const [termKinds, setTermKinds] = useState({});
  const [columnWidths, setColumnWidths] = useState({});
  const resizeRef = useRef(null);

  const toBindings = (columns, records) => ({
    head: { vars: columns },
    results: {
      bindings: records.map((record) =>
        Object.fromEntries(
          columns.map((column) => {
            const value = record[column];
            if (value === null || value === undefined)
              return [column, { type: "literal", value: "" }];
            const text = String(value);
            return [
              column,
              { type: text.startsWith("http") ? "uri" : "literal", value: text },
            ];
          }),
        ),
      ),
    },
  });

  const runAsk = async ({ text, cqId }) => {
    if (!text.trim() && !cqId) return;
    setIsLoading(true);
    setError("");
    setResult(null);
    setNlInfo(null);
    setCopied("");
    const requested = nlOutput;
    try {
      const response = await fetch(`${API_URL}/api/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: text, output: requested, cq_id: cqId }),
      });
      const payload = await response.json();
      if (!response.ok)
        throw new Error(payload.detail || "Pertanyaan gagal diproses.");
      setNlInfo(payload);
      setExecutedLang(payload.executed ? requested : "");
      if (payload.executed && payload.rows?.length) {
        setResult(toBindings(payload.columns || [], payload.rows));
      }
    } catch (requestError) {
      setError(requestError.message || "Tidak dapat terhubung ke API.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleAsk = () => runAsk({ text: nlQuery });

  const handlePickCq = (cqId) => {
    setNlQuery("");
    runAsk({ text: "", cqId });
  };

  const handleExecute = async () => {
    if (!query.trim()) return;
    setIsLoading(true);
    setError("");
    setResult(null);
    try {
      const response = await fetch(`${API_URL}/api/query`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query }),
      });
      const payload = await response.json();
      if (!response.ok)
        throw new Error(payload.detail || "Query gagal dijalankan.");
      setResult(payload);
    } catch (requestError) {
      setError(requestError.message || "Tidak dapat terhubung ke API.");
    } finally {
      setIsLoading(false);
    }
  };

  const rows = result?.results?.bindings || [];
  const variables = result?.head?.vars || [];
  const executeRef = useRef(handleExecute);

  useEffect(() => {
    const resultRows = result?.results?.bindings || [];
    const resultVariables = result?.head?.vars || [];
    const uriValues = [
      ...new Set(
        resultRows.flatMap((row) =>
          resultVariables
            .map((variable) => row[variable])
            .filter((binding) => binding?.type === "uri")
            .map((binding) => binding.value),
        ),
      ),
    ];
    if (!uriValues.length) return undefined;
    let cancelled = false;
    Promise.all(
      uriValues.map(async (uri) => {
        try {
          const response = await fetch(
            `${API_URL}/api/term-info?uri=${encodeURIComponent(uri)}`,
          );
          if (!response.ok) return [uri, null];
          const info = await response.json();
          return [uri, info.kind];
        } catch {
          return [uri, null];
        }
      }),
    ).then((entries) => {
      if (!cancelled)
        setTermKinds((current) => ({
          ...current,
          ...Object.fromEntries(entries.filter(([, kind]) => kind)),
        }));
    });
    return () => {
      cancelled = true;
    };
  }, [result]);

  const renderBinding = (variable, binding) => {
    if (!binding?.value) return "";
    const { type, value } = binding;
    if (type !== "uri") return value;
    if (value.includes("wikidata.org/entity/")) {
      const wikidataId = value.split("/").pop();
      return (
        <a
          href={`https://www.wikidata.org/wiki/${wikidataId}`}
          target="_blank"
          rel="noreferrer"
        >
          {showFullUris ? value : wikidataId}
        </a>
      );
    }
    const target =
      termKinds[value] ||
      (/predicate|property/i.test(variable) ? "property" : "entity");
    const shortValue = value.split(/[/#]/).pop() || value;
    return (
      <Link to={`/${target}/${encodeURIComponent(value)}`}>
        {showFullUris ? value : shortValue}
      </Link>
    );
  };

  const startResize = (event, columnKey) => {
    event.preventDefault();
    const header = event.currentTarget.parentElement;
    resizeRef.current = {
      columnKey,
      startX: event.clientX,
      startWidth:
        columnWidths[columnKey] || header.getBoundingClientRect().width,
    };
  };

  useEffect(() => {
    executeRef.current = handleExecute;
  });

  useEffect(() => {
    fetch(`${API_URL}/api/cq`)
      .then((res) => (res.ok ? res.json() : []))
      .then((list) => {
        const map = {};
        list.forEach((item) => { map[item.cq_id] = item.canonical_question; });
        setCqQuestions(map);
      })
      .catch(() => setCqQuestions({}));
  }, []);

  useEffect(() => {
    const handleShortcut = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        event.preventDefault();
        executeRef.current();
      }
    };
    window.addEventListener("keydown", handleShortcut);
    return () => window.removeEventListener("keydown", handleShortcut);
  }, []);

  useEffect(() => {
    const handlePointerMove = (event) => {
      if (!resizeRef.current) return;
      const { columnKey, startX, startWidth } = resizeRef.current;
      const nextWidth = Math.max(100, startWidth + event.clientX - startX);
      setColumnWidths((currentWidths) => ({
        ...currentWidths,
        [columnKey]: nextWidth,
      }));
    };
    const stopResize = () => {
      resizeRef.current = null;
    };
    document.addEventListener("pointermove", handlePointerMove);
    document.addEventListener("pointerup", stopResize);
    return () => {
      document.removeEventListener("pointermove", handlePointerMove);
      document.removeEventListener("pointerup", stopResize);
    };
  }, []);

  return (
    <div className="query-container">
      <div className="query-header">
        <div>
          <p className="eyebrow">LOCAL DATASET / SPARQL</p>
          <h1>Query service</h1>
          {/* <p className="query-intro">Write a query, send it through FastAPI, and inspect the graph response.</p> */}
        </div>
        <div className="mode-switch">
          <button
            className={mode === "sparql" ? "mode-btn active" : "mode-btn"}
            onClick={() => setMode("sparql")}
          >
            SPARQL
          </button>
          <button
            className={mode === "nl" ? "mode-btn active" : "mode-btn"}
            onClick={() => setMode("nl")}
          >
            Natural language
          </button>
        </div>
        {mode === "sparql" && (
          <button
            className="secondary-button"
            onClick={() => setQuery(EXAMPLE_QUERY)}
            title="Restore example query"
          >
            <RotateCcw size={16} /> Reset example
          </button>
        )}
      </div>

      {mode === "nl" ? (
        <div className="editor-section">
          <textarea
            className="nl-input"
            placeholder="Tanya pakai bahasa alami, mis. 'mapping PEO ke PLO' atau 'domain tiap CLO apa'"
            value={nlQuery}
            onChange={(event) => setNlQuery(event.target.value)}
            rows={3}
          />
          <div className="action-bar">
            <button
              className="btn-execute"
              onClick={handleAsk}
              disabled={isLoading || !nlQuery.trim()}
            >
              <Play className="icon-small" /> {isLoading ? "Thinking..." : "Ask"}
            </button>
          </div>
          {nlInfo && (
            <div className="nl-info">
              {nlInfo.cq_id ? (
                <>
                  <div className="nl-cq-title">
                    <span className="nl-cq-badge">{nlInfo.cq_id}</span>
                    <span className="nl-cq-question">
                      {nlInfo.canonical_question}
                    </span>
                  </div>

                  <div className="nl-query-block">
                    <div className="nl-query-tabs" role="tablist">
                      <button
                        role="tab"
                        aria-selected={nlOutput === "sparql"}
                        className={`nl-tab${nlOutput === "sparql" ? " active" : ""}`}
                        onClick={() => setNlOutput("sparql")}
                      >
                        SPARQL
                        <span className="nl-tab-source">Fuseki</span>
                      </button>
                      <button
                        role="tab"
                        aria-selected={nlOutput === "cypher"}
                        className={`nl-tab${nlOutput === "cypher" ? " active" : ""}`}
                        onClick={() => setNlOutput("cypher")}
                      >
                        Cypher
                        <span className="nl-tab-source">Neo4j</span>
                      </button>
                      <button
                        className="nl-copy"
                        onClick={() => {
                          navigator.clipboard?.writeText(
                            (nlOutput === "sparql" ? nlInfo.sparql : nlInfo.cypher) || "",
                          );
                          setCopied(nlOutput);
                          setTimeout(() => setCopied(""), 1500);
                        }}
                      >
                        {copied === nlOutput ? (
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
                    <pre className="nl-query-code">
                      {nlOutput === "sparql" ? nlInfo.sparql : nlInfo.cypher}
                    </pre>
                  </div>

                  <span
                    className={
                      nlInfo.executed && nlOutput === executedLang
                        ? "row-count"
                        : "nl-note"
                    }
                  >
                    {nlInfo.executed && nlOutput === executedLang ? (
                      <>
                        <CheckCircle2 size={15} /> {nlInfo.message}
                      </>
                    ) : (
                      <>
                        <Info size={15} />{" "}
                        {nlOutput === executedLang
                          ? nlInfo.message
                          : `Query ${nlOutput === "sparql" ? "SPARQL" : "Cypher"} siap disalin dan dijalankan di ${nlOutput === "sparql" ? "Fuseki" : "Neo4j Browser"}.`}
                      </>
                    )}
                  </span>
                </>
              ) : (
                <span className="nl-suggest">
                  <AlertCircle size={15} /> Pilih CQ yang paling sesuai:
                  {nlInfo.top3?.length > 0 && (
                    <div className="nl-chip-list">
                      {nlInfo.top3.map((id) => (
                        <button
                          key={id}
                          className="nl-chip-card"
                          onClick={() => handlePickCq(id)}
                          disabled={isLoading}
                        >
                          <span className="nl-chip-id">{id}</span>
                          <span className="nl-chip-desc">{cqQuestions[id] || "Lihat query CQ ini"}</span>
                        </button>
                      ))}
                    </div>
                  )}
                </span>
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="editor-section">
          <div className="editor-wrapper">
            <Editor
              height="310px"
              language="sql"
              theme="vs-dark"
              value={query}
              onChange={(value) => setQuery(value || "")}
              options={{
                minimap: { enabled: false },
                fontSize: 14,
                padding: { top: 18 },
              }}
            />
          </div>
          <div className="action-bar">
            <button
              className="btn-execute"
              onClick={handleExecute}
              disabled={isLoading || !query.trim()}
            >
              <Play className="icon-small" />{" "}
              {isLoading ? "Running..." : "Run query"}
            </button>
          </div>
        </div>
      )}

      {(mode === "sparql" || nlInfo?.executed || error) && (
      <div className="results-section">
        <div className="results-heading">
          <div>
            <p className="eyebrow">RESPONSE</p>
            <h2>Results</h2>
          </div>
          <div className="results-controls">
            {result && (
              <span className="row-count">
                <CheckCircle2 size={15} /> {rows.length} rows
              </span>
            )}
            <label className="uri-toggle">
              <input
                type="checkbox"
                checked={showFullUris}
                onChange={(event) => setShowFullUris(event.target.checked)}
              />{" "}
              Full URI
            </label>
          </div>
        </div>
        {error && (
          <div className="error-message">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}
        {!result && !error && (
          <div className="results-placeholder">
            <p>Run a query to see bindings returned by Fuseki.</p>
          </div>
        )}
        {result && rows.length === 0 && (
          <div className="results-placeholder">
            <p>The query returned no results.</p>
          </div>
        )}
        {result && rows.length > 0 && (
          <div className="table-wrap">
            <table>
              <colgroup>
                {variables.map((variable) => (
                  <col
                    key={variable}
                    style={
                      columnWidths[variable]
                        ? { width: `${columnWidths[variable]}px` }
                        : undefined
                    }
                  />
                ))}
                <col
                  style={
                    columnWidths.actions
                      ? { width: `${columnWidths.actions}px` }
                      : undefined
                  }
                />
              </colgroup>
              <thead>
                <tr>
                  {variables.map((variable) => (
                    <th
                      key={variable}
                      style={
                        columnWidths[variable]
                          ? { width: `${columnWidths[variable]}px` }
                          : undefined
                      }
                    >
                      ?{variable}
                      <span
                        className="column-resizer"
                        onPointerDown={(event) => startResize(event, variable)}
                        aria-hidden="true"
                      />
                    </th>
                  ))}
                  <th
                    style={
                      columnWidths.actions
                        ? { width: `${columnWidths.actions}px` }
                        : undefined
                    }
                  >
                    Actions
                    <span
                      className="column-resizer"
                      onPointerDown={(event) => startResize(event, "actions")}
                      aria-hidden="true"
                    />
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row, rowIndex) => (
                  <tr key={rowIndex}>
                    {variables.map((variable) => {
                      const binding = row[variable];
                      return (
                        <td key={variable} title={binding?.value || ""}>
                          {renderBinding(variable, binding)}
                        </td>
                      );
                    })}
                    <td>
                      <button
                        className="copy-button"
                        title="Copy row"
                        onClick={() =>
                          navigator.clipboard?.writeText(JSON.stringify(row))
                        }
                      >
                        <Copy size={15} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      )}
    </div>
  );
}

export default QueryService;
