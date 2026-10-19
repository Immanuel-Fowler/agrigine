'use client';
import dynamic from 'next/dynamic';

// Reads the signed-in session and the account's items, so it renders in the browser only.
const LibraryView = dynamic(() => import('./LibraryView'), { ssr: false, loading: () => <main className="lib"><p className="acct-note">Loading…</p></main> });

export default function LibraryLoader() {
  return <LibraryView />;
}
