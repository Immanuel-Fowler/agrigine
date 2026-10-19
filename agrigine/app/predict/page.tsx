import type { Metadata } from 'next';
import Link from 'next/link';
import { Suspense } from 'react';
import PredictDateNote from '@/components/PredictDateNote';
import FarmPredictLoader from '@/components/predict/FarmPredictLoader';
import ModelCards from '@/components/predict/ModelCards';
import RequireSignIn from '@/components/account/RequireSignIn';
import TopBar from '@/components/TopBar';

export const metadata: Metadata = { title: 'Predict' };

export default function PredictPage() {
  return (
    <div className="page">
      <TopBar active="predict" />
      <RequireSignIn page="/predict" title="Predict" why="Set your farm's location, build simple models from your own yields, and save them to your account to see their predictions in Explore and in reports. Farms and models live in your account, so sign in first.">
      <main className="predict">
        <header className="predict-head">
          <p className="eyebrow">Experimental · tested on years the models never saw</p>
          <h1>Predict</h1>
          <Suspense fallback={null}><PredictDateNote /></Suspense>
          <p className="predict-lede">The seasons of 2026–2028 are predicted for every county: yields on their trend with a range, planted acres and production, the season&apos;s temperature on its warming trend, rain as a range, freeze dates and the safe planting date. Drag the date dial past 2025 in <Link href="/?date=2026-07-15">Explore</Link> and everything you see is marked Predicted. These are the models behind it and how each one scored.</p>
        </header>

        <FarmPredictLoader />

        <h2 className="predict-sub">What Agrigine predicts for every county</h2>
        <ModelCards />

        <section className="predict-how">
          <h2>How the predictions are made and checked</h2>
          <ul>
            <li><b>Tested on unseen years.</b> Each of 2016–2025 was predicted using only earlier seasons; the scores above come from that.</li>
            <li><b>The simplest method that works.</b> A model serves only where it beat a named baseline (the county’s own average, last year’s value, the flat mean) by 5% on those years; otherwise the baseline is shown and labeled. Weather years ahead can’t be known, so the day-by-day layers past 2025 show the county’s normal for the date.</li>
            <li><b>Pre-run, not live.</b> Every prediction starts from the last day of data (Dec 31, 2025), so they are computed once and served as files: instant, and free. They re-run when new data arrives.</li>
          </ul>
          <p>The code behind every number is in the repo’s <code>models/</code> folder, one folder per model with its card; every score, with the previous runs, is in <code>BENCHMARKS.md</code>.</p>
        </section>

        <p className="predict-credits">
          Data: USDA NASS (this product uses the NASS API but is not endorsed or certified by NASS), U.S. Drought Monitor (National Drought Mitigation Center, USDA and NOAA), NOAA ACIS and Storm Events, NASA POWER, MODIS and GIBS imagery, USDA NRCS SSURGO, USDA RMA Cause of Loss, and the U.S. Census Bureau.
        </p>
      </main>
      </RequireSignIn>
    </div>
  );
}
