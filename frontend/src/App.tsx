import {
  ArrowDownToLine, AudioLines, CircleAlert, CircleCheck, FileAudio,
  LoaderCircle, Plus, ScanLine, UploadCloud, X,
} from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ApiError, jobPath, request, type Job, type Language, type LyricsLine, type Word, type WordEdit } from './api';

const STORAGE_KEY = 'karaoke-forge-job';
const stageLabels: Record<string, string> = {
  lyrics: 'Reading lyrics',
  media: 'Preparing audio',
  separation: 'Separating vocals',
  alignment: 'Aligning words',
  transliteration: 'Romanizing lyrics',
  subtitles: 'Building subtitles',
  render: 'Rendering video',
};

const isActive = (job: Job | null) => job?.status === 'pending' || job?.status === 'running';
const errorText = (error: unknown) => error instanceof Error ? error.message : 'Something went wrong.';
const wordKey = (word: Word) => `${word.line_index}:${word.word_index}`;
const wordText = (word: Word) => word.override_text ?? word.display_text;

function previousJob() {
  try { return localStorage.getItem(STORAGE_KEY); } catch { return null; }
}

function saveJob(id: string | null) {
  try {
    if (id) localStorage.setItem(STORAGE_KEY, id);
    else localStorage.removeItem(STORAGE_KEY);
  } catch { /* Browser storage can be disabled. */ }
}

type Draft = { text: string; start: string; end: string };

function LyricsEditor({ lines, playback, busy, onSeek, onSave }: {
  lines: LyricsLine[];
  playback: number;
  busy: boolean;
  onSeek: (time: number) => void;
  onSave: (edits: WordEdit[]) => Promise<void>;
}) {
  const [drafts, setDrafts] = useState<Record<string, Partial<Draft>>>({});
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const [error, setError] = useState('');
  const flagged = lines.flatMap((line) => line.words).filter((word) => word.is_flagged).length;
  const dirty = Object.keys(drafts).length > 0;

  function update(word: Word, field: keyof Draft, value: string) {
    const key = wordKey(word);
    setDrafts((previous) => ({ ...previous, [key]: { ...previous[key], [field]: value } }));
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    try {
      const edits: WordEdit[] = [];
      for (const line of lines) {
        for (const word of line.words) {
          const changed = drafts[wordKey(word)];
          if (!changed) continue;
          const edit: WordEdit = { line_index: word.line_index, word_index: word.word_index };
          if (changed.text !== undefined && changed.text !== wordText(word)) edit.text = changed.text;
          if (changed.start !== undefined || changed.end !== undefined) {
            const start = changed.start === undefined ? word.start : Number(changed.start);
            const end = changed.end === undefined ? word.end : Number(changed.end);
            if (changed.start === '' || changed.end === '' || !Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end <= start) {
              throw new Error(`Check the timing of “${wordText(word)}”. Its end must follow its start.`);
            }
            if (start !== word.start || end !== word.end) Object.assign(edit, { start, end });
          }
          if (edit.text !== undefined || edit.start !== undefined) edits.push(edit);
        }
      }
      if (edits.length) await onSave(edits);
      else setDrafts({});
    } catch (failure) {
      setError(errorText(failure));
    }
  }

  return (
    <form className="panel editor" onSubmit={save}>
      <div className="section-heading editor-heading">
        <div>
          <h2>Review lyrics</h2>
          <p>Edit the on-screen spelling or adjust when a word highlights.</p>
        </div>
        {flagged > 0 && (
          <label className="toggle">
            <input type="checkbox" checked={flaggedOnly} onChange={(event) => setFlaggedOnly(event.target.checked)} />
            {flagged} flagged
          </label>
        )}
      </div>
      <div className="word-table">
        {lines.map((line) => {
          const words = flaggedOnly ? line.words.filter((word) => word.is_flagged) : line.words;
          if (!words.length) return null;
          return (
            <fieldset className="lyric-line" key={line.line_index}>
              <legend>Line {line.line_index + 1}</legend>
              {words.map((word) => {
                const key = wordKey(word);
                const draft = drafts[key];
                return (
                  <div className={`word-row${playback >= word.start && playback < word.end ? ' playing' : ''}`} key={key}>
                    <button className="source-word" type="button" onClick={() => onSeek(word.start)} aria-label={`Seek to ${word.source_text}`}>
                      <span>{word.source_text}</span>
                      {word.is_flagged && <CircleAlert size={14} aria-label="Low confidence" />}
                    </button>
                    <label>
                      <span>On-screen text</span>
                      <input maxLength={160} value={draft?.text ?? wordText(word)} onChange={(event) => update(word, 'text', event.target.value)} />
                    </label>
                    <label>
                      <span>Start (s)</span>
                      <input type="number" min="0" step="any" required value={draft?.start ?? word.start} onChange={(event) => update(word, 'start', event.target.value)} />
                    </label>
                    <label>
                      <span>End (s)</span>
                      <input type="number" min="0" step="any" required value={draft?.end ?? word.end} onChange={(event) => update(word, 'end', event.target.value)} />
                    </label>
                  </div>
                );
              })}
            </fieldset>
          );
        })}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="editor-actions">
        {dirty && <button className="ghost" type="button" onClick={() => setDrafts({})}>Discard edits</button>}
        <button className="primary" type="submit" disabled={!dirty || busy}>
          {busy ? <LoaderCircle className="spin" size={18} /> : <ScanLine size={18} />}
          Render changes
        </button>
      </div>
    </form>
  );
}

export function App() {
  const [audio, setAudio] = useState<File | null>(null);
  const [lyrics, setLyrics] = useState('');
  const [language, setLanguage] = useState<Language>('ml');
  const [guide, setGuide] = useState(0);
  const [jobId, setJobId] = useState(previousJob);
  const [job, setJob] = useState<Job | null>(null);
  const [review, setReview] = useState<LyricsLine[] | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [playback, setPlayback] = useState(-1);
  const fileInput = useRef<HTMLInputElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const active = isActive(job);
  const done = job?.status === 'done';
  const endpoint = jobId ? jobPath(jobId) : null;

  useEffect(() => {
    if (!endpoint || job) return;
    const controller = new AbortController();
    request<Job>(endpoint, { signal: controller.signal }).then(setJob).catch((failure: unknown) => {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 404) {
        setJobId(null);
        saveJob(null);
      } else setError(errorText(failure));
    });
    return () => controller.abort();
  }, [endpoint, job]);

  useEffect(() => {
    if (!endpoint || !active) return;
    let disposed = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const source = new EventSource(`${endpoint}/events`);
    const poll = () => {
      if (disposed) return;
      request<Job>(endpoint).then((next) => {
        if (disposed) return;
        setJob(next);
        if (isActive(next)) timer = setTimeout(poll, 1200);
      }).catch(() => {
        if (!disposed) timer = setTimeout(poll, 2000);
      });
    };
    source.onmessage = ({ data }) => {
      const next = JSON.parse(data) as Job;
      setJob(next);
      if (!isActive(next)) source.close();
    };
    source.onerror = () => { source.close(); poll(); };
    return () => {
      disposed = true;
      source.close();
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [endpoint, active]);

  useEffect(() => {
    if (!endpoint || !done) return;
    const controller = new AbortController();
    request<{ lines: LyricsLine[] }>(`${endpoint}/lyrics`, { signal: controller.signal }).then((result) => {
      if (!controller.signal.aborted) setReview(result.lines);
    }).catch((failure: unknown) => {
      if (!controller.signal.aborted) setError(errorText(failure));
    });
    return () => controller.abort();
  }, [endpoint, done]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!audio || !lyrics.trim()) return;
    setError('');
    setBusy(true);
    const form = new FormData();
    form.set('audio', audio);
    form.set('lyrics', lyrics);
    form.set('lang', language);
    form.set('guide_vocal', String(guide / 100));
    try {
      const next = await request<Job>('/jobs', { method: 'POST', body: form });
      setJobId(next.job_id);
      saveJob(next.job_id);
      setJob(next);
      setReview(null);
      setPlayback(-1);
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  async function cancel() {
    if (!endpoint) return;
    setBusy(true);
    setError('');
    try {
      setJob(await request<Job>(`${endpoint}/cancel`, { method: 'POST' }));
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  function clear() {
    setJob(null);
    setJobId(null);
    saveJob(null);
    setAudio(null);
    setLyrics('');
    setReview(null);
    setPlayback(-1);
    setError('');
    if (fileInput.current) fileInput.current.value = '';
  }

  async function saveEdits(words: WordEdit[]) {
    if (!endpoint) return;
    setBusy(true);
    try {
      setJob(await request<Job>(`${endpoint}/lyrics`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ words }),
      }));
      setReview(null);
      setPlayback(-1);
    } finally {
      setBusy(false);
    }
  }

  const percent = Math.round((job?.progress ?? 0) * 100);
  const trackName = job?.filename ?? 'Karaoke video';

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon"><AudioLines size={23} /></div>
          <span>Karaoke Forge</span>
        </div>
        {job && !active && <button type="button" className="ghost new-track" onClick={clear}><Plus size={17} /> New track</button>}
      </header>
      <main className="shell">
        <div className="intro">
          <h1>Make a karaoke video</h1>
          <p>Add a track and its lyrics in Malayalam or Hindi.</p>
        </div>
        {error && <p className="error global-error" role="alert">{error}</p>}
        <div className="workspace">
          <form className="panel setup" onSubmit={submit}>
            <div className="section-heading"><h2>Track and lyrics</h2></div>
            <label className="field-label" htmlFor="audio">Audio or video</label>
            <label
              className={`dropzone${dragging ? ' dragging' : ''}${audio ? ' has-file' : ''}`}
              htmlFor="audio"
              onDragOver={(event) => { event.preventDefault(); if (!active && !busy) setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                if (!active && !busy && event.dataTransfer.files[0]) setAudio(event.dataTransfer.files[0]);
              }}
            >
              <input ref={fileInput} className="visually-hidden" id="audio" type="file"
                accept=".mp3,.m4a,.mp4,.wav,.flac,.aac,.ogg,.webm,.mkv,.aiff"
                disabled={active || busy} onChange={(event) => setAudio(event.target.files?.[0] ?? null)} />
              {audio ? <FileAudio size={25} /> : <UploadCloud size={26} />}
              <span><strong>{audio?.name ?? 'Choose or drop a file'}</strong>
                <small>{audio ? `${(audio.size / (1024 * 1024)).toFixed(1)} MB` : 'MP3, WAV, MP4 and other common formats'}</small></span>
            </label>
            <div className="lyrics-header">
              <label className="field-label" htmlFor="lyrics">Original lyrics</label>
              <select aria-label="Lyrics language" value={language} disabled={active || busy}
                onChange={(event) => setLanguage(event.target.value as Language)}>
                <option value="ml">Malayalam</option>
                <option value="hi">Hindi</option>
              </select>
            </div>
            <textarea id="lyrics" value={lyrics} disabled={active || busy} rows={7}
              placeholder={language === 'ml' ? 'Paste Malayalam lyrics (മലയാളം)' : 'Paste Hindi lyrics (हिन्दी)'}
              onChange={(event) => setLyrics(event.target.value)} />
            <label className="guide" htmlFor="guide">
              <span>Guide vocal</span><output htmlFor="guide">{guide === 0 ? 'Off' : `${guide}%`}</output>
              <input id="guide" type="range" min={0} max={100} value={guide} disabled={active || busy}
                onChange={(event) => setGuide(Number(event.target.value))} />
            </label>
            <button className="primary generate" type="submit" disabled={!audio || !lyrics.trim() || active || busy}>
              {busy && !job ? <LoaderCircle size={18} className="spin" /> : <AudioLines size={19} />} Create karaoke
            </button>
          </form>
          <section className="panel preview">
            <div className="section-heading"><h2>Preview</h2></div>
            {done && endpoint ? (
              <>
                <video ref={video} className="screen" controls playsInline preload="metadata"
                  aria-label="Karaoke video preview" src={`${endpoint}/download?inline=true`}
                  onTimeUpdate={() => setPlayback(video.current?.currentTime ?? -1)} />
                <div className="ready">
                  <span><CircleCheck size={18} /> {trackName}</span>
                  <a className="primary" href={`${endpoint}/download`}><ArrowDownToLine size={18} /> Download MP4</a>
                </div>
                {job.fake_mode && <p className="muted">Test render with synthetic timing.</p>}
              </>
            ) : (
              <div className="screen placeholder">
                <div className="waveform" aria-hidden="true">
                  {[18, 30, 54, 38, 70, 50, 84, 43, 65, 36, 54, 27, 18].map((height, index) => (
                    <i style={{ height }} key={index} />
                  ))}
                </div>
                <p>{active ? 'Preparing your preview' : 'Your karaoke video will appear here'}</p>
              </div>
            )}
            {active && job && (
              <div className="job-progress" role="status">
                <div><span>{job.stage ? stageLabels[job.stage] ?? job.stage : 'Waiting for worker'}</span><strong>{percent}%</strong></div>
                <progress max={100} value={percent} aria-label="Job progress" />
                <button className="ghost" type="button" disabled={busy} onClick={cancel}><X size={16} /> Cancel job</button>
              </div>
            )}
            {job?.status === 'failed' && (
              <div className="error" role="alert">
                <strong>{job.error?.message ?? 'The job failed.'}</strong>
                {job.error?.hint && <p>{job.error.hint}</p>}
              </div>
            )}
            {job?.status === 'cancelled' && <p className="muted" role="status">Job cancelled.</p>}
          </section>
        </div>
        {done && review && <LyricsEditor lines={review} playback={playback} busy={busy}
          onSeek={(seconds) => { if (video.current) video.current.currentTime = seconds; }} onSave={saveEdits} />}
      </main>
    </>
  );
}
