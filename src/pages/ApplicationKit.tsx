import { ArrowLeft, Check, Copy, Download, ExternalLink, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import { apiDownloadFile, apiGetJob } from '../lib/api';
import type { Job } from '../data/jobs';
import { useAnnounce } from '../components/Announcer';
import { findJob } from '../data/jobs';
import { answersFor } from '../lib/drafts';
import { buildKitText, countAnswered } from '../lib/kit';
import { fileIdKey, getWizardSteps } from '../lib/wizard';

export default function ApplicationKit() {
  const { id } = useParams();
  const nav = useNavigate();
  const announce = useAnnounce();
  const [copied, setCopied] = useState(false);
  const [remoteJob, setRemoteJob] = useState<Job | null>(null);
  const localJob = findJob(id);
  const job = localJob || remoteJob;
  useEffect(() => { if (!localJob && id) void apiGetJob(id).then(setRemoteJob).catch(() => undefined); }, [id, localJob]);
  if (!job) return <div className="page"><div className="card"><h1>Loading job…</h1></div></div>;
  if (job.applyMode === 'partner') return <Navigate to={`/jobs/${job.id}`} replace />;

  const applyUrl = job.applyUrl && /^https?:\/\//i.test(job.applyUrl) ? job.applyUrl : '';
  const answers = answersFor(job.id, job);
  const text = buildKitText(job, answers);
  const answered = countAnswered(answers, job);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      announce('Prepared answers copied.');
      setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
      announce('Could not copy. Use Download kit instead.');
    }
  };

  const resumeId = answers[fileIdKey('resume')] || '';
  const downloadResume = async () => {
    try {
      const blob = await apiDownloadFile(resumeId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = answers.resume || 'resume';
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      announce('Could not download the resume.');
    }
  };

  const download = () => {
    const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `ApplyEase-${job.id}-application-kit.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="page">
      <button className="back-link button-link" onClick={() => nav(`/jobs/${job.id}`)}>
        <ArrowLeft size={16} /> Back to job
      </button>
      <div className="kit-head">
        <div>
          <p className="eyebrow">External application</p>
          <h1>Your ApplyEase Application Kit.</h1>
          <p className="page-sub">
            This employer form stays outside ApplyEase. We prepare your information; you remain in control of the
            final submission.
          </p>
        </div>
        <span className="external-badge">
          <ExternalLink size={14} /> External form
        </span>
      </div>

      <div className="kit-grid">
        <div className="kit-card">
          <div className="kit-target">
            <span className="company-mark large">{job.company.slice(0, 1)}</span>
            <div>
              <strong>{job.title}</strong>
              <span>{job.company}</span>
            </div>
          </div>
          <div className="kit-item">
            <Check />
            <div>
              <strong>Resume</strong>
              <span>{answers.resume || 'No resume saved yet. Add one in your profile.'}</span>
            </div>
            {resumeId ? (
              <button className="btn secondary" onClick={() => void downloadResume()}>
                <Download size={15} /> Download
              </button>
            ) : (
              <Link className="btn secondary" to="/profile">
                Profile
              </Link>
            )}
          </div>
          <div className="kit-item">
            <Check />
            <div>
              <strong>Prepared answers</strong>
              <span>
                {answered} of {getWizardSteps(job).length} answers are ready to copy into the employer form.
              </span>
            </div>
            <button className="btn secondary" onClick={copy}>
              {copied ? <Check size={15} /> : <Copy size={15} />} {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
          <button
            className="btn primary full"
            onClick={() => window.open(applyUrl || 'https://example.com/employer-demo', '_blank', 'noopener,noreferrer')}
          >
            <ExternalLink size={16} /> {applyUrl ? `Open the listing on ${job.source}` : 'Open employer application (demo link)'}
          </button>
        </div>

        <aside className="kit-side">
          <ShieldCheck />
          <h2>Clear boundary</h2>
          <p>
            ApplyEase does not pretend to submit to arbitrary employer systems. When a form cannot be mirrored, you
            get a prepared kit and a clear hand-off.
          </p>
          <button className="btn secondary full" onClick={download}>
            <Download size={16} /> Download kit
          </button>
        </aside>
      </div>
    </div>
  );
}
