'use client';
import { useEffect, useState, type FormEvent } from 'react';
import { endItemShare, listItemShares, shareItem, type ItemShare, type ShareKind } from '@/lib/account';

const DAYS: { value: number | null; label: string }[] = [{ value: 7, label: '7 days' }, { value: 30, label: '30 days' }, { value: 90, label: '90 days' }, { value: 365, label: 'A year' }, { value: null, label: 'No end date' }];
const KIND_NAME: Record<ShareKind, string> = { report: 'report', template: 'template', view: 'view' };
const shortDate = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }) : 'no end date');

/**
 * Share something with another Agrigine account by email: a report (shares always end), a template or a saved view
 * (may have no end date). Lists who it is shared with and lets the owner stop a share. `link` is a plain URL that
 * also opens the item, for people without an account.
 */
export default function ShareDialog({ kind, id, name, link, onClose }: { kind: ShareKind; id: string; name: string; link?: string; onClose: () => void }) {
  const [email, setEmail] = useState('');
  const [days, setDays] = useState<number | null>(kind === 'report' ? 30 : null);
  const [list, setList] = useState<ItemShare[] | null>(null);
  const [msg, setMsg] = useState<{ tone: 'error' | 'ok'; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const reload = () => listItemShares(kind, id).then(setList).catch(e => setMsg({ tone: 'error', text: (e as Error).message }));
  useEffect(() => { reload(); }, [kind, id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  const share = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setMsg(null);
    try {
      const until = await shareItem(kind, id, email.trim(), days);
      setMsg({ tone: 'ok', text: `Shared with ${email.trim()}${until ? ` until ${shortDate(until)}` : ''}.` });
      setEmail(''); reload();
    } catch (err) { setMsg({ tone: 'error', text: (err as Error).message }); } finally { setBusy(false); }
  };
  const stop = async (s: ItemShare) => { try { await endItemShare(kind, s.id); reload(); } catch (err) { setMsg({ tone: 'error', text: (err as Error).message }); } };
  const copy = () => link && navigator.clipboard?.writeText(link).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); }).catch(() => undefined);
  return (
    <div className="dlg-back" onClick={onClose} role="presentation">
      <div className="dlg" role="dialog" aria-modal="true" aria-labelledby="dlg-title" onClick={e => e.stopPropagation()}>
        <div className="dlg-head">
          <div><h2 id="dlg-title">Share “{name}”</h2><p>Other Agrigine accounts see this {KIND_NAME[kind]} in their Library.{kind === 'report' ? ' Report shares always end; the settings stay saved.' : ''}</p></div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">×</button>
        </div>
        <form onSubmit={share} className="dlg-row">
          <label className="rb-field"><span>Their email</span><input type="email" required value={email} placeholder="name@example.com" onChange={e => setEmail(e.target.value)} /></label>
          <label className="rb-field"><span>For</span>
            <select value={days ?? ''} onChange={e => setDays(e.target.value === '' ? null : Number(e.target.value))}>
              {DAYS.filter(d => kind !== 'report' || d.value != null).map(d => <option key={d.label} value={d.value ?? ''}>{d.label}</option>)}
            </select>
          </label>
          <button type="submit" className="btn primary" disabled={busy || !email.trim()}>{busy ? 'Sharing…' : 'Share'}</button>
        </form>
        {msg && <p className={msg.tone === 'error' ? 'acct-error' : 'acct-ok'} role={msg.tone === 'error' ? 'alert' : 'status'}>{msg.text}</p>}
        {list && list.length > 0 && (
          <ul className="dlg-list" aria-label="Shared with">
            {list.map(s => <li key={s.id}><span>{s.email}<small>{s.expiresAt ? `until ${shortDate(s.expiresAt)}` : 'no end date'}</small></span><button type="button" className="linkbtn danger" onClick={() => stop(s)}>Stop sharing</button></li>)}
          </ul>
        )}
        {list && !list.length && <p className="acct-note">Not shared with anyone yet.</p>}
        {link && (
          <div>
            <p className="acct-note" style={{ marginBottom: 6 }}>Anyone with this link can open it, account or not:</p>
            <div className="dlg-link"><code>{link}</code><button type="button" className="btn" onClick={copy}>{copied ? 'Copied' : 'Copy link'}</button></div>
          </div>
        )}
      </div>
    </div>
  );
}
