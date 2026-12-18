import { Download, FileText, Trash2, Upload } from 'lucide-react';
import { useRef, useState } from 'react';
import { apiDeleteFile, apiDownloadFile, apiUploadResume } from '../lib/api';
import { useAnnounce } from './Announcer';

const MAX_BYTES = 5 * 1024 * 1024;
const OK_EXTENSION = /\.(pdf|doc|docx)$/i;

type Props = {
  fileName: string;
  fileId: string;
  onChange: (next: { name: string; id: string }) => void;
  describedBy?: string;
  inputId?: string;
};

/** Accessible resume upload: real buttons, live status and error messages, no drag-and-drop required. */
export default function ResumeUpload({ fileName, fileId, onChange, describedBy, inputId = 'resume-file' }: Props) {
  const announce = useAnnounce();
  const input = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');

  const fail = (message: string) => {
    setError(message);
    announce(message, 'assertive');
  };

  const pick = async (file: File | undefined) => {
    if (!file) return;
    setError('');
    if (!OK_EXTENSION.test(file.name)) return fail('Choose a PDF, DOC or DOCX file.');
    if (file.size === 0) return fail('That file is empty.');
    if (file.size > MAX_BYTES) return fail('That file is larger than 5 MB. Choose a smaller file.');
    setUploading(true);
    announce('Uploading resume.');
    try {
      const saved = await apiUploadResume(file);
      onChange({ name: saved.name, id: saved.id });
      announce(`Resume uploaded: ${saved.name}.`);
    } catch (err) {
      fail(err instanceof Error ? err.message : 'The resume could not be uploaded.');
    } finally {
      setUploading(false);
      if (input.current) input.current.value = '';
    }
  };

  const download = async () => {
    try {
      const blob = await apiDownloadFile(fileId);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = fileName || 'resume';
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      fail(err instanceof Error ? err.message : 'The file could not be downloaded.');
    }
  };

  const remove = async () => {
    await apiDeleteFile(fileId).catch(() => undefined);
    onChange({ name: '', id: '' });
    announce('Resume removed.');
  };

  return (
    <div className="resume-picker">
      <FileText />
      <div>
        <strong>{fileName || 'No resume added yet'}</strong>
        <span>{fileId ? 'Uploaded. PDF, DOC or DOCX up to 5 MB.' : 'PDF, DOC or DOCX, up to 5 MB.'}</span>
      </div>
      <div className="resume-actions">
        {fileId && (
          <button type="button" className="btn secondary" onClick={() => void download()}>
            <Download size={15} /> Download<span className="sr-only"> {fileName}</span>
          </button>
        )}
        {fileId && (
          <button type="button" className="btn secondary" onClick={() => void remove()}>
            <Trash2 size={15} /> Remove<span className="sr-only"> {fileName}</span>
          </button>
        )}
        <button type="button" className="btn secondary" disabled={uploading} aria-describedby={describedBy} onClick={() => input.current?.click()}>
          <Upload size={15} /> {uploading ? 'Uploading…' : fileName ? 'Replace resume' : 'Choose file'}
        </button>
        <input id={inputId} ref={input} className="sr-only" type="file" accept=".pdf,.doc,.docx" tabIndex={-1} aria-hidden="true" onChange={(e) => void pick(e.target.files?.[0])} />
      </div>
      {uploading && <p className="resume-status" role="status">Uploading your resume…</p>}
      {error && <p className="field-error resume-error" role="alert">{error}</p>}
    </div>
  );
}
