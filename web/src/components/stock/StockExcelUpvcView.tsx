import { useCallback, useMemo, useState } from 'react';
import { Search } from 'lucide-react';
import { EmptyState } from '../ui/Card';
import { LiveSyncBar } from '../ui/LiveSync';
import {
  readStockSummary,
  readUpvcStock,
  type ServerStockMaterial,
  type ServerStockSummary,
  type ServerUpvcRow,
  type ServerUpvcStock,
} from '../../lib/serverApi';
import { syncKeys, useSyncToken } from '../../lib/syncStore';
import { useResource } from '../../lib/useResource';

type UpvcSectionFilter = 'ALL' | 'new' | 'old' | 'waste' | 'items';

const COLORS = ['ALL', 'BLUE', 'RED', 'BROWN', 'GREEN', 'WHITE', 'GREY'] as const;

function colorHex(colour: string): string {
  switch (colour.toUpperCase()) {
    case 'BLUE':
      return '#2563eb';
    case 'RED':
      return '#dc2626';
    case 'BROWN':
      return '#78350f';
    case 'GREEN':
      return '#16a34a';
    case 'WHITE':
      return '#94a3b8';
    case 'GREY':
      return '#475569';
    case 'ORANGE':
      return '#ea580c';
    default:
      return '#64748b';
  }
}

function fmtInt(n: number): string {
  return Math.round(n).toLocaleString('en-IN');
}

function numVal(v: string | number | null | undefined): number {
  if (typeof v === 'number') return Number.isFinite(v) ? v : 0;
  const n = Number(String(v ?? '0').replace(/,/g, ''));
  return Number.isFinite(n) ? n : 0;
}

function UpvcColourMatrixCard({ colour, rows }: { colour: string; rows: ServerUpvcRow[] }) {
  const hex = colorHex(colour);
  const totalPcs = rows.reduce((s, r) => s + numVal(r.pieces), 0);

  return (
    <div className="overflow-hidden rounded-xl border border-line bg-white shadow-sm">
      <div className="grid grid-cols-12 bg-slate-900 px-3 py-2 text-[11px] font-extrabold text-white">
        <span className="col-span-5">{colour}</span>
        <span className="col-span-3 text-right text-white/75">Feet</span>
        <span className="col-span-4 text-right">Total</span>
      </div>
      <div>
        {rows.map((r, idx) => (
          <div
            key={`${colour}-${r.lengthFt ?? idx}`}
            className="grid grid-cols-12 items-center border-t border-line/60 px-3 py-1.5 text-xs"
            style={{
              backgroundColor: `${hex}${idx % 2 === 0 ? '20' : '10'}`,
            }}
          >
            <span
              className="col-span-5 font-bold"
              style={{ color: colour === 'WHITE' ? '#1e293b' : hex }}
            >
              {colour} {idx + 1}
            </span>
            <span className="col-span-3 text-right font-semibold tabular-nums text-ink">
              {r.lengthFt ?? '—'}
            </span>
            <span className="col-span-4 text-right font-extrabold tabular-nums text-ink">
              {fmtInt(numVal(r.pieces))}
            </span>
          </div>
        ))}
      </div>
      <div className="flex items-center justify-between bg-slate-950 px-3 py-2 text-xs font-black text-white">
        <span>Grand Total</span>
        <span className="tabular-nums">{fmtInt(totalPcs)}</span>
      </div>
    </div>
  );
}

function AccessoryMatrixCard({
  groupName,
  items,
}: {
  groupName: string;
  items: ServerStockMaterial[];
}) {
  const totalPcs = items.reduce((s, i) => s + numVal(i.quantity), 0);

  return (
    <div className="overflow-hidden rounded-xl border border-line bg-white shadow-sm">
      <div className="flex items-center justify-between bg-slate-900 px-3 py-2 text-[11px] font-extrabold text-white">
        <span>Colour</span>
        <span>Total</span>
      </div>
      <div className="flex items-center justify-between bg-[#1E3A5F] px-3 py-2 text-xs font-black text-white">
        <span>{groupName}</span>
        <span className="tabular-nums">{fmtInt(totalPcs)}</span>
      </div>
      <div>
        {items.map((item, idx) => {
          const colorName =
            item.label.replace(new RegExp(groupName, 'i'), '').trim() || item.label;
          const hex = colorHex(colorName);
          return (
            <div
              key={item.itemKey || `${groupName}-${idx}`}
              className="flex items-center justify-between border-t border-line/60 px-3 py-1.5 text-xs"
              style={{
                backgroundColor: `${hex}${idx % 2 === 0 ? '20' : '10'}`,
              }}
            >
              <span className="font-bold text-ink">{colorName}</span>
              <span className="font-extrabold tabular-nums text-ink">
                {fmtInt(numVal(item.quantity))}
              </span>
            </div>
          );
        })}
      </div>
      <div className="flex items-center justify-between bg-slate-950 px-3 py-2 text-xs font-black text-white">
        <span>Grand Total</span>
        <span className="tabular-nums">{fmtInt(totalPcs)}</span>
      </div>
    </div>
  );
}

export default function StockExcelUpvcView({
  initialSection = 'ALL',
}: {
  initialSection?: UpvcSectionFilter;
}) {
  const token = useSyncToken(syncKeys.stockImports);
  const fetchUpvc = useCallback(() => readUpvcStock({}), []);
  const fetchSummary = useCallback(() => readStockSummary(), []);

  const upvcRes = useResource<ServerUpvcStock>(fetchUpvc, token);
  const sumRes = useResource<ServerStockSummary>(fetchSummary, token);

  const [section, setSection] = useState<UpvcSectionFilter>(initialSection);
  const [colourFilter, setColourFilter] = useState<string>('ALL');
  const [lengthQuery, setLengthQuery] = useState('');

  const { newRows, oldRows, wasteRows, accessoryGroups, filteredPcs, filteredFt, totalAccessoryPcs } =
    useMemo(() => {
      const allUpvc = upvcRes.data?.rows ?? [];
      const q = lengthQuery.trim().toLowerCase();

      const filtered = allUpvc.filter((r) => {
        if (section === 'items') return false;
        if (section !== 'ALL' && r.stockType !== section) return false;
        if (colourFilter !== 'ALL' && r.colour.toUpperCase() !== colourFilter) return false;
        if (q) {
          return (
            String(r.lengthFt ?? '').toLowerCase().includes(q) ||
            (r.label || '').toLowerCase().includes(q)
          );
        }
        return true;
      });

      const mats = sumRes.data?.materials ?? [];
      const accMats = mats.filter(
        (m) =>
          (m.categoryKey === 'upvc-item' || m.categoryKey === 'upvc-accessories') &&
          m.status === 'resolved',
      );

      const groups: Record<string, ServerStockMaterial[]> = {
        RIDGE: [],
        JHALLAR: [],
        CAPS: [],
        'HIRA RIDGE': [],
      };
      for (const m of accMats) {
        if (colourFilter !== 'ALL' && !m.label.toUpperCase().includes(colourFilter)) continue;
        const src = (m.sourceLabel || m.label || '').toUpperCase();
        if (src.includes('HIRA RIDGE')) groups['HIRA RIDGE'].push(m);
        else if (src.includes('RIDGE')) groups.RIDGE.push(m);
        else if (src.includes('JHALLAR')) groups.JHALLAR.push(m);
        else if (src.includes('CAPS')) groups.CAPS.push(m);
      }

      const accTotal = accMats.reduce((s, m) => s + numVal(m.quantity), 0);

      return {
        newRows: filtered.filter((r) => r.stockType === 'new'),
        oldRows: filtered.filter((r) => r.stockType === 'old'),
        wasteRows: filtered.filter((r) => r.stockType === 'waste'),
        accessoryGroups: Object.entries(groups).filter(([, list]) => list.length > 0),
        filteredPcs: filtered.reduce((s, r) => s + numVal(r.pieces), 0),
        filteredFt: filtered.reduce((s, r) => s + numVal(r.footage), 0),
        totalAccessoryPcs: accTotal,
      };
    }, [upvcRes.data, sumRes.data, section, colourFilter, lengthQuery]);

  const showItems = (section === 'ALL' || section === 'items') && accessoryGroups.length > 0;

  if (upvcRes.state === 'loading' && !upvcRes.data) {
    return <p className="py-8 text-center text-xs text-muted">Loading UPVC &amp; Accessories matrix…</p>;
  }

  const renderUpvcSection = (title: string, bannerClass: string, rows: ServerUpvcRow[]) => {
    if (rows.length === 0) return null;
    const totalPcs = rows.reduce((s, r) => s + numVal(r.pieces), 0);
    const totalFt = rows.reduce((s, r) => s + numVal(r.footage), 0);
    const byColor = new Map<string, ServerUpvcRow[]>();
    for (const r of rows) {
      const c = r.colour.toUpperCase();
      if (!byColor.has(c)) byColor.set(c, []);
      byColor.get(c)!.push(r);
    }
    for (const list of byColor.values()) {
      list.sort((a, b) => (a.lengthFt ?? 0) - (b.lengthFt ?? 0));
    }

    return (
      <div className="space-y-3">
        <div className={`flex items-center justify-between rounded-xl px-4 py-2.5 text-white shadow-sm ${bannerClass}`}>
          <span className="text-sm font-black uppercase tracking-wider">{title}</span>
          <span className="text-xs font-extrabold">
            {fmtInt(totalPcs)} pcs • {fmtInt(totalFt)} ft
          </span>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[...byColor.entries()].map(([c, list]) => (
            <UpvcColourMatrixCard key={`${title}-${c}`} colour={c} rows={list} />
          ))}
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-5">
      {/* Section & Colour Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line/60 pb-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              ['ALL', 'All'],
              ['new', 'UPVC New'],
              ['old', 'UPVC Old'],
              ['waste', 'UPVC Waste'],
              ['items', 'UPVC Items'],
            ] as const
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              onClick={() => setSection(k)}
              className={`rounded-full px-3.5 py-1.5 text-xs font-bold transition ${
                section === k
                  ? 'bg-ink text-white shadow-sm'
                  : 'bg-canvas text-muted hover:bg-line/60 hover:text-ink'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {COLORS.map((c) => {
            const active = colourFilter === c;
            const hex = c === 'ALL' ? '#182033' : colorHex(c);
            return (
              <button
                key={c}
                type="button"
                onClick={() => setColourFilter(c)}
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-bold transition ${
                  active ? 'border-transparent text-white shadow-sm' : 'border-line bg-white text-ink hover:bg-canvas'
                }`}
                style={active ? { backgroundColor: hex } : undefined}
              >
                {c !== 'ALL' && (
                  <span
                    className="h-2.5 w-2.5 rounded-full border border-white/60"
                    style={{ backgroundColor: hex }}
                  />
                )}
                <span>{c === 'ALL' ? 'All Colours' : c}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Search + Subtotal */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative min-w-[240px] flex-1 max-w-sm">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input
            type="text"
            value={lengthQuery}
            onChange={(e) => setLengthQuery(e.target.value)}
            placeholder="Filter by feet (e.g. 8, 12, 16, 20)…"
            className="input !pl-9 !py-2 text-xs"
          />
        </div>
        <div className="rounded-lg bg-emerald-500/10 px-3 py-1 text-xs font-extrabold text-emerald-700">
          {section === 'items'
            ? `Accessories Total: ${fmtInt(totalAccessoryPcs)} pcs`
            : `${fmtInt(filteredPcs)} pcs (~${fmtInt(filteredFt)} ft)`}
        </div>
      </div>

      <LiveSyncBar sync={upvcRes.sync} busy={upvcRes.state === 'loading'} />

      {newRows.length === 0 && oldRows.length === 0 && wasteRows.length === 0 && !showItems ? (
        <EmptyState
          title="No UPVC items match"
          hint="Try clearing your colour or feet filter."
        />
      ) : (
        <div className="space-y-6">
          {renderUpvcSection('UPVC NEW', 'bg-emerald-700', newRows)}
          {renderUpvcSection('UPVC OLD', 'bg-amber-600', oldRows)}
          {renderUpvcSection('UPVC WASTE', 'bg-red-600', wasteRows)}

          {showItems && (
            <div className="space-y-3">
              <div className="flex items-center justify-between rounded-xl bg-teal-700 px-4 py-2.5 text-white shadow-sm">
                <span className="text-sm font-black uppercase tracking-wider">
                  UPVC ITEM (ACCESSORIES)
                </span>
                <span className="text-xs font-extrabold">
                  {fmtInt(totalAccessoryPcs)} pcs
                </span>
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {accessoryGroups.map(([grp, list]) => (
                  <AccessoryMatrixCard key={grp} groupName={grp} items={list} />
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
