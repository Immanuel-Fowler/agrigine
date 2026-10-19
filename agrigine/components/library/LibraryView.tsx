'use client';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import {
  deleteReport, deleteTemplate, deleteView, leaveShare, listMyReports, listMyTemplates, listMyViews, publicTemplates, renameView, setTemplatePublic,
  sharedWithMe, templatesSharedWithMe, viewsSharedWithMe,
  type AccountReport, type PublicTemplate, type SavedView, type SharedReport, type SharedTemplate, type SharedView, type ShareKind, type Template,
} from '@/lib/account';
import { CROP_TITLE } from '@/lib/constants';
import { useAuth } from '@/lib/supabase';
import ShareDialog from '../ShareDialog';

type Tab = 'reports' | 'templates' | 'views';
const TABS: { id: Tab; label: string }[] = [{ id: 'reports', label: 'Reports' }, { id: 'templates', label: 'Templates' }, { id: 'views', label: 'Views' }];
const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }) : null);
const site = () => (typeof window === 'undefined' ? '' : window.location.origin);

interface Data {
  uid: string;
  reports: AccountReport[]; sharedReports: SharedReport[];
  templates: Template[]; sharedTemplates: SharedTemplate[]; publicTemplates: PublicTemplate[];
  views: SavedView[]; sharedViews: SharedView[];
}

/**
 * Everything an account keeps and shares: saved reports, report templates (own, shared with you, public) and saved
 * Explore views. Each can be opened, shared with another account, made public (templates) or removed.
 */
export default function LibraryView() {
  const { session, ready } = useAuth();
  const [tab, setTab] = useState<Tab>(() => (typeof window !== 'undefined' && ['reports', 'templates', 'views'].includes(window.location.hash.slice(1)) ? (window.location.hash.slice(1) as Tab) : 'reports'));
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sharing, setSharing] = useState<{ kind: ShareKind; id: string; name: string; link?: string } | null>(null);
  const [reload, setReload] = useState(0);
  const uid = session?.user.id ?? null;
  useEffect(() => {
    if (!uid) return;
    let live = true;
    Promise.all([listMyReports(uid), sharedWithMe(), listMyTemplates(uid), templatesSharedWithMe(), publicTemplates(), listMyViews(uid), viewsSharedWithMe()])
      .then(([reports, sharedReports, templates, sharedTemplates, pub, views, sharedViews]) => live && setData({ uid, reports, sharedReports, templates, sharedTemplates, publicTemplates: pub, views, sharedViews }))
      .catch(e => live && setError((e as Error).message));
    return () => { live = false; };
  }, [uid, reload]);
  const refresh = () => setReload(n => n + 1);
  const act = (fn: () => Promise<unknown>) => fn().then(refresh).catch(e => setError((e as Error).message));
  if (!ready) return <main className="lib"><p className="acct-note">Checking your sign-in…</p></main>;
  if (!session) {
    return (
      <main className="acct">
        <div className="acct-card">
          <h1>Library</h1>
          <p className="acct-lede">Your saved reports, report templates and Explore views, and the ones other accounts shared with you. Sign in to see them.</p>
          <Link className="btn primary" href="/account?next=/library">Sign in to continue</Link>
        </div>
      </main>
    );
  }
  const d = data?.uid === uid ? data : null;
  return (
    <main className="lib">
      <header>
        <h1>Library</h1>
        <p className="lede">Everything you keep in Agrigine and everything shared with you. Share any of it with another account by email; templates can also be made public for everyone.</p>
      </header>
      {error && <p className="acct-error" role="alert">{error}</p>}
      <div className="lib-tabs" role="tablist">
        {TABS.map(t => <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => { setTab(t.id); history.replaceState(null, '', `#${t.id}`); }}>{t.label}{d ? ` · ${t.id === 'reports' ? d.reports.length + d.sharedReports.length : t.id === 'templates' ? d.templates.length + d.sharedTemplates.length : d.views.length + d.sharedViews.length}` : ''}</button>)}
      </div>
      {!d ? <p className="acct-note">Loading…</p> : tab === 'reports' ? (
        <>
          <section className="lib-sec">
            <h2>Your reports <Link href="/reports" className="linkbtn">Open the report builder</Link></h2>
            {!d.reports.length ? <p className="lib-empty">No saved reports yet. Build one in Report and press Save to account.</p> : (
              <div className="lib-grid">
                {d.reports.map(r => (
                  <article key={r.rowId} className="lib-card">
                    <h3>{r.spec.title}</h3>
                    <p>{CROP_TITLE[r.spec.scope.crop]} · {r.spec.scope.places.length} place{r.spec.scope.places.length === 1 ? '' : 's'} · {r.spec.scope.from}–{r.spec.scope.to} · {r.spec.blocks.length} block{r.spec.blocks.length === 1 ? '' : 's'}</p>
                    <p className="meta">Saved {day(r.updatedAt)}</p>
                    <div className="acts">
                      <Link className="btn" href={`/reports?id=${r.spec.id}`}>Open</Link>
                      <button type="button" className="btn" onClick={() => setSharing({ kind: 'report', id: r.rowId, name: r.spec.title })}>Share</button>
                      <button type="button" className="linkbtn danger" onClick={() => window.confirm(`Delete “${r.spec.title}” from your account?`) && act(() => deleteReport(r.rowId))}>Delete</button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
          <section className="lib-sec">
            <h2>Shared with you</h2>
            {!d.sharedReports.length ? <p className="lib-empty">Nothing yet. When someone shares a report with your email, it appears here until the share ends.</p> : (
              <div className="lib-grid">
                {d.sharedReports.map(r => (
                  <article key={r.rowId} className="lib-card">
                    <h3>{r.spec.title}</h3>
                    <p>From {r.from}</p>
                    <p className="meta">Until {day(r.expiresAt)}</p>
                    <div className="acts"><Link className="btn" href="/reports">Open in Report</Link></div>
                  </article>
                ))}
              </div>
            )}
          </section>
        </>
      ) : tab === 'templates' ? (
        <>
          <section className="lib-sec">
            <h2>Your templates</h2>
            {!d.templates.length ? <p className="lib-empty">No templates yet. In Report, press “Save as template” to keep a block layout for reuse or sharing.</p> : (
              <div className="lib-grid">
                {d.templates.map(t => (
                  <article key={t.id} className="lib-card">
                    <h3>{t.name} {t.is_public && <span className="pill-pub">Public</span>}</h3>
                    {t.blurb && <p>{t.blurb}</p>}
                    <p className="meta">{CROP_TITLE[t.crop]} · {t.blocks.length} block{t.blocks.length === 1 ? '' : 's'} · {day(t.updated_at)}</p>
                    <div className="acts">
                      <Link className="btn" href={`/reports?tpl=${t.id}`}>Use</Link>
                      <button type="button" className="btn" onClick={() => setSharing({ kind: 'template', id: t.id, name: t.name, link: t.is_public ? `${site()}/reports?tpl=${t.id}` : undefined })}>Share</button>
                      <button type="button" className="linkbtn" onClick={() => act(() => setTemplatePublic(t.id, !t.is_public))}>{t.is_public ? 'Make private' : 'Make public'}</button>
                      <button type="button" className="linkbtn danger" onClick={() => window.confirm(`Delete the template “${t.name}”?`) && act(() => deleteTemplate(t.id))}>Delete</button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
          <section className="lib-sec">
            <h2>Shared with you</h2>
            {!d.sharedTemplates.length ? <p className="lib-empty">Nothing yet.</p> : (
              <div className="lib-grid">
                {d.sharedTemplates.map(t => (
                  <article key={t.id} className="lib-card">
                    <h3>{t.name}</h3>
                    {t.blurb && <p>{t.blurb}</p>}
                    <p className="meta">From {t.from} · {CROP_TITLE[t.crop]} · {t.blocks.length} blocks{t.expiresAt ? ` · until ${day(t.expiresAt)}` : ''}</p>
                    <div className="acts">
                      <Link className="btn" href={`/reports?tpl=${t.id}`}>Use</Link>
                      <button type="button" className="linkbtn" onClick={() => act(() => leaveShare('template', t.id, d.uid))}>Remove from my library</button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
          <section className="lib-sec">
            <h2>Public templates</h2>
            {!d.publicTemplates.length ? <p className="lib-empty">None published yet. Make one of yours public and it shows up here for everyone.</p> : (
              <div className="lib-grid">
                {d.publicTemplates.map(t => (
                  <article key={t.id} className="lib-card">
                    <h3>{t.name}</h3>
                    {t.blurb && <p>{t.blurb}</p>}
                    <p className="meta">By {t.author} · {CROP_TITLE[t.crop]} · {t.blocks.length} blocks · {day(t.updatedAt)}</p>
                    <div className="acts"><Link className="btn" href={`/reports?tpl=${t.id}`}>Use</Link></div>
                  </article>
                ))}
              </div>
            )}
          </section>
        </>
      ) : (
        <>
          <section className="lib-sec">
            <h2>Your views <Link href="/" className="linkbtn">Open Explore</Link></h2>
            <p className="acct-note">A view is everything Explore shows: layer, crop, date, filters, states and camera. Save one from the “Save view” button on Explore.</p>
            {!d.views.length ? <p className="lib-empty">No saved views yet.</p> : (
              <div className="lib-grid">
                {d.views.map(v => <ViewCard key={v.id} id={v.id} name={v.name} search={v.search} meta={`Saved ${day(v.updated_at)}`} mine onShare={() => setSharing({ kind: 'view', id: v.id, name: v.name, link: `${site()}/?${v.search}` })} onRename={name => act(() => renameView(v.id, name))} onRemove={() => window.confirm(`Delete the view “${v.name}”?`) && act(() => deleteView(v.id))} />)}
              </div>
            )}
          </section>
          <section className="lib-sec">
            <h2>Shared with you</h2>
            {!d.sharedViews.length ? <p className="lib-empty">Nothing yet.</p> : (
              <div className="lib-grid">
                {d.sharedViews.map(v => <ViewCard key={v.id} id={v.id} name={v.name} search={v.search} meta={`From ${v.from}${v.expiresAt ? ` · until ${day(v.expiresAt)}` : ''}`} onRemove={() => act(() => leaveShare('view', v.id, d.uid))} />)}
              </div>
            )}
          </section>
        </>
      )}
      {sharing && <ShareDialog kind={sharing.kind} id={sharing.id} name={sharing.name} link={sharing.link} onClose={() => { setSharing(null); refresh(); }} />}
    </main>
  );
}

/** What a view shows, read from its URL parameters, so the card says something before it is opened. */
function describe(search: string) {
  const q = new URLSearchParams(search);
  const bits = [q.get('layer') ?? '', q.get('crop') ? CROP_TITLE[q.get('crop') as keyof typeof CROP_TITLE] ?? '' : '', q.get('date') ?? '', q.get('states') ? `${q.get('states')!.split(',').length} states` : '', q.get('where') ? `${q.get('where')!.split('|').length} filter rule${q.get('where')!.includes('|') ? 's' : ''}` : '', q.get('county') ? `county ${q.get('county')}` : q.get('state') ? q.get('state') : ''];
  return bits.filter(Boolean).join(' · ');
}

function ViewCard({ id, name, search, meta, mine, onShare, onRename, onRemove }: { id: string; name: string; search: string; meta: string; mine?: boolean; onShare?: () => void; onRename?: (name: string) => void; onRemove: () => void }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(name);
  return (
    <article className="lib-card" data-id={id}>
      {editing ? (
        <form className="lib-form" onSubmit={e => { e.preventDefault(); onRename?.(draft); setEditing(false); }}>
          <label className="rb-field"><span>Name</span><input value={draft} maxLength={80} onChange={e => setDraft(e.target.value)} autoFocus /></label>
          <button type="submit" className="btn primary">Save</button><button type="button" className="btn" onClick={() => setEditing(false)}>Cancel</button>
        </form>
      ) : <h3>{name}</h3>}
      <p>{describe(search)}</p>
      <p className="meta">{meta}</p>
      <div className="acts">
        <Link className="btn" href={`/?${search}`}>Open</Link>
        {onShare && <button type="button" className="btn" onClick={onShare}>Share</button>}
        {mine && <button type="button" className="linkbtn" onClick={() => setEditing(true)}>Rename</button>}
        <button type="button" className="linkbtn danger" onClick={onRemove}>{mine ? 'Delete' : 'Remove from my library'}</button>
      </div>
    </article>
  );
}
