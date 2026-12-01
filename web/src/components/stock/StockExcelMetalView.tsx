import { useCallback, useMemo, useState } from 'react';
import { MinusSquare, PlusSquare, Search } from 'lucide-react';
import { EmptyState } from '../ui/Card';
import { LiveSyncBar } from '../ui/LiveSync';
import { readStockSummary, type ServerStockMaterial, type ServerStockSummary } from '../../lib/serverApi';
import { syncKeys, useSyncToken } from '../../lib/syncStore';
import { useResource } from '../../lib/useResource';

type MetalSubCategory = 'all' | 'steel-coil' | 'profile-kanda' | 'gp-sheet';

function parseKg(m: ServerStockMaterial): number {
  const n = Number((m.quantity ?? '0').replace(/,/g, ''));
  return Number.isFinite(n) ? n : 0;
}

function fmtInt(n: number): string {
  return Math.round(n).toLocaleString('en-IN');
}

function fmtMt(kg: number): string {
  return `${(kg / 1000).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} MT`;
}

function finishTint(label: string): { bg: string; dot: string } | null {
  const u = label.toUpperCase();
  if (u.includes('NOVABLUE')) return { bg: 'bg-blue-950/10', dot: '#1e3a8a' };
  if (u.includes('BLUE')) return { bg: 'bg-blue-600/10', dot: '#2563eb' };
  if (u.includes('B.GREEN') || u.includes('GREEN')) return { bg: 'bg-emerald-600/10', dot: '#15803d' };
  if (u.includes('RED')) return { bg: 'bg-red-600/10', dot: '#dc2626' };
  if (u.includes('GREY')) return { bg: 'bg-slate-600/10', dot: '#475569' };
  if (u.includes('BROWN')) return { bg: 'bg-amber-900/10', dot: '#78350f' };
  if (u.includes('ORANGE')) return { bg: 'bg-orange-600/10', dot: '#ea580c' };
  if (u.includes('WHITE')) return { bg: 'bg-slate-200/60', dot: '#94a3b8' };
  return null;
}

interface SectionSpec {
  key: 'steel-coil' | 'profile-kanda' | 'gp-sheet';
  title: string;
  headerBg: string;
  items: ServerStockMaterial[];
}

export default function StockExcelMetalView({
  subCategory,
}: {
  subCategory: MetalSubCategory;
}) {
  const token = useSyncToken(syncKeys.stockImports);
  const fetcher = useCallback(() => readStockSummary(), []);
  const { state, data, error, sync, retry } = useResource<ServerStockSummary>(fetcher, token);

  const [searchTerm, setSearchTerm] = useState('');
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  const toggleGroup = (k: string) =>
    setCollapsed((prev) => ({ ...prev, [k]: !prev[k] }));

  const { sections, totalVisibleCount, totalAllMetalCount, totalVisibleKg } = useMemo(() => {
    const mats = data?.materials ?? [];
    const metalMats = mats.filter(
      (m) =>
        m.status === 'resolved' &&
        (m.categoryKey === 'steel-coil' ||
          m.categoryKey === 'profile-kanda' ||
          m.categoryKey === 'gp-sheet'),
    );

    const q = searchTerm.trim().toLowerCase();
    const matches = (m: ServerStockMaterial) => {
      if (!q) return true;
      return (
        (m.label || '').toLowerCase().includes(q) ||
        (m.company || '').toLowerCase().includes(q) ||
        (m.sourceLabel || '').toLowerCase().includes(q)
      );
    };

    const rawSections: SectionSpec[] = [
      {
        key: 'steel-coil',
        title: 'SLIT COIL',
        headerBg: 'bg-emerald-600',
        items: metalMats.filter((m) => m.categoryKey === 'steel-coil' && matches(m)),
      },
      {
        key: 'profile-kanda',
        title: 'Profile Kanda',
        headerBg: 'bg-teal-600',
        items: metalMats.filter((m) => m.categoryKey === 'profile-kanda' && matches(m)),
      },
      {
        key: 'gp-sheet',
        title: 'GP',
        headerBg: 'bg-blue-600',
        items: metalMats.filter((m) => m.categoryKey === 'gp-sheet' && matches(m)),
      },
    ];

    const filteredSections = rawSections.filter(
      (s) => (subCategory === 'all' || s.key === subCategory) && s.items.length > 0,
    );

    const visCount = filteredSections.reduce((s, sec) => s + sec.items.length, 0);
    const visKg = filteredSections.reduce(
      (s, sec) => s + sec.items.reduce((a, b) => a + parseKg(b), 0),
      0,
    );

    return {
      sections: filteredSections,
      totalVisibleCount: visCount,
      totalAllMetalCount: metalMats.length,
      totalVisibleKg: visKg,
    };
  }, [data, subCategory, searchTerm]);

  if (state === 'loading' && !data) {
    return <p className="py-8 text-center text-xs text-muted">Loading Excel metal snapshot…</p>;
  }

  if (state === 'error' && !data) {
    return (
      <div className="py-6 text-center text-xs text-brand-red">
        {error}{' '}
        <button type="button" onClick={retry} className="font-bold underline">
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative min-w-[260px] flex-1 max-w-md">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search company or size (e.g. JSW, APL, 0.45*1250)…"
            className="input !pl-9 !py-2 text-xs"
          />
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span className="font-semibold text-muted">
            Showing {totalVisibleCount} of {totalAllMetalCount} items
          </span>
          <span className="rounded-lg bg-brand-blue/10 px-3 py-1 font-extrabold text-brand-blue">
            Subtotal: {fmtMt(totalVisibleKg)} ({fmtInt(totalVisibleKg)} kg)
          </span>
        </div>
      </div>

      <LiveSyncBar sync={sync} busy={state === 'loading'} />

      {sections.length === 0 ? (
        <EmptyState
          title="No metal items match"
          hint={searchTerm ? `Nothing matched "${searchTerm}".` : 'No metal rows in the active snapshot.'}
        />
      ) : (
        <div
          className={`grid gap-4 items-start ${
            subCategory === 'all' && sections.length > 1
              ? 'grid-cols-1 lg:grid-cols-3'
              : 'grid-cols-1'
          }`}
        >
          {sections.map((sec) => {
            const secKg = sec.items.reduce((s, m) => s + parseKg(m), 0);
            const grouped = new Map<string, ServerStockMaterial[]>();
            for (const item of sec.items) {
              const comp = (item.company || 'STOCK').trim();
              if (!grouped.has(comp)) grouped.set(comp, []);
              grouped.get(comp)!.push(item);
            }

            return (
              <div
                key={sec.key}
                className="overflow-hidden rounded-xl border border-line bg-white shadow-sm"
              >
                {/* Excel Green/Teal Section Banner */}
                <div className={`flex items-center justify-between px-3.5 py-2.5 text-white ${sec.headerBg}`}>
                  <span className="text-xs font-black uppercase tracking-wider">{sec.title}</span>
                  <span className="text-[11px] font-extrabold">
                    {fmtMt(secKg)} • {fmtInt(secKg)} kg
                  </span>
                </div>

                {/* Dark Column Header */}
                <div className="flex items-center justify-between bg-slate-900 px-3.5 py-1.5 text-[10px] font-extrabold uppercase tracking-wider text-white">
                  <span>COMPANY</span>
                  <span>BAL STOCK (KG)</span>
                </div>

                {/* Company Pivot Groups */}
                <div>
                  {[...grouped.entries()].map(([company, rows]) => {
                    const gKey = `${sec.key}::${company}`;
                    const isCollapsed = !!collapsed[gKey];
                    const subKg = rows.reduce((s, r) => s + parseKg(r), 0);

                    return (
                      <div key={gKey} className="border-t border-slate-700/40">
                        <button
                          type="button"
                          onClick={() => toggleGroup(gKey)}
                          className="flex w-full items-center justify-between bg-[#1E3A5F] px-3 py-2 text-left text-xs font-extrabold text-white transition hover:bg-[#172e4c]"
                        >
                          <span className="flex items-center gap-2">
                            {isCollapsed ? <PlusSquare size={14} /> : <MinusSquare size={14} />}
                            <span>{company}</span>
                          </span>
                          <span className="tabular-nums">{fmtInt(subKg)}</span>
                        </button>

                        {!isCollapsed &&
                          rows.map((r, idx) => {
                            const title = r.label || r.sourceLabel || '—';
                            const tint = finishTint(title);
                            return (
                              <div
                                key={r.itemKey || `${gKey}-${idx}`}
                                className={`flex items-center justify-between border-t border-line/60 px-3.5 py-1.5 text-xs ${
                                  tint ? tint.bg : idx % 2 === 1 ? 'bg-canvas/50' : 'bg-white'
                                }`}
                              >
                                <span className="flex items-center gap-2 font-semibold text-ink">
                                  {tint ? (
                                    <span
                                      className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm"
                                      style={{ backgroundColor: tint.dot }}
                                    />
                                  ) : (
                                    <span className="inline-block w-2.5 shrink-0" />
                                  )}
                                  <span>{title}</span>
                                </span>
                                <span className="font-bold tabular-nums text-ink">
                                  {fmtInt(parseKg(r))}
                                </span>
                              </div>
                            );
                          })}
                      </div>
                    );
                  })}
                </div>

                {/* Grand Total Footer */}
                <div className="flex items-center justify-between bg-slate-950 px-3.5 py-2 text-xs font-black text-white">
                  <span>Grand Total</span>
                  <span className="tabular-nums">{fmtInt(secKg)}</span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
