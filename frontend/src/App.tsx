import { Link, Route, Routes } from "react-router-dom";

function HomePage() {
  return (
    <main className="app-shell">
      <header className="topbar">
        <Link className="brand" to="/" aria-label="QEP home">
          <span className="brand-mark">Q</span>
          <span>
            <strong>QEP</strong>
            <small>Quality Engineering Platform</small>
          </span>
        </Link>
        <span className="environment-label">Frontend foundation</span>
      </header>

      <section className="welcome-panel">
        <p className="eyebrow">COMMIT-DRIVEN QUALITY ENGINEERING</p>
        <h1>让每一次代码变更，都有质量证据。</h1>
        <p className="welcome-copy">
          QEP 正在建立独立前端。系统测试、验收测试、执行证据和质量报告将逐步接入经过确认的后端 API。
        </p>
        <div className="foundation-state" role="status">
          <span className="state-dot" />
          前端工程骨架已建立，业务模块将在 API 契约确认后逐步接入。
        </div>
      </section>

      <footer className="page-footer">
        <span>QEP · Commit-Driven Quality Engineering</span>
        <span>Backend remains the source of truth</span>
      </footer>
    </main>
  );
}

function NotFoundPage() {
  return (
    <main className="app-shell">
      <section className="welcome-panel">
        <p className="eyebrow">404</p>
        <h1>页面尚未建立</h1>
        <p className="welcome-copy">返回首页。</p>
        <Link className="home-link" to="/">返回 QEP 首页</Link>
      </section>
    </main>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
