
import { useCallback, useEffect, useState } from "react";

function getErrorMessage(body, status) {
  return body?.detail || body?.message || `Request failed (${status})`;
}

async function readResponse(response) {
  const text = await response.text();
  let body = {};

  try {
    body = text ? JSON.parse(text) : {};
  } catch {
    throw new Error("Invalid server response. Please try again.");
  }

  if (!response.ok) {
    throw new Error(body?.detail || `Request failed (${response.status})`);
  }

  return body;
}

function formatFileSize(size) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

function App() {
  const [documents, setDocuments] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [sortOrder, setSortOrder] = useState("newest");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [documentType, setDocumentType] = useState(null);
  const [extractedText, setExtractedText] = useState("");
  const [textDocumentName, setTextDocumentName] = useState("");
  const [verificationSummary, setVerificationSummary] = useState(null);
  const [visualAnalysis, setVisualAnalysis] = useState(null);
  const [textComparison, setTextComparison] = useState(null);
  const [importantFieldAnalysis, setImportantFieldAnalysis] = useState(null);
  const [qualityAnalysis, setQualityAnalysis] = useState(null);
  const [expiryAnalysis, setExpiryAnalysis] = useState(null);
  const [qrAnalysis, setQrAnalysis] = useState(null);
  const [riskAnalysis, setRiskAnalysis] = useState(null);
  const [personName, setPersonName] = useState(null);
  const [nameMatchAnalysis, setNameMatchAnalysis] = useState(null);
  const [activePage, setActivePage] = useState("overview");
  const [activeRole, setActiveRole] = useState(null);
  const [accessToken, setAccessToken] = useState(localStorage.getItem("verity_token") || "");
  const [loginData, setLoginData] = useState({ email: "", password: "" });
  const [authMode, setAuthMode] = useState("login");
  const [previewDocument, setPreviewDocument] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewZoom, setPreviewZoom] = useState(1);
  const [tamperAnalysis, setTamperAnalysis] = useState(null);
  const [mutationAnalysis, setMutationAnalysis] = useState(null);
  const [ocrConfidence, setOcrConfidence] = useState(null);
  const [registerData, setRegisterData] = useState({
    username: "",
    email: "",
    password: "",
  });

  const loadDocuments = useCallback(async () => {
  if (!accessToken) {
    setDocuments([]);
    setLoading(false);
    return;
  }

  setError("");

  try {
    const response = await fetch("/documents", {
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    });

    setDocuments(await readResponse(response));
  } catch (requestError) {
    setError(requestError.message);
  } finally {
    setLoading(false);
  }
}, [accessToken]);

 useEffect(() => {
  loadDocuments();
}, [loadDocuments]);
useEffect(() => {
  return () => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
  };
}, [previewUrl]);
useEffect(() => {
  if (!accessToken) {
    setActiveRole(null);
    return;
  }

  let cancelled = false;

  async function verifySession() {
    try {
      const response = await fetch("/auth/me", {
        headers: {
          Authorization: `Bearer ${accessToken}`,
        },
      });

      const user = await readResponse(response);

      if (!cancelled) {
        setActiveRole(user.role);
      }
    } catch (error) {
      if (!cancelled) {
        localStorage.removeItem("verity_token");
        setAccessToken("");
        setActiveRole(null);
        setDocuments([]);
        setError("Session expired. Please sign in again.");
      }
    }
  }

  verifySession();

  return () => {
    cancelled = true;
  };
}, [accessToken]);

  const totalDocuments = documents.length;

  const verifiedDocuments = documents.filter(
    (doc) =>
      (doc.verification_status || "").toLowerCase() === "verified"
  ).length;

  const reviewQueueDocuments = documents.filter((doc) =>
    ["needs review", "verification pending"].includes(
      (doc.verification_status || "").toLowerCase()
    )
  );
  const reviewDocuments = reviewQueueDocuments.length;

  const analyzedDocuments = documents.filter(
    (doc) =>
      doc.verification_status &&
      doc.verification_status.toLowerCase() !== "not analyzed"
  ).length;

  const documentTypes = documents.reduce((counts, doc) => {
    const type = (doc.file_type || "Unknown")
      .replace(".", "")
      .toUpperCase();

    counts[type] = (counts[type] || 0) + 1;
    return counts;
  }, {});
  const filteredDocuments = documents
  .filter((doc) => {
    const matchesSearch = (doc.filename || "")
      .toLowerCase()
      .includes(searchQuery.toLowerCase());

    const fileType = (doc.file_type || "")
      .replace(".", "")
      .toUpperCase();

    const matchesType =
      typeFilter === "all" || fileType === typeFilter;

    const verification = (
      doc.verification_status || "not analyzed"
    ).toLowerCase();

    const matchesStatus =
      statusFilter === "all" ||
      (statusFilter === "verified" && verification === "verified") ||
      (statusFilter === "review" &&
        ["needs review", "verification pending"].includes(verification)) ||
      (statusFilter === "pending" &&
        ["not analyzed", "pending"].includes(verification));

    return matchesSearch && matchesType && matchesStatus;
  })
  .sort((a, b) => {
    const dateA = new Date(a.upload_date).getTime() || 0;
    const dateB = new Date(b.upload_date).getTime() || 0;

    return sortOrder === "newest"
      ? dateB - dateA
      : dateA - dateB;
  });


  async function handleUpload(event) {
    event.preventDefault();

    if (!selectedFile) return;

    const form = event.currentTarget;

    setBusy(true);
    setError("");
    setNotice("");

    setQualityAnalysis(null);
    setExpiryAnalysis(null);
    setRiskAnalysis(null);
    setExtractedText("");
    setTextDocumentName("");
    setNameMatchAnalysis(null);
    setDocumentType(null);
    setVerificationSummary(null);
    setQrAnalysis(null);
    setVisualAnalysis(null);
    setTextComparison(null);
    setOcrConfidence(null);
    setImportantFieldAnalysis(null);
    setTamperAnalysis(null);
    setMutationAnalysis(null);

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);

      const response = await fetch("/documents/upload", {
        method: "POST",
        headers: {
          Authorization: `Bearer ${accessToken}`,
        },
        body: formData,
});

      const result = await readResponse(response);

      setNotice(result.message);

      setQualityAnalysis(result.quality_analysis);
      setExpiryAnalysis(result.expiry_analysis);
      setQrAnalysis(result.qr_analysis);
      setRiskAnalysis(result.risk_analysis);
      setPersonName(result.person_name);
      setDocumentType(result.document_type);
      setVerificationSummary(result.verification_summary);
      setVisualAnalysis(result.visual_analysis);
      setTextComparison(result.text_comparison || null);
      setOcrConfidence(result.ocr_confidence || null);
      setImportantFieldAnalysis(
        result.important_field_analysis || null
      );
      setNameMatchAnalysis(result.name_match_analysis);
      setTextDocumentName(selectedFile.name);
      setTamperAnalysis(result.tamper_analysis || null);
      setMutationAnalysis(result.mutation_analysis || null);
      setExtractedText(
        result.extracted_text || "No text could be extracted."
      );

      setSelectedFile(null);
      form.reset();

      await loadDocuments();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

async function handleViewText(documentId, filename) {
  setError("");
  setExtractedText("");
  setTextDocumentName(filename);
  setQrAnalysis(null);
  setTamperAnalysis(null);
  setMutationAnalysis(null);
  setVerificationSummary(null);
  setVisualAnalysis(null);
  setTextComparison(null);
  setImportantFieldAnalysis(null);
  setRiskAnalysis(null);
  setOcrConfidence(null);
  setQualityAnalysis(null);
  setExpiryAnalysis(null);
  setNameMatchAnalysis(null);
  setPersonName(null);
  setDocumentType(null);

  try {
    const response = await fetch(`/documents/${documentId}`, {
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    });
    const result = await readResponse(response);

    setExtractedText(
      result.extracted_text || "No text could be extracted."
    );
    setTamperAnalysis(
      result.tamper_analysis
        ? (typeof result.tamper_analysis === "string"
            ? JSON.parse(result.tamper_analysis)
            : result.tamper_analysis)
        : null
    );

    const qrCodes = result.qr_code_data
      ? JSON.parse(result.qr_code_data)
      : [];

    setQrAnalysis({
      status: result.qr_verification_status || "QR Code Not Found",
      count: qrCodes.length,
      pages: [...new Set(
        qrCodes.map((qr) => qr.page).filter(Boolean)
      )].sort((a, b) => a - b),
    });
  } catch (requestError) {
    setError(requestError.message);
  }
}
  async function handlePreview(doc) {
  setError("");
  setPreviewLoading(true);

  try {
    const response = await fetch(
      `/documents/${doc.id}/preview`,
      {
        headers: {
          Authorization: `Bearer ${accessToken}`,
        },
      }
    );

    if (!response.ok) {
      let message = `Preview failed (${response.status})`;

      try {
        const body = await response.json();
        message = body.detail || message;
      } catch {
        // Keep the default error message.
      }

      throw new Error(message);
    }

    const blob = await response.blob();
    const fileType = (
      response.headers.get("content-type") ||
      ""
    ).split(";")[0].toLowerCase();

    if (
      !["application/pdf", "image/jpeg", "image/png"].includes(fileType)
    ) {
      throw new Error("This document format cannot be previewed.");
    }

    const objectUrl = URL.createObjectURL(blob);

    setPreviewUrl(objectUrl);
    setPreviewDocument({
      name: doc.filename,
      type: fileType,
    });
    setPreviewZoom(1);
  } catch (requestError) {
    setError(requestError.message);
  } finally {
    setPreviewLoading(false);
  }
}

function closePreview() {
  setPreviewDocument(null);
  setPreviewUrl("");
  setPreviewZoom(1);
}

  async function handleViewQuality(documentId) {
    setError("");

    try {
      const response = await fetch(`/documents/${documentId}`, {
        headers: {
          Authorization: `Bearer ${accessToken}`,
        },
      });
      const result = await readResponse(response);

      if (!result.quality) {
        setQualityAnalysis(null);
        setError("Quality analysis is not available for this document.");
        return;
      }

      setQualityAnalysis({
        quality: result.quality,
        blur_score: result.blur_score,
        brightness: result.brightness,
        issues: result.quality_issues
          ? JSON.parse(result.quality_issues)
          : [],
      });
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function handleReviewDecision(documentId, decision) {
    setBusy(true);
    setError("");
    setNotice("");

    try {
      const response = await fetch(`/documents/${documentId}/review`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${accessToken}`,
        },
        body: JSON.stringify({ verification_status: decision }),
      });
      const result = await readResponse(response);
      setNotice(result.message || "Review decision saved.");
      await loadDocuments();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(documentId) {
    if (!window.confirm("Delete this document and its stored file?")) {
      return;
    }

    setBusy(true);
    setError("");
    setNotice("");

    try {
      const response = await fetch(`/documents/${documentId}`, {
        method: "DELETE",
        headers: {
          Authorization: `Bearer ${accessToken}`,
        },
      });

      const result = await readResponse(response);

      setNotice(result.message);
      await loadDocuments();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

async function handleRegister(event) {
  event.preventDefault();
  setError("");

  if (registerData.password.length < 8) {
    setError("Password must be at least 8 characters.");
    return;
  }

  try {
    const response = await fetch("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(registerData),
    });

    await readResponse(response);
    setLoginData({
      email: registerData.email,
      password: "",
    });
    setRegisterData({ username: "", email: "", password: "" });
    setAuthMode("login");
    setNotice("Account created successfully. Please sign in.");
  } catch (err) {
    setError(err.message);
  }
}
async function handleLogin(event) {
  event.preventDefault();
  setError("");

  try {
    const response = await fetch("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(loginData),
    });

    const result = await readResponse(response);
    localStorage.setItem("verity_token", result.access_token);
    setAccessToken(result.access_token);
    setActiveRole(result.role);
  } catch (err) {
    setError(err.message);
  }
}


if (!accessToken) {
  return (
    <main className="login-shell">
      <section className="login-layout">
        <div className="login-showcase">
          <div className="login-brand">
            <div className="login-logo">V</div>
            <div>
              <strong>VERITY</strong>
              <span>DOCUMENT INTELLIGENCE</span>
            </div>
          </div>

          <div className="showcase-content">
            <span className="showcase-tag">SMART DOCUMENT VERIFICATION</span>
            <h1>Trust every<br /><span>document.</span></h1>
            <p>
              Intelligent document analysis, authenticity indicators
              and secure document management — all in one workspace.
            </p>

            <div className="showcase-features">
              <div><span>01</span><div><b>AI-powered analysis</b><small>Smart classification and text extraction</small></div></div>
              <div><span>02</span><div><b>Risk intelligence</b><small>Expiry, quality and fraud indicators</small></div></div>
              <div><span>03</span><div><b>Secure workspace</b><small>Centralized document management</small></div></div>
            </div>
          </div>

          <div className="showcase-footer">
            <span>VERITY · DOCUMENT INTELLIGENCE PLATFORM</span>
            <span>BUILT FOR TRUST</span>
          </div>
          <div className="login-orb orb-one"></div>
          <div className="login-orb orb-two"></div>
        </div>

        <div className="login-right">
          <div className="login-topline">
            <span>{authMode === "login" ? "WELCOME BACK" : "JOIN VERITY"}</span>
            <span className="secure-label">● SECURE ACCESS</span>
          </div>

          <div className="login-form-wrap">
            <div className="login-symbol">✦</div>

            <h2>
              {authMode === "login" ? "Sign in to VERITY" : "Create your account"}
            </h2>

            <p className="login-description">
              {authMode === "login"
                ? "Access your document verification workspace."
                : "Register to create your personal verification workspace."}
            </p>

            {authMode === "login" ? (
              <form onSubmit={handleLogin}>
                <label>Email</label>
                <input
                  type="email"
                  placeholder="Enter your email"
                  value={loginData.email}
                  onChange={(e) => setLoginData({ ...loginData, email: e.target.value })}
                  autoComplete="email"
                  required
                />

                <label>Password</label>
                <input
                  type="password"
                  placeholder="Enter your password"
                  value={loginData.password}
                  onChange={(e) => setLoginData({ ...loginData, password: e.target.value })}
                  autoComplete="current-password"
                  required
                />

                {error && <p className="login-error">{error}</p>}
                {notice && <p className="success-message">{notice}</p>}

                <button type="submit">Sign in to workspace <span>→</span></button>

                <p className="auth-switch">
                  New to VERITY?{" "}
                  <button type="button" onClick={() => {
                    setAuthMode("register");
                    setError("");
                    setNotice("");
                  }}>
                    Create an account
                  </button>
                </p>
              </form>
            ) : (
              <form onSubmit={handleRegister}>
                <label>Username</label>
                <input
                  type="text"
                  placeholder="Choose a username"
                  value={registerData.username}
                  onChange={(e) => setRegisterData({ ...registerData, username: e.target.value })}
                  minLength={3}
                  autoComplete="username"
                  required
                />

                <label>Email</label>
                <input
                  type="email"
                  placeholder="Enter your email"
                  value={registerData.email}
                  onChange={(e) => setRegisterData({ ...registerData, email: e.target.value })}
                  autoComplete="email"
                  required
                />

                <label>Password</label>
                <input
                  type="password"
                  placeholder="Create a password (minimum 8 characters)"
                  value={registerData.password}
                  onChange={(e) => setRegisterData({ ...registerData, password: e.target.value })}
                  minLength={8}
                  autoComplete="new-password"
                  required
                />

                {error && <p className="login-error">{error}</p>}

                <button type="submit">Create Account <span>→</span></button>

                <p className="auth-switch">
                  Already registered?{" "}
                  <button type="button" onClick={() => {
                    setAuthMode("login");
                    setError("");
                    setNotice("");
                  }}>
                    Sign in
                  </button>
                </p>
              </form>
            )}

            <div className="login-security">
              <span>▣</span>
              Your session is protected with secure authentication.
            </div>
          </div>

          <div className="login-copyright">
            © 2026 VERITY · Intelligent Document Verification
          </div>
        </div>
      </section>
    </main>
  );
}

return (
  <main className="page-shell">
    {/* Sidebar */}
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-logo">V</div>
        <div>
          <h2>VERITY</h2>
          <span>Document Intelligence</span>
        </div>
      </div>

      <p className="nav-label">WORKSPACE</p>

      <nav className="sidebar-nav">
        <button
          className={activePage === "overview" ? "nav-item active" : "nav-item"}
          onClick={() => setActivePage("overview")}
        >
          Overview
        </button>

        <button
          className={activePage === "documents" ? "nav-item active" : "nav-item"}
          onClick={() => setActivePage("documents")}
        >
          Documents
        </button>

        <button
          className={activePage === "verification" ? "nav-item active" : "nav-item"}
          onClick={() => setActivePage("verification")}
        >
          Verification
        </button>

        <button
          className={activePage === "analytics" ? "nav-item active" : "nav-item"}
          onClick={() => setActivePage("analytics")}
        >
          Analytics
        </button>

        <button
          className={activePage === "review" ? "nav-item active" : "nav-item"}
          onClick={() => setActivePage("review")}
        >
          Review Queue
        </button>
      </nav>

      <div className="sidebar-footer">
        <span>DOCUMENT VERIFICATION SYSTEM</span>
        <p>Secure Workspace</p>
      </div>
    </aside>

    <div className="main-content">
      <header className="page-header">
        <div>
          <p className="eyebrow">DOCUMENT MANAGEMENT</p>
          <h1>Document Verification</h1>
          <p className="subtitle">
            Upload and manage documents for verification.
          </p>
        </div>

        <span className="system-status">
          <span className="status-dot" />
          React + FastAPI
        </span>
      </header>
      
      {activePage === "overview" && (
        <section className="overview-dashboard">
          <div className="dashboard-welcome">
            <div>
              <p className="eyebrow">WORKSPACE OVERVIEW</p>
              <h2>Welcome to VERITY</h2>
              <p>Monitor your document processing and verification activity.</p>
            </div>

            <button onClick={() => setActivePage("documents")}>
              + Add Document
            </button>
          </div>

          <div className="dashboard-grid">
            <button
              className="stat-card"
              onClick={() => setActivePage("documents")}
            >
              <span className="stat-label">Total Documents</span>
              <strong>{totalDocuments}</strong>
              <span className="stat-caption">Uploaded files</span>
            </button>

            <button
              className="stat-card"
              onClick={() => setActivePage("verification")}
            >
              <span className="stat-label">Verified Documents</span>
              <strong>{verifiedDocuments}</strong>
              <span className="stat-caption">Successfully verified</span>
            </button>

            <button
              className="stat-card"
              onClick={() => setActivePage("verification")}
            >
              <span className="stat-label">Analyzed Documents</span>
              <strong>{analyzedDocuments}</strong>
              <span className="stat-caption">Have a verification status</span>
            </button>
          </div>

          <section className="panel overview-panel">
            <div className="section-heading">
              <div>
                <h2>Document Types</h2>
                <p>Uploaded files grouped by format</p>
              </div>
            </div>

            {Object.keys(documentTypes).length === 0 ? (
              <p className="empty-state">No document data available yet.</p>
            ) : (
              <div className="type-list">
                {Object.entries(documentTypes).map(([type, count]) => (
                  <div className="type-row" key={type}>
                    <span>{type}</span>
                    <strong>{count}</strong>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="panel overview-panel">
            <div className="section-heading">
              <div>
                <h2>Uploaded Documents</h2>
                <p>A quick view of your document records</p>
              </div>

              <button onClick={() => setActivePage("documents")}>
                View All
              </button>
            </div>

            {documents.length === 0 ? (
              <p className="empty-state">
                No documents uploaded yet. Start by adding a document.
              </p>
            ) : (
              <div className="overview-document-list">
                {documents.slice(0, 5).map((doc) => (
                  <div className="overview-document-row" key={doc.id}>
                    <div>
                      <strong>{doc.filename}</strong>
                      <span>{doc.file_type.replace(".", "").toUpperCase()}</span>
                    </div>

                    <span className="status-badge">
                      {doc.verification_status || "Not analyzed"}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </section>
      )}
      {activePage === "documents" && (
        <>
      <section className="panel upload-panel" aria-labelledby="upload-title">
        <div>
          <h2 id="upload-title">Add a document</h2>
          <p>PDF, JPG or PNG · Maximum file size 10 MB</p>
        </div>

        <form className="upload-form" onSubmit={handleUpload}>
          <label className="file-picker">
            <span>
              {selectedFile ? selectedFile.name : "Choose a file"}
            </span>

            <input
              type="file"
              accept=".pdf,.jpg,.jpeg,.png"
              onChange={(event) =>
                setSelectedFile(event.target.files?.[0] || null)
              }
            />
          </label>

          <button type="submit" disabled={!selectedFile || busy}>
            {busy ? "Working..." : "Upload document"}
          </button>
        </form>
      </section>

      {error && (
        <p className="message error-message" role="alert">
          {error}
        </p>
      )}

      {notice && (
        <p className="message success-message" role="status">
          {notice}
        </p>
      )}

      {qualityAnalysis && (
        <section className="panel documents-panel">
          <div className="section-heading">
            <div>
              <h2>Document Quality Analysis</h2>
              <p>Quality assessment based on blur and brightness</p>
            </div>

            <span className="status-badge">
              {qualityAnalysis.quality}
            </span>
          </div>

          <div className="quality-details">
            <p>
              <strong>Blur Score:</strong>{" "}
              {Number(qualityAnalysis.blur_score).toFixed(2)}
            </p>

            <p>
              <strong>Brightness:</strong>{" "}
              {Number(qualityAnalysis.brightness).toFixed(2)}
            </p>

            <div>
              <strong>Detected Issues:</strong>

              {qualityAnalysis.issues.length === 0 ? (
                <p>No quality issues detected.</p>
              ) : (
                <ul>
                  {qualityAnalysis.issues.map((issue, index) => (
                    <li key={index}>{issue}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </section>
      )}
        {ocrConfidence && (
        <section className="panel documents-panel">
          <div className="section-heading">
            <div>
              <h2>OCR Confidence Analysis</h2>
              <p>Estimated quality of text recognition</p>
            </div>

            <span className="status-badge">
              {ocrConfidence.status}
            </span>
          </div>

          <div className="quality-details">
            <p>
              <strong>Average Confidence:</strong>{" "}
              {ocrConfidence.average_confidence}%
            </p>

            <p>
              <strong>Total Words:</strong>{" "}
              {ocrConfidence.total_words}
            </p>

            <p>
              <strong>Low Confidence Words:</strong>{" "}
              {ocrConfidence.low_confidence_words}
            </p>

            <small>{ocrConfidence.message}</small>
          </div>
        </section>
      )}

      {expiryAnalysis && (
        <section className="panel documents-panel">
          <div className="section-heading">
            <div>
              <h2>Expiry Date Analysis</h2>
              <p>Document expiry information</p>
            </div>

            <span className="status-badge">
              {expiryAnalysis.status}
            </span>
          </div>

          <div className="quality-details">
            <p>
              <strong>Expiry Date:</strong>{" "}
              {expiryAnalysis.expiry_date || "Not Found"}
            </p>

            <p>
              <strong>Status:</strong> {expiryAnalysis.status}
            </p>

            {expiryAnalysis.status === "Expiry Date Not Found" && (
              <p>The system could not confidently identify an expiry date, so document validity remains undetermined.</p>
            )}
          </div>
        </section>
      )}
      {qrAnalysis && (
        <section className="panel documents-panel">
        <div className="section-heading">
          <div>
            <h2>QR Code Analysis</h2>
            <p>Automatic QR code detection results</p>
          </div>
          <span className="status-badge">
            {qrAnalysis.status}
            </span>
          </div>

          <div className="quality-details">
            <p>
              <strong>QR Codes Found:</strong> {qrAnalysis.count}
            </p>

            <p>
              <strong>Pages:</strong>{" "}
              {qrAnalysis.pages?.length
              ? qrAnalysis.pages.join(", ")
              : "Not Found"}
            </p>
          </div>
          </section>
        )}
      {personName && (
        <section className="panel documents-panel">
          <div className="section-heading">
        <div>
          <h2>Extracted Person Name</h2>
            <p>Name detected from uploaded document using OCR</p>
        </div>
      </div>

      <div className="quality-details">
        <p>
          <strong>Person Name:</strong> {personName}
        </p>
      </div>
    </section>
  )}
  {documentType && (
  <section className="panel documents-panel">
    <div className="section-heading">
      <div>
        <h2>Document Type Detection</h2>
        <p>Document category identified using OCR</p>
      </div>

      <span className="status-badge">
        {documentType}
      </span>
    </div>

    <div className="quality-details">
      <p>
        <strong>Detected Type:</strong> {documentType}
      </p>
    </div>
  </section>
)}
    {nameMatchAnalysis && (
  <section className="panel documents-panel">
    <div className="section-heading">
      <div>
        <h2>Cross-Document Name Matching</h2>
        <p>Comparison with previously uploaded documents</p>
      </div>

      <span className="status-badge">
        {nameMatchAnalysis.status}
      </span>
    </div>
    
<div className="quality-details">
  {nameMatchAnalysis.matches.length > 0 && (
    <>
      <strong>Matching Names:</strong>
      <ul>
        {nameMatchAnalysis.matches.map((match, index) => (
          <li key={index}>
            <strong>{match.person_name || "Name unavailable"}</strong>
            {" — "}
            {match.filename || "Unknown document"}
            {" (Document ID: "}
            {match.document_id}
            {")"}
          </li>
        ))}
      </ul>
    </>
  )}

  {nameMatchAnalysis.mismatches.length > 0 && (
    <>
      <strong>Mismatching Names:</strong>
      <ul>
        {nameMatchAnalysis.mismatches.map((match, index) => (
          <li key={index}>
            <strong>{match.person_name || "Name unavailable"}</strong>
            {" — "}
            {match.filename || "Unknown document"}
            {" (Document ID: "}
            {match.document_id}
            {")"}
          </li>
        ))}
      </ul>
    </>
  )}
</div>
</section>
)}

      {tamperAnalysis && (
  <section className="panel documents-panel">
    <div className="section-heading">
      <div>
        <h2>Document Tampering Screening</h2>
        <p>PDF structural screening and JPEG Error Level Analysis (ELA)</p>
      </div>

      <span className="status-badge">
        {tamperAnalysis.status}
      </span>
    </div>

    <div className="quality-details">
      <p>
        <strong>Analysis Method:</strong>{" "}
        {tamperAnalysis.method}
      </p>

      {tamperAnalysis.mean_difference !== undefined && (
        <p>
          <strong>Mean Difference:</strong>{" "}
          {tamperAnalysis.mean_difference}
        </p>
      )}

      {tamperAnalysis.max_difference !== undefined && (
        <p>
          <strong>Maximum Difference:</strong>{" "}
          {tamperAnalysis.max_difference}
        </p>
      )}

      {tamperAnalysis.findings?.length > 0 && (
        <div>
          <strong>Findings:</strong>
          <ul>
            {tamperAnalysis.findings.map((finding, index) => (
              <li key={index}>{finding}</li>
            ))}
          </ul>
        </div>
      )}

      {tamperAnalysis.limitations && (
        <div>
           <strong>Limitations:</strong>
           <p>{tamperAnalysis.limitations}</p>
        </div>
      )}
    </div>
  </section>
)}
      {riskAnalysis && (
        <section className="panel documents-panel">
          <div className="section-heading">
            <div>
              <h2>Document Risk Analysis</h2>
              <p>Rule-based document risk assessment</p>
            </div>

            <span className="status-badge">
              {riskAnalysis.risk_level}
            </span>
          </div>

          <div className="quality-details">
            <h3>
              Risk Score: {riskAnalysis.risk_score}/100
            </h3>

            <p>
              <strong>Risk Level:</strong>{" "}
              {riskAnalysis.risk_level}
            </p>

            <div>
              <strong>Risk Factors:</strong>

              {riskAnalysis.risk_factors.length > 0 ? (
                <ul>
                  {riskAnalysis.risk_factors.map((factor, index) => (
                    <li key={index}>{factor}</li>
                  ))}
                </ul>
              ) : (
                <p>No risk factors detected.</p>
              )}
            </div>
            {riskAnalysis.review_reasons?.length > 0 && (
              <div>
                <strong>Additional Review Notes:</strong>
                <ul>
                  {riskAnalysis.review_reasons.map((reason, index) => (
                    <li key={index}>{reason}</li>
                    ))}
                    </ul>
                    </div>
                  )}
                  </div>
                </section>
              )}
              {verificationSummary && (
                <section className="panel documents-panel">
                  <div className="section-heading">
                    <div>
                      <h2>Final Verification Summary</h2>
                      <p>Overall document verification result</p>
                    </div>

      <span className="status-badge">
        {verificationSummary.verification_status}
      </span>
    </div>

    <div className="quality-details">
      <strong>Verification Issues:</strong>

      {verificationSummary.verification_issues.length > 0 ? (
        <ul>
          {verificationSummary.verification_issues.map((issue, index) => (
            <li key={index}>{issue}</li>
          ))}
        </ul>
      ) : (
        <p>No major issues were detected by the available automated checks. This does not guarantee issuer authenticity.</p>
      )}
      {verificationSummary.additional_information?.length > 0 && (
        <div>
          <strong>Additional Verification Information:</strong>
          <ul>
            {verificationSummary.additional_information.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
    
  {(visualAnalysis || textComparison || importantFieldAnalysis) && (
  <div className="quality-details">
    <strong>Document Comparison Analysis:</strong>

    {visualAnalysis && (
      <>
        <h4>Visual Duplicate Analysis</h4>

        {visualAnalysis.matches?.length > 0 ? (
          <ul>
            {visualAnalysis.matches.map((match, index) => (
              <li key={index}>
                <strong>{match.match_type || "Similar Document"}</strong>
                {" — "}
                {match.similarity}% similarity
                {" | "}
                {match.matched_pages} matched pages
                {" | "}
                Previous Document ID: {match.document_id}

                {match.explanation && <p>{match.explanation}</p>}

                {match.page_comparisons?.length > 0 && (
                  <ul>
                    {match.page_comparisons.map((page, pageIndex) => (
                      <li key={pageIndex}>
                        Current Page {page.current_page}
                        {" ↔ "}
                        Previous Page {page.previous_page}
                        {" — "}
                        {page.similarity}% similarity
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p>No visually similar documents found.</p>
        )}

        <p>{visualAnalysis.limitations}</p>
      </>
    )}

    {textComparison && (
      <>
        <h4>OCR Text Difference Analysis</h4>

        {textComparison.matches?.length > 0 ? (
          textComparison.matches.map((match, index) => (
            <div key={index}>
              <p>
                <strong>Previous Document:</strong> {match.filename}
              </p>
              <p>
                <strong>Text Similarity:</strong> {match.text_similarity}%
              </p>
              <p>
                <strong>Detected Differences:</strong> {match.differences_count}
              </p>

              {match.differences?.length > 0 && (
                <div className="comparison-differences">
                  {match.differences.map((difference, diffIndex) => (
                    <div key={diffIndex}>
                      <strong>
                        {difference.change_type === "insert"
                          ? "Added Text"
                          : difference.change_type === "delete"
                          ? "Removed Text"
                          : "Modified Text"}
                      </strong>

                      {difference.previous_text && (
                        <p>
                          <strong>Previous:</strong>
                          {" "}
                          {difference.previous_text}
                        </p>
                      )}

                      {difference.current_text && (
                        <p>
                          <strong>Current:</strong>
                          {" "}
                          {difference.current_text}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))
        ) : (
          <p>No sufficiently similar OCR text was found for comparison.</p>
        )}

        <p>{textComparison.message}</p>
      </>
    )}

{importantFieldAnalysis && (
  <>
    <h4>Important Field Change Detection</h4>

    <p>
      <strong>Status:</strong>{" "}
      {importantFieldAnalysis.status}
    </p>

    {Object.entries(
      importantFieldAnalysis.current_fields || {}
    ).map(([field, value]) => (
      <p key={field}>
        <strong>{field}:</strong> {value}
      </p>
    ))}

    {importantFieldAnalysis.matches?.length > 0 ? (
      importantFieldAnalysis.matches.map((match, index) => (
        <div key={index}>
          <p>
            <strong>Previous Document:</strong>{" "}
            {match.filename}
          </p>

          <p>
            <strong>Text Similarity:</strong>{" "}
            {match.text_similarity}%
          </p>

          <strong>Important Changes:</strong>

          <ul>
            {match.changes.map((change, changeIndex) => (
              <li key={changeIndex}>
                <strong>{change.field}</strong>
                <p>
                  Previous: {change.previous_value}
                </p>
                <p>
                  Current: {change.current_value}
                </p>
              </li>
            ))}
          </ul>
        </div>
      ))
    ) : (
      <p>No important field changes detected in comparable documents.</p>
    )}

    <p>{importantFieldAnalysis.message}</p>
  </>
)}
    <p>
      These comparisons identify similarities and text changes.
      They do not independently prove document tampering or fraud.
    </p>
  </div>
)}

{mutationAnalysis && (
  <div className="quality-details mutation-summary">
    <h4>Correlated Mutation Analysis</h4>
    <p>{mutationAnalysis.explanation}</p>
    {mutationAnalysis.matches?.length ? (
      <ul>
        {mutationAnalysis.matches.map((match) => (
          <li key={match.document_id}>
            <strong>{match.filename}</strong> — {match.assessment}
            <ul>
              <li>Visual similarity: {match.visual_similarity ?? "Not available"}{match.visual_similarity != null ? "%" : ""}</li>
              <li>OCR text similarity: {match.text_similarity ?? "Not available"}{match.text_similarity != null ? "%" : ""}</li>
              <li>Identity-linked important changes: {match.important_changes_found ? "Found" : "Not found"}</li>
            </ul>
          </li>
        ))}
      </ul>
    ) : (
      <p>No correlated matches requiring review were found.</p>
    )}
  </div>
)}

  </section>
)}
    
      {extractedText && (
        <section className="panel documents-panel">
          <div className="section-heading">
            <div>
              <h2>Extracted Document Text</h2>
              <p>
                {textDocumentName ||
                  "Text detected by OCR from your uploaded document"}
              </p>
            </div>
          </div>

          <pre className="extracted-text">{extractedText}</pre>
        </section>
      )}

<section className="vault-section">
  <div className="vault-heading">
    <div>
      <p className="eyebrow">YOUR DIGITAL LIBRARY</p>
      <h2>My Documents</h2>
      <p>All your uploaded documents in one secure workspace.</p>
    </div>
    <span className="document-count">
      {filteredDocuments.length} Documents
    </span>
  </div>

  <div className="vault-toolbar">
    <input
      type="search"
      placeholder="Search documents by name..."
      value={searchQuery}
      onChange={(e) => setSearchQuery(e.target.value)}
    />

    <select
      value={typeFilter}
      onChange={(e) => setTypeFilter(e.target.value)}
    >
      <option value="all">All file types</option>
      {[...new Set(documents.map((doc) =>
        (doc.file_type || "").replace(".", "").toUpperCase()
      ))].filter(Boolean).map((type) => (
        <option key={type} value={type}>{type}</option>
      ))}
    </select>

    <select
      value={statusFilter}
      onChange={(e) => setStatusFilter(e.target.value)}
    >
      <option value="all">All statuses</option>
      <option value="verified">Verified</option>
      <option value="review">Needs review</option>
      <option value="pending">Pending</option>
    </select>

    <select
      value={sortOrder}
      onChange={(e) => setSortOrder(e.target.value)}
    >
      <option value="newest">Newest first</option>
      <option value="oldest">Oldest first</option>
    </select>
  </div>

  {loading ? (
    <p className="empty-state">Loading your documents...</p>
  ) : filteredDocuments.length === 0 ? (
    <div className="vault-empty">
      <h3>No documents found</h3>
      <p>Upload a document or change your search and filters.</p>
    </div>
  ) : (
    <div className="vault-grid">
      {filteredDocuments.map((doc) => (
        <article className="vault-card" key={doc.id}>
          <div className="vault-card-top">
            <div className="file-icon">
              {(doc.file_type || "").toLowerCase() === ".pdf"
                ? "PDF"
                : "IMG"}
            </div>
            <span className="status-badge">
              {doc.verification_status || "Not analyzed"}
            </span>
          </div>

          <h3 title={doc.filename}>
            <button
            type="button"
            className="preview-filename-button"
            onClick={() => handlePreview(doc)}
            disabled={previewLoading}
            >
              {doc.filename}
            </button>
          </h3>

          <div className="vault-meta">
            <span>{(doc.file_type || "").replace(".", "").toUpperCase()}</span>
            <span>{formatFileSize(doc.file_size || 0)}</span>
          </div>

          <p className="vault-date">
            Uploaded: {doc.upload_date}
          </p>

          <div className="vault-actions">
            <button
            type="button"
            className="secondary-action"
            disabled={previewLoading}
            onClick={() => handlePreview(doc)}
            >
              Preview Original
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => handleViewText(doc.id, doc.filename)}
            >
              View Details
            </button>

            <button
              type="button"
              className="secondary-action"
              disabled={busy}
              onClick={() => handleViewQuality(doc.id)}
            >
              Quality
            </button>

            <button
              type="button"
              className="delete-button"
              disabled={busy}
              onClick={() => handleDelete(doc.id)}
            >
              Delete
            </button>
          </div>
        </article>
      ))}
    </div>
  )}
</section>
              </>
      )}

      {activePage === "verification" && (
        <section className="verification-page">
          <div className="dashboard-welcome">
            <div>
              <p className="eyebrow">VERIFICATION CENTER</p>
              <h2>Document Verification</h2>
              <p>Review the verification status of uploaded documents.</p>
            </div>
          </div>

          <div className="dashboard-grid">
            <div className="stat-card">
              <span className="stat-label">Total Documents</span>
              <strong>{totalDocuments}</strong>
              <span className="stat-caption">All uploaded records</span>
            </div>

            <div className="stat-card">
              <span className="stat-label">Verified</span>
              <strong>{verifiedDocuments}</strong>
              <span className="stat-caption">Verified records</span>
            </div>

            <div className="stat-card">
              <span className="stat-label">Flagged Documents</span>
              <strong>{reviewDocuments}</strong>
              <span className="stat-caption">Potential issues detected</span>
            </div>


            <div className="stat-card">
              <span className="stat-label">Analyzed</span>
              <strong>{analyzedDocuments}</strong>
              <span className="stat-caption">Processed records</span>
            </div>
          </div>

          <section className="panel">
            <div className="section-heading">
              <div>
                <h2>Verification Records</h2>
                <p>Document-wise verification status</p>
              </div>
              <span className="document-count">{documents.length}</span>
            </div>

            {loading ? (
              <p className="empty-state">Loading verification records...</p>
            ) : documents.length === 0 ? (
              <p className="empty-state">No documents available for verification.</p>
            ) : (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Document</th>
                      <th>File Type</th>
                      <th>Upload Date</th>
                      <th>Verification Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>

                  <tbody>
                    {documents.map((doc) => (
                      <tr key={doc.id}>
                        <td className="filename">
                          <button
                          type="button"
                          className="preview-filename-button"
                          disabled={previewLoading}
                          onClick={() => handlePreview(doc)}
                          >
                            {doc.filename}
                          </button>
                        </td>
                        <td>{doc.file_type.replace(".", "").toUpperCase()}</td>
                        <td>{doc.upload_date}</td>
                        <td>
                          <span className="status-badge">
                            {doc.verification_status || "Not analyzed"}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleViewText(doc.id, doc.filename)}
                          >
                            View Details
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
                    {extractedText && (
            <section className="panel">
              <div className="section-heading">
                <div>
                  <h2>Document Details</h2>
                  <p>{textDocumentName}</p>
                </div>
              </div>

              <div className="extracted-text">
                <pre>{extractedText}</pre>
              </div>
            </section>
          )}
        </section>
      )}
      {activePage === "review" && (
        <section className="review-queue-page">
          <div className="dashboard-welcome">
            <div>
              <p className="eyebrow">MANUAL REVIEW WORKSPACE</p>
              <h2>Review Queue</h2>
              <p>Documents whose automated checks indicate that a human review may be useful.</p>
            </div>
            <span className="document-count">{reviewQueueDocuments.length} Pending</span>
          </div>
          {reviewQueueDocuments.length === 0 ? (
            <section className="panel"><p className="empty-state">No documents are currently waiting for review.</p></section>
          ) : (
            <div className="review-queue-list">
              {reviewQueueDocuments.map((doc) => (
                <article className="panel review-queue-card" key={doc.id}>
                  <div>
                    <h3>{doc.filename}</h3>
                    <p>{(doc.file_type || "").replace(".", "").toUpperCase()} · Uploaded {doc.upload_date}</p>
                    <span className="status-badge">{doc.verification_status || "Verification Pending"}</span>
                  </div>
                  <div className="review-actions">
                    <button type="button" disabled={busy} onClick={() => { setActivePage("documents"); handleViewText(doc.id, doc.filename); }}>View Analysis</button>
                    <button type="button" disabled={previewLoading} onClick={() => handlePreview(doc)}>Preview Original</button>
                    {activeRole === "Admin" && (
                      <>
                        <button type="button" disabled={busy} onClick={() => handleReviewDecision(doc.id, "Verified")}>Mark Reviewed</button>
                        <button type="button" disabled={busy} onClick={() => handleReviewDecision(doc.id, "Needs Review")}>Keep in Review</button>
                      </>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
          <p className="review-disclaimer">Queue membership is a review indicator, not a finding of fraud or inauthenticity.</p>
        </section>
      )}

      {activePage === "analytics" && (
        <section className="analytics-page">
          <div className="dashboard-welcome">
            <div>
              <p className="eyebrow">WORKSPACE INSIGHTS</p>
              <h2>Document Analytics</h2>
              <p>Overview of uploaded files and their current verification workflow status.</p>
            </div>
          </div>
          <div className="dashboard-grid">
            <div className="stat-card"><span className="stat-label">Total Documents</span><strong>{totalDocuments}</strong><span className="stat-caption">All uploaded records</span></div>
            <div className="stat-card"><span className="stat-label">Verified</span><strong>{verifiedDocuments}</strong><span className="stat-caption">Marked verified</span></div>
            <div className="stat-card"><span className="stat-label">Needs Review</span><strong>{reviewDocuments}</strong><span className="stat-caption">Awaiting human attention</span></div>
            <div className="stat-card"><span className="stat-label">Analyzed</span><strong>{analyzedDocuments}</strong><span className="stat-caption">Have a verification status</span></div>
          </div>
          <div className="analytics-columns">
            <section className="panel">
              <div className="section-heading"><div><h2>File Format Distribution</h2><p>Uploaded documents grouped by file type</p></div></div>
              {Object.keys(documentTypes).length ? Object.entries(documentTypes).map(([type, count]) => (
                <div className="analytics-row" key={type}><span>{type}</span><strong>{count}</strong><div className="analytics-track"><span style={{ width: `${totalDocuments ? (count / totalDocuments) * 100 : 0}%` }} /></div></div>
              )) : <p className="empty-state">No upload data available.</p>}
            </section>
            <section className="panel">
              <div className="section-heading"><div><h2>Verification Breakdown</h2><p>Current workflow distribution</p></div></div>
              <div className="analytics-row"><span>Verified</span><strong>{verifiedDocuments}</strong></div>
              <div className="analytics-row"><span>Needs review / pending review</span><strong>{reviewDocuments}</strong></div>
              <div className="analytics-row"><span>Other / not analyzed</span><strong>{Math.max(totalDocuments - verifiedDocuments - reviewDocuments, 0)}</strong></div>
            </section>
          </div>
          <p className="review-disclaimer">Analytics reflect records stored in this workspace; automated indicators do not independently establish authenticity.</p>
        </section>
      )}

      {previewDocument && previewUrl && (
        <div
        className="document-preview-overlay"
        onClick={closePreview}
        >
          <section
          className="document-preview-modal"
          onClick={(event) => event.stopPropagation()}
          >
            <div className="document-preview-header">
            <div>
                <h2>Original Document</h2>
                <p>{previewDocument.name}</p>
            </div>

            <div className="document-preview-actions">
                {previewDocument.type.startsWith("image/") && (
                <>
                <button
                type="button"
                onClick={() =>
                  setPreviewZoom((zoom) => Math.min(zoom + 0.2, 3))
                }
              >
                +
              </button>

              <button
                type="button"
                onClick={() =>
                  setPreviewZoom((zoom) => Math.max(zoom - 0.2, 0.4))
                }
              >
                −
              </button>

              <button
                type="button"
                onClick={() => setPreviewZoom(1)}
              >
                Reset
              </button>
            </>
          )}

          <a
            href={previewUrl}
            download={previewDocument.name}
            className="preview-download"
          >
            Download
          </a>

          <button
            type="button"
            className="preview-close"
            onClick={closePreview}
          >
            Close
          </button>
        </div>
      </div>

      <div className="document-preview-body">
        {previewDocument.type === "application/pdf" ? (
          <iframe
            src={previewUrl}
            title={`Preview of ${previewDocument.name}`}
            className="pdf-preview-frame"
          />
        ) : (
          <div className="image-preview-container">
            <img
              src={previewUrl}
              alt={previewDocument.name}
              style={{
                transform: `scale(${previewZoom})`,
              }}
            />
          </div>
        )}
      </div>
    </section>
  </div>
)}
       </div>
    </main>
  );
}

export default App;
