import { Bell, EyeOff, LockKeyhole, MonitorSmartphone, ShieldCheck, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAnnounce } from '../components/Announcer';
import { apiFetch, apiGetDisclosure, apiLogoutAll, apiRevokeSession, apiSaveDisclosure, apiSessions, SessionInfo } from '../lib/api';
import { logoutAccount, signOut } from '../lib/auth';
import { clearAllDrafts } from '../lib/drafts';

export default function Settings() {
  const nav = useNavigate();
  const announce = useAnnounce();
  const [notice, setNotice] = useState('');

  // Signed-in devices
  const [sessions, setSessions] = useState<SessionInfo[] | null>(null);
  const [sessionsError, setSessionsError] = useState('');
  const loadSessions = useCallback(async () => {
    try {
      setSessions(await apiSessions());
      setSessionsError('');
    } catch {
      setSessionsError('Signed-in devices could not be loaded.');
    }
  }, []);
  useEffect(() => { void loadSessions(); }, [loadSessions]);
  const when = (value: string | null) => (value ? new Date(value).toLocaleString() : 'unknown');
  const revoke = async (session: SessionInfo) => {
    try {
      await apiRevokeSession(session.id);
      announce(`${session.device} signed out.`);
      await loadSessions();
    } catch {
      setSessionsError('That device could not be signed out. Please try again.');
    }
  };
  const signOutEverywhere = async () => {
    if (!window.confirm('Sign out on every device, including this one?')) return;
    try { await apiLogoutAll(); } finally { signOut(); nav('/login', { replace: true }); }
  };

  // Optional private note about support needs: off by default, never used for matching
  const [noteOn, setNoteOn] = useState(false);
  const [note, setNote] = useState('');
  const [noteLoaded, setNoteLoaded] = useState(false);
  const [noteMessage, setNoteMessage] = useState('');
  useEffect(() => {
    void apiGetDisclosure()
      .then((d) => { setNoteOn(d.enabled); setNote(d.payload?.note || ''); })
      .catch(() => undefined)
      .finally(() => setNoteLoaded(true));
  }, []);
  const saveNote = async () => {
    try {
      await apiSaveDisclosure(noteOn, noteOn ? { note: note.trim() } : {});
      if (!noteOn) setNote('');
      const message = noteOn ? 'Saved. Your note is stored encrypted.' : 'Turned off. Your note was deleted.';
      setNoteMessage(message);
      announce(message);
    } catch {
      setNoteMessage('Could not save. Please try again.');
    }
  };

  const clearDrafts = () => {
    clearAllDrafts();
    setNotice('Saved application drafts cleared from this browser.');
  };

  const handleSignOut = async () => {
    await logoutAccount().catch(() => undefined); // revokes the refresh token on the server
    nav('/login', { replace: true });
  };

  const deleteAccount = async () => {
    if (!window.confirm('Delete your ApplyEase account and everything stored for it? This cannot be undone.')) return;
    try {
      await apiFetch('/account', { method: 'DELETE' });
      clearAllDrafts();
      signOut();
      nav('/', { replace: true });
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'The account could not be deleted.');
    }
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <p className="eyebrow">Settings</p>
          <h1>Keep control of your data.</h1>
          <p className="page-sub">Settings for privacy, notifications and local application data.</p>
        </div>
      </div>

      <div className="settings-grid">
        <section className="card settings-card">
          <ShieldCheck />
          <h2>Privacy</h2>
          <p>Accessibility preferences and optional disclosure remain separate.</p>
          <div className="privacy-banner">
            <LockKeyhole />
            <div>
              <strong>Local cache + server storage</strong>
              <p>Drafts are cached in this browser for offline recovery; signed-in profile and application data are also stored on the ApplyEase server.</p>
            </div>
          </div>
        </section>

        <section className="card settings-card" aria-labelledby="devices-heading">
          <MonitorSmartphone />
          <h2 id="devices-heading">Signed-in devices</h2>
          <p>Each browser you sign in on appears here. Signing one out does not affect the others.</p>
          {sessionsError && <p className="field-error" role="alert">{sessionsError}</p>}
          {sessions && (
            <ul className="device-list">
              {sessions.map((s) => (
                <li key={s.id}>
                  <div>
                    <strong>{s.device}{s.current ? ' (this device)' : ''}</strong>
                    <span>Last active {when(s.lastUsedAt)}</span>
                  </div>
                  {!s.current && (
                    <button type="button" className="btn secondary" onClick={() => void revoke(s)}>
                      Sign out<span className="sr-only"> {s.device}, last active {when(s.lastUsedAt)}</span>
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          <button type="button" className="btn secondary" onClick={() => void signOutEverywhere()}>Sign out everywhere</button>
        </section>

        <section className="card settings-card" aria-labelledby="support-heading">
          <EyeOff />
          <h2 id="support-heading">Support needs (optional)</h2>
          <p>Off by default. If you keep a note, it is stored encrypted and only you can read it. It is never used to rank or filter jobs, and in this build it is not sent to any employer.</p>
          <label className="check-row">
            <input type="checkbox" checked={noteOn} disabled={!noteLoaded} onChange={(e) => setNoteOn(e.target.checked)} /> Keep a private note about support I may need
          </label>
          {noteOn && (
            <>
              <label htmlFor="support-note">Your private note</label>
              <textarea id="support-note" rows={4} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
            </>
          )}
          <button type="button" className="btn secondary" disabled={!noteLoaded} onClick={() => void saveNote()}>Save</button>
          {noteMessage && <div className="field-success" role="status">{noteMessage}</div>}
        </section>

        <section className="card settings-card">
          <Bell />
          <h2>Notifications</h2>
          <p>Email and SMS updates are not available yet. There is nothing to configure here in this build.</p>
        </section>

        <section className="card settings-card danger-zone">
          <Trash2 />
          <h2>Data controls</h2>
          <p>Clear drafts cached in this browser (drafts saved on the ApplyEase server are kept), sign out, or delete your account and all stored data.</p>
          <button className="btn secondary" onClick={clearDrafts}>
            Clear saved drafts
          </button>
          <button className="btn secondary" onClick={() => void handleSignOut()}>
            Sign out
          </button>
          <button className="btn secondary" onClick={() => void deleteAccount()}>
            Delete my account
          </button>
          {notice && (
            <div className="field-success" role="status">
              {notice}
            </div>
          )}
        </section>
      </div>

      <Link to="/dashboard" className="btn primary">
        Back to dashboard
      </Link>
    </div>
  );
}
