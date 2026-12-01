import { useState } from 'react';
import { Card, PageHeader, Tabs } from '../components/ui/Card';
import StockKpiStrip from '../components/stock/StockKpiStrip';
import StockExcelMetalView from '../components/stock/StockExcelMetalView';
import StockExcelUpvcView from '../components/stock/StockExcelUpvcView';
import StockSyncView from '../components/stock/StockSyncView';
import type { StockView } from '../lib/stockView';
import { serverHost } from '../lib/serverApi';

type MetalSubCategory = 'all' | 'steel-coil' | 'profile-kanda' | 'gp-sheet';

interface MetalSubTab {
  key: MetalSubCategory;
  label: string;
}

const METAL_SUB_TABS: MetalSubTab[] = [
  { key: 'all', label: 'All Metal Stock' },
  { key: 'steel-coil', label: 'Slit Coils' },
  { key: 'profile-kanda', label: 'Profile / Kanda' },
  { key: 'gp-sheet', label: 'GP Sheets' },
];

/** Metal & Steel section: Slit Coils, Profile / Kanda, and GP Sheets extracted from TOTAL STOCK. */
function MetalSteelView({ initialSub = 'all' }: { initialSub?: MetalSubCategory }) {
  const [subCategory, setSubCategory] = useState<MetalSubCategory>(initialSub);

  return (
    <div className="space-y-4">
      {/* Sub-filter pill navigation */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line/60 pb-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-bold text-muted mr-1">Section:</span>
          {METAL_SUB_TABS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setSubCategory(tab.key)}
              className={`rounded-full px-4 py-1.5 text-xs font-bold transition ${
                subCategory === tab.key
                  ? 'bg-ink text-white shadow-sm'
                  : 'bg-canvas text-muted hover:bg-line/60 hover:text-ink'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      <StockExcelMetalView subCategory={subCategory} />
    </div>
  );
}

const STREAMLINED_TABS = [
  { key: 'steel', label: '🔩 Metal & Steel' },
  { key: 'upvc', label: '🏗️ UPVC Roofing' },
  { key: 'accessories', label: '🧩 Accessories' },
  { key: 'sync', label: '↻ 1-Click Sync & Import' },
];

/** Stock Inventory page: Clean, high-performance UI tailored to DuraSmart’s verified 3-sheet Excel inventory. */
export default function Stock() {
  const [view, setView] = useState<StockView>('steel');

  // Smoothly alias legacy or KPI card navigation keys to the 4 streamlined tabs
  let activeTab: StockView = 'steel';
  let initialMetalSub: MetalSubCategory = 'all';

  if (view === 'steel' || view === 'steel-coil') {
    activeTab = 'steel';
    initialMetalSub = 'steel-coil';
  } else if (view === 'profile' || view === 'profile-kanda') {
    activeTab = 'steel';
    initialMetalSub = 'profile-kanda';
  } else if (view === 'gp' || view === 'gp-sheet') {
    activeTab = 'steel';
    initialMetalSub = 'gp-sheet';
  } else if (view === 'total' || view === 'dashboard') {
    activeTab = 'steel';
    initialMetalSub = 'all';
  } else if (
    view === 'upvc' ||
    view === 'upvc-new' ||
    view === 'upvc-old' ||
    view === 'upvc-waste' ||
    view === 'upvc-total' ||
    view === 'upvc-roofing'
  ) {
    activeTab = 'upvc';
  } else if (view === 'accessories' || view === 'upvc-item') {
    activeTab = 'accessories';
  } else if (view === 'sync') {
    activeTab = 'sync';
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="Stock Inventory"
        subtitle={`Live inventory snapshot synchronized from the approved workbook on ${serverHost()}`}
      />

      {/* KPI figure strip at top */}
      <StockKpiStrip onOpen={(target) => setView(target)} />

      {/* 4 Streamlined Navigation Tabs */}
      <Tabs
        tabs={STREAMLINED_TABS}
        active={activeTab}
        onChange={(key) => setView(key as StockView)}
      />

      <Card>
        {activeTab === 'steel' && <MetalSteelView key={initialMetalSub} initialSub={initialMetalSub} />}

        {activeTab === 'upvc' && (
          <StockExcelUpvcView
            key={view}
            initialSection={
              view === 'upvc-new'
                ? 'new'
                : view === 'upvc-old'
                ? 'old'
                : view === 'upvc-waste'
                ? 'waste'
                : 'ALL'
            }
          />
        )}

        {activeTab === 'accessories' && (
          <StockExcelUpvcView key="accessories" initialSection="items" />
        )}

        {activeTab === 'sync' && <StockSyncView key="sync" />}
      </Card>
    </div>
  );
}
