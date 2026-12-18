import { Filter, Link as LinkIcon, MapPin, RefreshCw, Search, Sparkles, X } from 'lucide-react';
import { FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAnnounce } from '../components/Announcer';
import { useShortcutAction } from '../lib/KeyboardShortcutsContext';
import JobCard from '../components/JobCard';
import { Job, jobs as demoJobs } from '../data/jobs';
import { apiFeedRefresh, apiFeedStatus, apiSearchJobs, FeedStatus } from '../lib/api';

const PAGE_SIZE = 20;

/** Used only when the server cannot be reached: filter the demo jobs saved in the app. */
function matches(j: Job, q: string, loc: string, types: string[]): boolean {
  const haystack = `${j.title} ${j.company} ${j.skills.join(' ')} ${j.summary}`.toLowerCase();
  const okQuery = q.toLowerCase().split(/\s+/).filter(Boolean).every((word) => haystack.includes(word));
  const okLoc = !loc.trim() || j.location.toLowerCase().includes(loc.trim().toLowerCase());
  const okType = types.length === 0 || types.includes(j.type);
  return okQuery && okLoc && okType;
}

export default function Jobs() {
  const announce = useAnnounce();
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState(params.get('query') || '');
  const [loc, setLoc] = useState('');
  const [types, setTypes] = useState<string[]>([]);
  const [items, setItems] = useState<Job[]>(demoJobs);
  const [total, setTotal] = useState(demoJobs.length);
  const [page, setPage] = useState(1);
  const [typeOptions, setTypeOptions] = useState<string[]>(() => Array.from(new Set(demoJobs.map((j) => j.type))));
  const [loading, setLoading] = useState(false);
  const [offline, setOffline] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [feed, setFeed] = useState<FeedStatus | null>(null);
  const [feedBusy, setFeedBusy] = useState(false);
  const resultsRef = useRef<HTMLHeadingElement>(null);
  const latest = useRef(0);

  // Search on the server. Only the newest request may update the list, so slow replies cannot overwrite fresh ones.
  const load = useCallback(
    async (nextPage: number, append: boolean): Promise<number> => {
      const id = ++latest.current;
      setLoading(true);
      try {
        const res = await apiSearchJobs({ q: q.trim(), location: loc.trim(), types, page: nextPage, pageSize: PAGE_SIZE });
        if (id !== latest.current) return -1;
        setItems((cur) => (append ? [...cur, ...res.items] : res.items));
        setTotal(res.total);
        setPage(res.page);
        setTypeOptions((cur) => (res.types.length ? res.types : cur));
        setOffline(false);
        return res.total;
      } catch {
        if (id !== latest.current) return -1;
        const local = demoJobs.filter((j) => matches(j, q, loc, types));
        setItems(local);
        setTotal(local.length);
        setPage(1);
        setOffline(true);
        return local.length;
      } finally {
        if (id === latest.current) setLoading(false);
      }
    },
    [q, loc, types],
  );

  useEffect(() => {
    const timer = setTimeout(() => void load(1, false), 300);
    return () => clearTimeout(timer);
  }, [load]);

  useEffect(() => { setQ(params.get('query') || ''); }, [params]);
  useEffect(() => { void apiFeedStatus().then(setFeed).catch(() => undefined); }, []);
  useShortcutAction('search', () => document.getElementById('job-search')?.focus());

  const countText = `${total} ${total === 1 ? 'job' : 'jobs'}`;

  const onSearch = async (e: FormEvent) => {
    e.preventDefault();
    if (q.trim()) setParams({ query: q.trim() });
    else setParams({});
    const found = await load(1, false);
    if (found >= 0) announce(`${found} ${found === 1 ? 'job' : 'jobs'} found.`);
    resultsRef.current?.focus();
  };

  const loadMore = async () => {
    const found = await load(page + 1, true);
    if (found >= 0) announce('More jobs loaded.');
  };

  const refreshFeed = async () => {
    setFeedBusy(true);
    try {
      const result = await apiFeedRefresh();
      setFeed(result);
      announce(result.refreshed ? `Job listings refreshed. ${result.added ?? 0} new listings.` : 'Listings were refreshed recently. Showing the saved jobs.');
      if (result.refreshed) await load(1, false);
    } catch (err) {
      announce(err instanceof Error ? err.message : 'The job feed could not be refreshed.', 'assertive');
    } finally {
      setFeedBusy(false);
    }
  };

  const toggleType = (t: string) => setTypes((cur) => (cur.includes(t) ? cur.filter((x) => x !== t) : [...cur, t]));
  const clearAll = () => {
    setQ('');
    setLoc('');
    setTypes([]);
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <p className="eyebrow">Discover</p>
          <h1>Find a job that makes sense.</h1>
          <p className="page-sub">Search a calmer job list. Open any result to see it through Job Lens.</p>
        </div>
        <Link className="btn secondary" to="/jobs/import">
          <LinkIcon size={16} /> Import job
        </Link>
      </div>

      <form className="search-panel" role="search" onSubmit={(e) => void onSearch(e)}>
        <div className="search-field">
          <Search />
          <label htmlFor="job-search">What kind of work are you looking for?</label>
          <input id="job-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Data Analyst" />
        </div>
        <div className="search-field">
          <MapPin />
          <label htmlFor="location">Where?</label>
          <input id="location" value={loc} onChange={(e) => setLoc(e.target.value)} placeholder="e.g. Mumbai" />
        </div>
        <button className="btn primary search-btn" type="submit">
          <Search size={17} /> Search jobs
        </button>
      </form>

      <div className="results-head">
        <div>
          <h2 className="results-count" tabIndex={-1} ref={resultsRef} role="status">
            <strong>{countText}</strong>
            <span> {feed?.enabled ? 'from approved sources' : 'from approved demo sources'}</span>
          </h2>
        </div>
        <button type="button" className="filter-btn" aria-expanded={filtersOpen} aria-controls="job-filters" onClick={() => setFiltersOpen((o) => !o)}>
          <Filter size={16} /> Simple filters{types.length > 0 ? ` (${types.length})` : ''}
        </button>
      </div>

      {offline && <p className="page-sub" role="status">The server could not be reached, so these are the demo jobs saved in this app.</p>}

      {filtersOpen && (
        <fieldset id="job-filters" className="filter-panel">
          <legend>Job type</legend>
          {typeOptions.map((t) => (
            <label key={t} className="check-row">
              <input type="checkbox" checked={types.includes(t)} onChange={() => toggleType(t)} /> {t}
            </label>
          ))}
        </fieldset>
      )}

      {items.length ? (
        <>
          <div className="jobs-list">
            {items.map((j) => (
              <JobCard key={j.id} job={j} />
            ))}
          </div>
          {items.length < total && (
            <button type="button" className="btn secondary load-more" disabled={loading} onClick={() => void loadMore()}>
              {loading ? 'Loading…' : `Load more jobs (${total - items.length} remaining)`}
            </button>
          )}
        </>
      ) : (
        <div className="empty-state">
          <div>
            <Search />
          </div>
          <h2>No jobs found</h2>
          <p>Try a broader role or location.</p>
          <button className="btn secondary" onClick={clearAll}>
            <X size={16} /> Clear search
          </button>
        </div>
      )}

      <div className="source-note">
        <Sparkles size={16} />
        <span>
          <strong>Why these jobs?</strong>{' '}
          {feed?.enabled ? (
            <>
              Demo jobs plus listings from{' '}
              <a href={feed.sourceUrl} target="_blank" rel="noopener noreferrer">{feed.source}</a>
              {feed.lastSyncedAt ? `, last updated ${new Date(feed.lastSyncedAt).toLocaleString()}` : ''}. Every listing links back to its source, and you apply on the employer's own site through the Application Kit.
            </>
          ) : (
            <>This build uses seeded demo jobs. A live feed from an approved source can be switched on by the person running the server.</>
          )}
        </span>
        {feed?.enabled && (
          <button type="button" className="btn secondary" disabled={feedBusy} onClick={() => void refreshFeed()}>
            <RefreshCw size={15} /> {feedBusy ? 'Refreshing…' : 'Refresh listings'}
          </button>
        )}
      </div>
    </div>
  );
}
