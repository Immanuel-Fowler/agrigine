'use client';
import { useEffect, useState, type ReactNode } from 'react';

export interface PickItem {
  id: string;
  name: string;
  /** One line under the name: who it is for, who shared it, when it was saved. */
  sub: string;
  /** Longer description, shown when present. */
  blurb?: string;
  tag?: string;
  onPick: () => void;
  /** Extra actions on the card: delete, move to account. */
  actions?: { label: string; onClick: () => void; danger?: boolean; title?: string }[];
  current?: boolean;
}
export interface PickSection { title: string; items: PickItem[]; empty?: string }

/** A full-screen chooser: sections of cards (templates, saved reports), with a search box when there are many. */
export default function PickerModal({ title, lede, sections, footer, onClose }: { title: string; lede?: string; sections: PickSection[]; footer?: ReactNode; onClose: () => void }) {
  const [q, setQ] = useState('');
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  const total = sections.reduce((n, s) => n + s.items.length, 0);
  const needle = q.trim().toLowerCase();
  const match = (it: PickItem) => !needle || `${it.name} ${it.sub} ${it.blurb ?? ''} ${it.tag ?? ''}`.toLowerCase().includes(needle);
  return (
    <div className="dlg-back" onClick={onClose} role="presentation">
      <div className="dlg picker" role="dialog" aria-modal="true" aria-labelledby="picker-title" onClick={e => e.stopPropagation()}>
        <div className="dlg-head">
          <div><h2 id="picker-title">{title}</h2>{lede && <p>{lede}</p>}</div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">×</button>
        </div>
        {total > 8 && <input className="picker-search" type="search" placeholder="Search by name" value={q} onChange={e => setQ(e.target.value)} aria-label="Search" autoFocus />}
        <div className="picker-body">
          {sections.map(sec => {
            const items = sec.items.filter(match);
            if (!items.length && (needle || !sec.empty)) return null;
            return (
              <section key={sec.title} className="picker-sec">
                <h3>{sec.title} <small>{sec.items.length}</small></h3>
                {!items.length ? <p className="lib-empty">{sec.empty}</p> : (
                  <div className="picker-grid">
                    {items.map(it => (
                      <div key={it.id} className={`picker-card${it.current ? ' current' : ''}`}>
                        <button type="button" className="picker-pick" onClick={() => { it.onPick(); onClose(); }} title={it.blurb}>
                          <b>{it.name}{it.tag && <span className="pill-pub">{it.tag}</span>}</b>
                          <span>{it.sub}</span>
                          {it.blurb && <em>{it.blurb}</em>}
                        </button>
                        {it.actions && it.actions.length > 0 && (
                          <div className="picker-acts">
                            {it.actions.map(a => <button key={a.label} type="button" className={`linkbtn${a.danger ? ' danger' : ''}`} title={a.title} onClick={a.onClick}>{a.label}</button>)}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>
            );
          })}
        </div>
        {footer && <div className="picker-foot">{footer}</div>}
      </div>
    </div>
  );
}
