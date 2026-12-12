import {
  ArrowDownToLine, AudioLines, CircleAlert, CircleCheck, FileAudio,
  LoaderCircle, Plus, ScanLine, UploadCloud, X, ArrowUpRight, Mic2, Music2, FileText, ArrowRight,
} from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ApiError, jobPath, request, type Job, type Language, type LyricsLine, type Word, type WordEdit } from './api';

const STORAGE_KEY = 'karaoke-forge-job';
const stageLabels: Record<string, string> = {
  download: 'Downloading from YouTube',
  asr_assist: 'Extracting lyrics from vocals',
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
  const [sourceMode, setSourceMode] = useState<'youtube' | 'upload'>('youtube');
  const [sourceUrl, setSourceUrl] = useState('');
  const [autoLyrics, setAutoLyrics] = useState(true);
  const [lyrics, setLyrics] = useState('');
  const [language, setLanguage] = useState<Language>('ml');
  const [guide, setGuide] = useState(0);
  const [jobId, setJobId] = useState(previousJob);
  const [job, setJob] = useState<Job | null>(null);
  const [draftText, setDraftText] = useState('');
  const [draftWarning, setDraftWarning] = useState('');
  const [draftLoaded, setDraftLoaded] = useState(false);
  const [review, setReview] = useState<LyricsLine[] | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [playback, setPlayback] = useState(-1);
  const [showEditor, setShowEditor] = useState(false);
  const [lyricsFilename, setLyricsFilename] = useState('');
  const fileInput = useRef<HTMLInputElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const active = isActive(job);
  const done = job?.status === 'done';
  const needsReview = job?.status === 'review';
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

  useEffect(() => {
    if (!endpoint || !needsReview) { setDraftLoaded(false); return; }
    const controller = new AbortController();
    request<{ lyrics: string; warning: string | null }>(`${endpoint}/draft`, { signal: controller.signal })
      .then((draft) => { if (!controller.signal.aborted) { setDraftText(draft.lyrics); setDraftWarning(draft.warning ?? ''); setDraftLoaded(true); } })
      .catch((failure: unknown) => { if (!controller.signal.aborted) setError(errorText(failure)); });
    return () => controller.abort();
  }, [endpoint, needsReview]);

  async function approveDraft() {
    if (!endpoint) return;
    setBusy(true);
    setError('');
    try {
      setJob(await request<Job>(`${endpoint}/draft/approve`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lyrics: draftText }),
      }));
    } catch (failure) { setError(errorText(failure)); }
    finally { setBusy(false); }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if ((sourceMode === 'upload' ? !audio : !sourceUrl.trim()) || (!autoLyrics && !lyrics.trim())) return;
    setError('');
    setBusy(true);
    const form = new FormData();
    if (sourceMode === 'upload' && audio) form.set('audio', audio);
    else form.set('source_url', sourceUrl.trim());
    form.set('auto_lyrics', String(autoLyrics));
    if (!autoLyrics) form.set('lyrics', lyrics);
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
    setSourceUrl('');
    setLyrics('');
    setLyricsFilename('');
    setShowEditor(false);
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

  function selectMedia(file: File | null) {
    if (file && file.size === 0) { setError('This file is empty. Choose another track.'); return; }
    setAudio(file);
    setError('');
  }

  async function importLyrics(file?: File) {
    if (!file) return;
    try {
      if (file.size > 256 * 1024) throw new Error('Choose a lyrics text file smaller than 256 KB.');
      const text = await file.text();
      if (!text.trim()) throw new Error('The lyrics file is empty.');
      setLyrics(text);
      setLyricsFilename(file.name);
      setError('');
    } catch (failure) { setError(errorText(failure)); }
  }

  const percent = Math.min(100, Math.max(0, Math.round((job?.progress ?? 0) * 100)));
  const trackName = job?.filename ?? 'Karaoke video';

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon"><AudioLines size={23} /></div>
          <span>karaoke<span className="brand-light">forge</span><span className="brand-dot">.</span></span>
        </div>
        <span className="header-note">A little space for your sound.</span>
        {job && !active && <button type="button" className="ghost new-track" onClick={clear}><Plus size={17} /> New track</button>}
      </header>
      <main className="shell">
        <div className="intro">
          <div className="eyebrow"><span /> YOUR TRACK. EVERY LAYER.</div>
          <h1>One song.<br /><span>All the possibilities.</span></h1>
          <p>Paste a link. Pull the vocals. Find the lyrics.<br className="desktop-break" /> Turn your audio or video into something you can sing to.</p>
          <div className="intro-tags"><span><Mic2 size={14} /> Isolated vocals</span><span><Music2 size={14} /> Instrumental</span><span><FileText size={14} /> Lyrics & karaoke</span></div>
        </div>
        {error && <p className="error global-error" role="alert">{error}</p>}
        <div className="workspace">
          <form className="panel setup" onSubmit={submit}>
            <div className="section-heading"><h2><span className="step-number">01</span> Add your track</h2><span className="small-label">START HERE</span></div>
            <div className="source-tabs" role="group" aria-label="Track source">
              <button type="button" aria-pressed={sourceMode === 'youtube'} disabled={active || busy} onClick={() => setSourceMode('youtube')}>YouTube link</button>
              <button type="button" aria-pressed={sourceMode === 'upload'} disabled={active || busy} onClick={() => setSourceMode('upload')}>Upload a file</button>
            </div>
            {sourceMode === 'youtube' ? <div className="youtube-input">
              <label className="field-label" htmlFor="youtube-url">YouTube video link</label>
              <input id="youtube-url" type="url" required maxLength={2048} placeholder="https://youtu.be/…" value={sourceUrl}
                disabled={active || busy} onChange={(event) => setSourceUrl(event.target.value)} />
              <p className="field-hint">We’ll download the audio and turn it into karaoke. No separate upload needed.</p>
            </div> : <>
            <label className="field-label" htmlFor="audio">Audio or video</label>
            <label
              className={`dropzone${dragging ? ' dragging' : ''}${audio ? ' has-file' : ''}`}
              htmlFor="audio"
              onDragOver={(event) => { event.preventDefault(); if (!active && !busy) setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                if (!active && !busy && event.dataTransfer.files[0]) selectMedia(event.dataTransfer.files[0]);
              }}
            >
              <input ref={fileInput} className="visually-hidden" id="audio" type="file"
                accept=".mp3,.m4a,.mp4,.wav,.flac,.aac,.ogg,.webm,.mkv,.aiff"
                disabled={active || busy} onChange={(event) => selectMedia(event.target.files?.[0] ?? null)} />
              {audio ? <FileAudio size={25} /> : <UploadCloud size={26} />}
              <span><strong>{audio?.name ?? 'Drop your track here'}</strong>
                <small>{audio ? `${(audio.size / (1024 * 1024)).toFixed(1)} MB` : 'or click to browse · MP4, MP3, WAV & more'}</small></span>
            </label>
            </>}
            <div className="lyrics-header">
              <label className="field-label" htmlFor="song-language">Song language</label>
              <select id="song-language" aria-label="Song language" value={language} disabled={active || busy}
                onChange={(event) => setLanguage(event.target.value as Language)}>
                <option value="ml">Malayalam</option>
                <option value="hi">Hindi</option>
                <option value="en">English</option>
              </select>
            </div>
            <label className="auto-lyrics">
              <input type="checkbox" checked={autoLyrics} disabled={active || busy} onChange={(event) => setAutoLyrics(event.target.checked)} />
              <span><strong>Extract lyrics automatically</strong><small>Listen to the vocals and create lyrics in English letters.</small></span>
            </label>
            {autoLyrics ? <p className="transcription-note">Singing can be tricky to transcribe. You’ll review and approve the words before we create your video.</p> : <>
            <label className="field-label" htmlFor="lyrics">Your lyrics</label>
            <textarea id="lyrics" value={lyrics} disabled={active || busy} rows={5}
              placeholder={language === 'ml' ? 'Paste Malayalam lyrics (മലയാളം)' : language === 'hi' ? 'Paste Hindi lyrics (हिन्दी)' : 'Paste English lyrics'}
              onChange={(event) => { setLyrics(event.target.value); setLyricsFilename(''); }} />
            <div className="lyrics-file-row">
              <span className="field-hint">Use the original script, one line at a time.</span>
              <label className="text-upload"><FileText size={14} /> Upload .txt
                <input className="visually-hidden" type="file" accept=".txt,text/plain" disabled={active || busy}
                  onChange={(event) => { void importLyrics(event.target.files?.[0]); event.target.value = ''; }} />
              </label>
            </div>
            {lyricsFilename && <p className="field-hint imported">Loaded {lyricsFilename}</p>}
            </>}
            <details className="options"><summary>Karaoke options <Plus size={14} /></summary>
            <label className="guide" htmlFor="guide">
              <span>Guide vocal</span><output htmlFor="guide">{guide === 0 ? 'Off' : `${guide}%`}</output>
              <input id="guide" type="range" min={0} max={100} value={guide} disabled={active || busy}
                onChange={(event) => setGuide(Number(event.target.value))} />
            </label>
            </details>
            <button className="primary generate" type="submit" disabled={(sourceMode === 'upload' ? !audio : !sourceUrl.trim()) || (!autoLyrics && !lyrics.trim()) || active || busy}>
              {busy ? <LoaderCircle size={18} className="spin" /> : <AudioLines size={19} />} {busy ? 'Working…' : active ? 'Processing your track…' : 'Create my karaoke'} {!busy && !active && <ArrowRight size={18} />}
            </button>
            <p className="form-note">Vocals, instrumental, lyrics and a karaoke video.</p>
          </form>
          <section className="panel preview">
            <div className="section-heading"><h2><span className="step-number">02</span> Your studio</h2><span className={`status-badge${done ? ' complete' : ''}`}><span />{done ? 'Ready to play' : needsReview ? 'Review lyrics' : active ? 'Processing' : 'Ready when you are'}</span></div>
            {needsReview ? (
              <div className="draft-review">
                <h3>Check the lyrics before we continue</h3>
                <p>Correct any missed or misheard words, one line at a time. Use the original song script: Malayalam for Malayalam, Devanagari for Hindi, or English for English. The final video displays English letters.</p>
                {draftWarning && <p className="error" role="status">The extracted draft needs correction: {draftWarning}</p>}
                <label className="field-label" htmlFor="draft-lyrics">Extracted lyrics</label>
                <textarea id="draft-lyrics" rows={12} value={draftText} disabled={busy || !draftLoaded}
                  placeholder={draftLoaded ? 'No words were detected. Paste or type the lyrics here.' : 'Loading extracted lyrics…'}
                  onChange={(event) => setDraftText(event.target.value)} />
                <div className="editor-actions">
                  <button className="ghost" type="button" disabled={busy} onClick={cancel}>Reject lyrics and cancel</button>
                  <button className="primary" type="button" disabled={busy || !draftLoaded || !draftText.trim()} onClick={approveDraft}>Approve and create karaoke</button>
                </div>
                <p>Your audio tracks are saved. Approval continues with alignment and rendering.</p>
              </div>
            ) : done && endpoint ? (
              <>
                <div className="result-heading"><CircleCheck size={18} /><span>{trackName}</span></div>
                <div className="stem-list">
                  {([{ id: 'vocals', label: 'Vocals', description: 'Just the voice. Every note.', icon: Mic2 },
                     { id: 'instrumental', label: 'Instrumental', description: 'All the music. No vocals.', icon: Music2 }] as const).map(({ id, label, description, icon: Icon }) => (
                    <div className="stem" key={id}>
                      <div className={`stem-icon ${id}`}><Icon size={20} /></div>
                      <div className="stem-title"><h3>{label}</h3><p>{description}</p></div>
                      <a className="icon-download" href={`${endpoint}/files/${id}`} aria-label={`Download ${label.toLowerCase()} WAV`} title="Download WAV"><ArrowDownToLine size={18} /></a>
                      <audio controls preload="metadata" aria-label={`${label} preview`} src={`${endpoint}/files/${id}?inline=true`}
                        onPlay={(event) => {
                          const current = event.currentTarget;
                          current.closest('main')?.querySelectorAll<HTMLMediaElement>('audio, video').forEach((media) => { if (media !== current) media.pause(); });
                        }} />
                    </div>
                  ))}
                </div>
                <div className="lyrics-result"><div className="stem-icon lyrics-icon"><FileText size={20} /></div><div className="stem-title"><h3>Lyrics</h3><p>Source-language lyrics, ready to keep.</p></div><a className="icon-download" href={`${endpoint}/files/lyrics`} aria-label="Download lyrics TXT" title="Download TXT"><ArrowDownToLine size={18} /></a></div>
                <div className="video-heading"><h3>The karaoke cut</h3><span>MP4 · WITH LYRICS</span></div>
                <video ref={video} className="screen" controls playsInline preload="metadata"
                  onPlay={(event) => event.currentTarget.closest('main')?.querySelectorAll('audio').forEach((media) => media.pause())}
                  aria-label="Karaoke video preview" src={`${endpoint}/download?inline=true`}
                  onTimeUpdate={() => setPlayback(video.current?.currentTime ?? -1)} />
                <div className="ready">
                  <a className="text-link" href={`${endpoint}/files/subtitles`}>Download subtitles <ArrowUpRight size={14} /></a>
                  <a className="primary" href={`${endpoint}/download`}><ArrowDownToLine size={18} /> Download MP4</a>
                </div>
                {job.auto_lyrics && <p className="muted">Lyrics were transcribed automatically. Use “Fine-tune your lyrics” below to correct any spelling or timing.</p>}
                {job.fake_mode && <p className="muted">Test render with synthetic timing.</p>}
              </>
            ) : (
              <div className={`empty-studio${active ? ' processing' : ''}`}>
                <div className="studio-art" aria-hidden="true">
                  <div className="orbit orbit-one" /><div className="orbit orbit-two" />
                  <div className="waveform">
                    {[12, 22, 38, 27, 57, 76, 45, 92, 62, 38, 68, 47, 29, 44, 22, 15, 8].map((height, index) => (
                      <i style={{ height, animationDelay: `${index * 60}ms` }} key={index} />
                    ))}
                  </div>
                  <span className="art-chip chip-vocals"><Mic2 size={14} /> Vocals</span>
                  <span className="art-chip chip-music"><Music2 size={14} /> Instrumental</span>
                </div>
                <h3>{active ? 'Finding every layer.' : 'Good music has layers.'}</h3>
                <p>{active ? 'We’re preparing your tracks and syncing the lyrics. You can leave this page and return to this job.' : 'Paste a YouTube link or upload a track. Your separated audio and karaoke video will land right here.'}</p>
                <div className="output-types"><span>WAV AUDIO</span><span>TXT LYRICS</span><span>MP4 VIDEO</span></div>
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
        {done && review && <section className="review-section">
          <button className="review-toggle" type="button" aria-expanded={showEditor} onClick={() => setShowEditor(!showEditor)}>
            <span><ScanLine size={18} /> Fine-tune your lyrics <small>Spelling, timing & highlights</small></span><Plus size={18} />
          </button>
          {showEditor && <LyricsEditor lines={review} playback={playback} busy={busy}
            onSeek={(seconds) => { if (video.current) { video.current.currentTime = seconds; video.current.scrollIntoView({ behavior: 'smooth', block: 'center' }); } }} onSave={saveEdits} />}
        </section>}
        <footer><span>Made for the way you hear music.</span><span>Malayalam, Hindi & English <span className="footer-dot">·</span> Karaoke Forge</span></footer>
      </main>
    </>
  );
}
