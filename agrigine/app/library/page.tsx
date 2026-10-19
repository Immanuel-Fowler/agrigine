import type { Metadata } from 'next';
import TopBar from '@/components/TopBar';
import LibraryLoader from '@/components/library/LibraryLoader';

export const metadata: Metadata = { title: 'Library' };

export default function LibraryPage() {
  return (
    <div className="page">
      <TopBar active="library" />
      <LibraryLoader />
    </div>
  );
}
