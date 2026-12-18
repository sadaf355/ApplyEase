import { Link } from 'react-router-dom';

export default function NotFound() {
  return (
    <main className="auth-page not-found">
      <div className="auth-card">
        <p className="eyebrow">Page not found</p>
        <h1>That page isn’t here.</h1>
        <p className="page-sub">The link may be old or mistyped. You can head back home or browse jobs.</p>
        <div className="hero-actions">
          <Link className="btn primary" to="/">Go to the home page</Link>
          <Link className="btn secondary" to="/jobs">Browse jobs</Link>
        </div>
      </div>
    </main>
  );
}
