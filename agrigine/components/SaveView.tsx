'use client';
import Link from 'next/link';
import { useState, type FormEvent } from 'react';
import { saveView } from '@/lib/account';
import { toSearch } from '@/lib/state';
import { useAuth } from '@/lib/supabase';
import { useExplorer } from './explorer-context';

/** Saves the current Explore view (its URL parameters) to the account with a name, to reopen or share from the Library. */
export default function SaveView() {
  const { s } = useExplorer();
  const { session } = useAuth();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await saveView(name, toSearch(s));
      setMsg('Saved to your Library.'); setName('');
      setTimeout(() => { setOpen(false); setMsg(null); }, 1200);
    } catch (err) { setMsg((err as Error).message); } finally { setBusy(false); }
  };
  return (
    <div className="saveview">
      <button type="button" className="seg-btn" aria-expanded={open} onClick={() => setOpen(o => !o)} title="Save this view to your Library">Save view</button>
      {open && (
        <div className="saveview-pop" role="dialog" aria-label="Save this view">
          {!session ? (
            <p className="hint"><Link href={`/account?next=/${toSearch(s) ? `?${toSearch(s)}` : ''}`}>Sign in</Link> to save views to your Library.</p>
          ) : (
            <form onSubmit={save} className="acct-form">
              <label className="rb-field"><span>Name this view</span><input autoFocus value={name} maxLength={80} placeholder="e.g. Corn Belt, July 2012, drought" onChange={e => setName(e.target.value)} /></label>
              <p className="hint">Saves the layer, crop, date, filters, states and camera as they are now.</p>
              <div className="acct-actions">
                <button type="submit" className="btn primary" disabled={busy || !name.trim()}>{busy ? 'Saving…' : 'Save'}</button>
                <Link className="btn" href="/library#views">Open Library</Link>
              </div>
              {msg && <p className="acct-note" role="status">{msg}</p>}
            </form>
          )}
        </div>
      )}
    </div>
  );
}
