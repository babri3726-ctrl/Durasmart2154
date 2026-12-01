import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  Building2,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Copy,
  FileSearch,
  IndianRupee,
  RefreshCw,
  Share2,
  ShieldAlert,
  Trash2,
  Users,
  Wallet,
  X,
  ArrowRightLeft,
} from 'lucide-react';
import { Card, PageHeader } from '../components/ui/Card';
import { rupees, rupeesDrCr } from '../lib/format';
import { invalidate, syncKeys } from '../lib/syncStore';
import { toast } from '../lib/toast';
import {
  applyPaymentWorkbook,
  deleteVoucher,
  getMonthlyPaymentSummary,
  listBankTransactions,
  listCustomers,
  listDebtors,
  listEmployees,
  previewPaymentWorkbook,
  serverHost,
  transferVoucher,
  BankSummary,
  ServerCustomer,
  ServerDebtor,
  ServerDebtorPreview,
  ServerEmployee,
  ServerMonthlyPaymentSummary,
  ServerVoucher,
} from '../lib/serverApi';

function formatShortCr(amountRupees: number): string {
  const n = Math.abs(amountRupees);
  const sign = amountRupees < 0 ? '-' : '';
  if (n >= 10000000) return `${sign}₹${(n / 10000000).toFixed(2)}Cr`;
  if (n >= 100000) return `${sign}₹${(n / 100000).toFixed(2)}L`;
  if (n >= 1000) return `${sign}₹${(n / 1000).toFixed(1)}k`;
  return `${sign}₹${Math.round(n)}`;
}

export default function Payment() {
  const [activeTab, setActiveTab] = useState<'overview' | 'bank'>('overview');

  // ── Payment Control Tower (Mobile UI Parity) State ──────────────────────────
  const [scopeMonth, setScopeMonth] = useState(() => {
    const now = new Date();
    return { year: now.getFullYear(), month: now.getMonth() + 1 };
  });
  const [scopeSalesperson, setScopeSalesperson] = useState<string>('');
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [overviewSearch, setOverviewSearch] = useState('');
  const [monthlySummary, setMonthlySummary] = useState<ServerMonthlyPaymentSummary | null>(null);
  const [employees, setEmployees] = useState<ServerEmployee[]>([]);
  const [debtors, setDebtors] = useState<ServerDebtor[]>([]);
  const [loadingOverview, setLoadingOverview] = useState(false);
  const [loadingMonthly, setLoadingMonthly] = useState(false);
  const monthlyCacheRef = useRef<Record<string, ServerMonthlyPaymentSummary>>({});
  const monthlyReqSeqRef = useRef(0);

  const [customers, setCustomers] = useState<ServerCustomer[]>([]);

  // ── Bank Statement & Date-Wise Transactions State ───────────────────────────
  const [bankVouchers, setBankVouchers] = useState<ServerVoucher[]>([]);
  const [bankSummary, setBankSummary] = useState<BankSummary>({
    totalVouchers: 0,
    totalReceiptsPaise: 0,
    totalPaymentsPaise: 0,
    netPaise: 0,
  });
  const [loadingBank, setLoadingBank] = useState(false);
  const [bankFilter, setBankFilter] = useState<'all' | 'day' | 'hdfc' | 'yes' | 'cash' | 'khan' | 'gbd'>('all');
  const [typeFilter, setTypeFilter] = useState<'all' | 'receipt' | 'payment'>('all');
  const [bankSearch, setBankSearch] = useState('');
  const [intervalType, setIntervalType] = useState<'all' | 'monthly' | 'quarterly' | 'custom'>('all');
  const [fromDate, setFromDate] = useState<string>('');
  const [toDate, setToDate] = useState<string>('');

  const setMonthPeriod = () => {
    const now = new Date();
    const start = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-01`;
    const lastDay = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate();
    const end = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(lastDay).padStart(2, '0')}`;
    setIntervalType('monthly');
    setFromDate(start);
    setToDate(end);
  };

  const setQuarterPeriod = () => {
    const now = new Date();
    const qMonth = Math.floor(now.getMonth() / 3) * 3;
    const start = `${now.getFullYear()}-${String(qMonth + 1).padStart(2, '0')}-01`;
    const endQMonth = qMonth + 3;
    const lastDay = new Date(now.getFullYear(), endQMonth, 0).getDate();
    const end = `${now.getFullYear()}-${String(endQMonth).padStart(2, '0')}-${String(lastDay).padStart(2, '0')}`;
    setIntervalType('quarterly');
    setFromDate(start);
    setToDate(end);
  };

  const setAllTimePeriod = () => {
    setIntervalType('all');
    setFromDate('');
    setToDate('');
  };

  // Bank file upload & preview state
  const [bankPhase, setBankPhase] = useState<
    | { kind: 'idle' }
    | { kind: 'reading' }
    | { kind: 'done'; preview: ServerDebtorPreview; bytes: Uint8Array; label: string }
    | { kind: 'failed'; message: string }
  >({ kind: 'idle' });
  const [bankApplyBusy, setBankApplyBusy] = useState(false);
  const [bankApplySuccess, setBankApplySuccess] = useState<string | null>(null);

  // Transfer Voucher Modal State
  const [transferringVoucher, setTransferringVoucher] = useState<ServerVoucher | null>(null);
  const [targetPartyId, setTargetPartyId] = useState('');
  const [transferNotes, setTransferNotes] = useState('');
  const [transferBusy, setTransferBusy] = useState(false);

  // Load customer directory for Transfer Voucher modal
  const loadCustomers = useCallback(() => {
    listCustomers({ pageSize: 500 })
      .then((res) => setCustomers(res.items))
      .catch((err) => toast.error(`Failed to load dealers: ${err.message || 'Network error'}`));
  }, []);

  useEffect(() => {
    loadCustomers();
  }, [loadCustomers]);

  const loadDirectoryData = useCallback(() => {
    setLoadingOverview(true);
    Promise.all([
      listDebtors({ pageSize: 2000, partyType: 'customer' }),
      employees.length === 0 ? listEmployees({ pageSize: 200 }) : Promise.resolve(null),
    ])
      .then(([debtorsRes, empRes]) => {
        setDebtors(debtorsRes.items || []);
        if (empRes) {
          setEmployees((empRes.items || []).filter((e) => (e.department || '').toLowerCase() === 'sales'));
        }
      })
      .catch((err) => toast.error(`Failed to load debtors: ${err.message || 'Network error'}`))
      .finally(() => setLoadingOverview(false));
  }, [employees.length]);

  const loadMonthlySummary = useCallback((forceRefresh = false) => {
    const spObj = employees.find((e) => e.id === scopeSalesperson);
    const cacheKey = `${scopeMonth.year}-${scopeMonth.month}-${scopeSalesperson || ''}`;
    const cached = !forceRefresh ? monthlyCacheRef.current[cacheKey] : undefined;
    if (cached) {
      setMonthlySummary(cached);
      setLoadingMonthly(false);
    } else {
      setMonthlySummary(null);
      setLoadingMonthly(true);
    }

    const seq = ++monthlyReqSeqRef.current;
    getMonthlyPaymentSummary({
      year: scopeMonth.year,
      month: scopeMonth.month,
      salespersonId: scopeSalesperson || undefined,
      salesperson: spObj?.name || undefined,
    })
      .then((summaryRes) => {
        monthlyCacheRef.current[cacheKey] = summaryRes;
        if (seq === monthlyReqSeqRef.current) {
          setMonthlySummary(summaryRes);
        }
        // Background prefetch previous month so clicking '<' is instant
        const prevDate = new Date(scopeMonth.year, scopeMonth.month - 2, 1);
        const prevKey = `${prevDate.getFullYear()}-${prevDate.getMonth() + 1}-${scopeSalesperson || ''}`;
        if (!monthlyCacheRef.current[prevKey]) {
          getMonthlyPaymentSummary({
            year: prevDate.getFullYear(),
            month: prevDate.getMonth() + 1,
            salespersonId: scopeSalesperson || undefined,
            salesperson: spObj?.name || undefined,
          })
            .then((prevRes) => {
              monthlyCacheRef.current[prevKey] = prevRes;
            })
            .catch(() => {});
        }
      })
      .catch((err) => {
        if (seq === monthlyReqSeqRef.current && !cached) {
          toast.error(`Failed to load payment summary: ${err.message || 'Network error'}`);
        }
      })
      .finally(() => {
        if (seq === monthlyReqSeqRef.current) {
          setLoadingMonthly(false);
        }
      });
  }, [scopeMonth.year, scopeMonth.month, scopeSalesperson, employees]);

  const loadOverviewData = useCallback(() => {
    monthlyCacheRef.current = {};
    loadMonthlySummary(true);
    loadDirectoryData();
  }, [loadMonthlySummary, loadDirectoryData]);

  useEffect(() => {
    if (activeTab === 'overview') {
      loadDirectoryData();
    }
  }, [activeTab, loadDirectoryData]);

  useEffect(() => {
    if (activeTab === 'overview') {
      loadMonthlySummary(false);
    }
  }, [activeTab, loadMonthlySummary]);

  const shiftScopeMonth = (delta: number) => {
    setScopeMonth((prev) => {
      const d = new Date(prev.year, prev.month - 1 + delta, 1);
      return { year: d.getFullYear(), month: d.getMonth() + 1 };
    });
  };

  const scopeMonthLabel = useMemo(() => {
    const names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return `${names[(scopeMonth.month - 1 + 12) % 12]} ${scopeMonth.year}`;
  }, [scopeMonth]);

  const scopedDebtors = useMemo(() => {
    const spObj = employees.find((e) => e.id === scopeSalesperson);
    const spNameLower = (spObj?.name || '').trim().toLowerCase();
    return debtors
      .filter((d) => {
        const bal = Number(d.balance || 0);
        if (bal <= 0) return false;
        if (scopeSalesperson) {
          const dSp = (d.salesperson || '').trim().toLowerCase();
          if (dSp !== spNameLower && dSp !== scopeSalesperson.toLowerCase()) return false;
        }
        if (overviewSearch.trim()) {
          const q = overviewSearch.trim().toLowerCase();
          if (
            !(d.name || '').toLowerCase().includes(q) &&
            !(d.city || '').toLowerCase().includes(q) &&
            !(d.salesperson || '').toLowerCase().includes(q)
          ) {
            return false;
          }
        }
        return true;
      })
      .sort((a, b) => Number(b.balance || 0) - Number(a.balance || 0));
  }, [debtors, employees, scopeSalesperson, overviewSearch]);

  const overviewStats = useMemo(() => {
    const totalOutstanding = monthlySummary?.outstanding ?? scopedDebtors.reduce((s, d) => s + Number(d.balance || 0), 0);
    const totalOverdue = monthlySummary?.overdue ?? totalOutstanding;
    const monthCollected = monthlySummary?.monthCollected ?? 0;
    const dealersWithBalance = monthlySummary?.dealersWithBalance ?? scopedDebtors.length;
    const totalDealers = monthlySummary?.totalDealers ?? debtors.length;
    const spObj = employees.find((e) => e.id === scopeSalesperson);
    const scopeName = spObj?.name || 'Full team';
    return {
      totalOutstanding,
      totalOverdue,
      monthCollected,
      dealersWithBalance,
      totalDealers,
      scopeName,
    };
  }, [monthlySummary, scopedDebtors, debtors.length, employees, scopeSalesperson]);

  const teamSummaryText = useMemo(() => {
    const lines: string[] = [
      'Dura Smart — payment summary',
      `Scope: ${overviewStats.scopeName}`,
      `Month: ${scopeMonthLabel}`,
    ];
    if (overdueOnly) lines.push('Filter: overdue balances only');
    lines.push(`Customers with a balance: ${overviewStats.dealersWithBalance}`);
    lines.push(`Total outstanding: ${rupeesDrCr(Math.round(overviewStats.totalOutstanding * 100))}`);
    lines.push(`Of which overdue: ${rupeesDrCr(Math.round(overviewStats.totalOverdue * 100))}`);
    lines.push(`Collected in ${scopeMonthLabel}: ${rupees(Math.round(overviewStats.monthCollected * 100))}`);
    lines.push('');
    lines.push('Largest balances:');
    const top = scopedDebtors.slice(0, 6);
    if (top.length === 0) {
      lines.push('• No customer balance in this scope.');
    } else {
      for (const d of top) {
        lines.push(`• ${d.name} (${d.city || d.state || 'Punjab'}) — ${rupeesDrCr(Math.round(Number(d.balance || 0) * 100))}`);
      }
    }
    return lines.join('\n');
  }, [overviewStats, scopeMonthLabel, overdueOnly, scopedDebtors]);

  // Load date-wise bank transactions
  const reloadBankTransactions = useCallback(() => {
    setLoadingBank(true);
    listBankTransactions({
      bank: bankFilter === 'all' ? undefined : bankFilter,
      voucherType: typeFilter === 'all' ? undefined : typeFilter,
      q: bankSearch.trim() || undefined,
      limit: 300,
      from: fromDate || undefined,
      to: toDate || undefined,
      interval: intervalType,
    })
      .then((res) => {
        setBankVouchers(res.items);
        setBankSummary(res.summary);
        setLoadingBank(false);
      })
      .catch((err) => {
        toast.error(`Failed to load bank statement: ${err.message || 'Network error'}`);
        setLoadingBank(false);
      });
  }, [bankFilter, typeFilter, bankSearch, fromDate, toDate, intervalType]);

  useEffect(() => {
    if (activeTab === 'bank') {
      reloadBankTransactions();
    }
  }, [activeTab, reloadBankTransactions]);

  // Handle Bank Upload File
  const handleBankUpload = async (file: File) => {
    setBankPhase({ kind: 'reading' });
    setBankApplySuccess(null);
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      const preview = await previewPaymentWorkbook(bytes, file.name);
      setBankPhase({ kind: 'done', preview, bytes, label: file.name });
    } catch (err: unknown) {
      const errObj = err as { message?: string };
      setBankPhase({
        kind: 'failed',
        message: errObj?.message || 'The uploaded file could not be read as a valid Bank or Cash statement.',
      });
    }
  };

  const handleApplyBankBook = async () => {
    if (bankPhase.kind !== 'done') return;
    setBankApplyBusy(true);
    try {
      const outcome = await applyPaymentWorkbook(bankPhase.bytes, {
        fileName: bankPhase.label,
        fileSha256: bankPhase.preview.fileSha256,
        previewDigest: bankPhase.preview.applyPreviewDigest,
        allowReplacement: false,
      });
      setBankApplySuccess(
        `Applied ${outcome.snapshotRowCount} transactions from ${outcome.sheetName}. Party ledgers & bank book updated.`,
      );
      setBankPhase({ kind: 'idle' });
      reloadBankTransactions();
      invalidate(syncKeys.debtors, syncKeys.customers, syncKeys.dashboard, syncKeys.vouchers);
      toast.success('Bank book applied successfully!');
    } catch (err: unknown) {
      const errObj = err as { message?: string };
      toast.error(errObj?.message || 'Failed to apply bank book');
    } finally {
      setBankApplyBusy(false);
    }
  };

  const handleDeleteBankVoucher = async (v: ServerVoucher) => {
    if (
      !window.confirm(
        `Permanently delete ${v.voucher_type} (${v.voucher_no || v.id}) for ₹${(
          (v.credit_paise || v.debit_paise) / 100
        ).toFixed(2)}?\n\nThis will reverse the balance entry in the customer's ledger.`,
      )
    )
      return;
    try {
      await deleteVoucher(v.id);
      toast.success('Voucher deleted');
      reloadBankTransactions();
      invalidate(syncKeys.debtors, syncKeys.customers);
    } catch (err: unknown) {
      const errObj = err as { message?: string };
      toast.error(errObj?.message || 'Failed to delete voucher');
    }
  };

  const handleTransferSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!transferringVoucher || !targetPartyId) return;
    setTransferBusy(true);
    try {
      await transferVoucher(transferringVoucher.id, targetPartyId, transferNotes);
      toast.success('Voucher successfully shifted to target customer ledger');
      setTransferringVoucher(null);
      setTargetPartyId('');
      setTransferNotes('');
      reloadBankTransactions();
      invalidate(syncKeys.debtors, syncKeys.customers);
    } catch (err: unknown) {
      const errObj = err as { message?: string };
      toast.error(errObj?.message || 'Failed to shift voucher');
    } finally {
      setTransferBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Payment & Register"
        subtitle={`Chronological bank & cash books and collection register on ${serverHost()} — date-wise transactions with auto customer reconciliation.`}
      />

      {/* Primary Tab Switcher */}
      <div className="mb-4 flex flex-wrap items-center gap-2 border-b border-line">
        <button
          type="button"
          onClick={() => setActiveTab('overview')}
          className={`flex items-center gap-2 border-b-2 px-3 pb-2.5 text-xs font-bold transition ${
            activeTab === 'overview'
              ? 'border-brand-blue text-brand-blue'
              : 'border-transparent text-muted hover:text-ink'
          }`}
        >
          <Wallet size={16} /> Payments Overview
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('bank')}
          className={`flex items-center gap-2 border-b-2 px-3 pb-2.5 text-xs font-bold transition ${
            activeTab === 'bank'
              ? 'border-brand-blue text-brand-blue'
              : 'border-transparent text-muted hover:text-ink'
          }`}
        >
          <Building2 size={16} /> Bank &amp; Cash Statement Ledger (HDFC, Yes, Cash, Khan &amp; GBD)
        </button>
      </div>

      {/* ── TAB 0: PAYMENTS OVERVIEW (MOBILE APK UI PARITY) ───────────────────────── */}
      {activeTab === 'overview' && (
        <div className="space-y-4">
          {/* Scope Card */}
          <Card className="p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-bold text-ink">Scope</h2>
              <button
                type="button"
                onClick={loadOverviewData}
                disabled={loadingOverview}
                className="btn btn-secondary !py-1 !px-2.5 text-xs inline-flex items-center gap-1"
              >
                <RefreshCw size={13} className={loadingOverview ? 'animate-spin' : ''} /> Refresh
              </button>
            </div>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3 md:items-center">
              {/* Month Selector */}
              <div className="flex items-center justify-between rounded-xl border border-line bg-canvas/50 px-3 py-2">
                <button
                  type="button"
                  onClick={() => shiftScopeMonth(-1)}
                  className="rounded-lg p-1 hover:bg-surface"
                  title="Previous month"
                >
                  <ChevronLeft size={18} />
                </button>
                <span className="text-sm font-extrabold text-ink">{scopeMonthLabel}</span>
                <button
                  type="button"
                  onClick={() => shiftScopeMonth(1)}
                  className="rounded-lg p-1 hover:bg-surface"
                  title="Next month"
                >
                  <ChevronRight size={18} />
                </button>
              </div>

              {/* Salesperson Scope Dropdown */}
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-muted">Salesperson Scope</label>
                <select
                  value={scopeSalesperson}
                  onChange={(e) => setScopeSalesperson(e.target.value)}
                  className="w-full rounded-xl border border-line bg-surface px-3 py-2 text-xs font-semibold text-ink focus:border-brand-blue focus:outline-none"
                >
                  <option value="">All Debtors (Full team)</option>
                  {employees.map((emp) => (
                    <option key={emp.id} value={emp.id}>
                      {emp.name}
                    </option>
                  ))}
                </select>
              </div>

              {/* Overdue Balances Only Toggle */}
              <label className="flex cursor-pointer items-center justify-between rounded-xl border border-line bg-canvas/30 px-3 py-2">
                <div>
                  <p className="text-xs font-bold text-ink">Overdue balances only</p>
                  <p className="text-[11px] text-muted">Hides customers within credit days.</p>
                </div>
                <input
                  type="checkbox"
                  checked={overdueOnly}
                  onChange={(e) => setOverdueOnly(e.target.checked)}
                  className="h-4 w-4 accent-brand-blue"
                />
              </label>
            </div>
          </Card>

          {/* 4 KPI Metric Cards */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-4">
              <div className="flex items-start justify-between">
                <div>
                  <p className="text-xs font-semibold text-muted">Total outstanding</p>
                  <p className="mt-1 text-2xl font-black text-ink">
                    {formatShortCr(overviewStats.totalOutstanding)}
                  </p>
                  <p className="mt-1 text-[11px] text-muted">
                    {overviewStats.scopeName} • {rupeesDrCr(Math.round(overviewStats.totalOutstanding * 100))}
                  </p>
                </div>
                <div className="rounded-xl bg-blue-600 p-2.5 text-white shadow-sm">
                  <Wallet size={18} />
                </div>
              </div>
            </Card>

            <Card className="p-4">
              <div className="flex items-start justify-between">
                <div>
                  <p className="text-xs font-semibold text-muted">Overdue</p>
                  <p className="mt-1 text-2xl font-black text-ink">
                    {formatShortCr(overviewStats.totalOverdue)}
                  </p>
                  <p className="mt-1 text-[11px] text-muted">
                    {overviewStats.dealersWithBalance} customer(s) past due date
                  </p>
                </div>
                <div className="rounded-xl bg-rose-500 p-2.5 text-white shadow-sm">
                  <AlertTriangle size={18} />
                </div>
              </div>
            </Card>

            <Card className="p-4">
              <div className="flex items-start justify-between">
                <div>
                  <p className="text-xs font-semibold text-muted">Collected • {scopeMonthLabel}</p>
                  <p className="mt-1 text-2xl font-black text-emerald-700">
                    {loadingMonthly && !monthlySummary ? '...' : formatShortCr(overviewStats.monthCollected)}
                  </p>
                  <p className="mt-1 text-[11px] text-muted">
                    Payments booked this month in scope
                  </p>
                </div>
                <div className="rounded-xl bg-emerald-600 p-2.5 text-white shadow-sm">
                  <IndianRupee size={18} />
                </div>
              </div>
            </Card>

            <Card className="p-4">
              <div className="flex items-start justify-between">
                <div>
                  <p className="text-xs font-semibold text-muted">Customers with balance</p>
                  <p className="mt-1 text-2xl font-black text-ink">
                    {overviewStats.dealersWithBalance}
                  </p>
                  <p className="mt-1 text-[11px] text-muted">
                    of {overviewStats.totalDealers} customers on record
                  </p>
                </div>
                <div className="rounded-xl bg-sky-600 p-2.5 text-white shadow-sm">
                  <Users size={18} />
                </div>
              </div>
            </Card>
          </div>

          {/* Quick Actions */}
          <Card className="p-4">
            <h2 className="mb-3 text-sm font-bold text-ink">Quick actions</h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <Link
                to="/debtors"
                className="flex items-center justify-center gap-2 rounded-xl border border-line bg-canvas/50 px-4 py-2.5 text-xs font-bold text-ink hover:bg-brand-blue/10 hover:text-brand-blue transition"
              >
                <Users size={15} /> Debtor List &amp; Ledgers
              </Link>
              <button
                type="button"
                onClick={() => setActiveTab('bank')}
                className="flex items-center justify-center gap-2 rounded-xl border border-line bg-canvas/50 px-4 py-2.5 text-xs font-bold text-ink hover:bg-brand-blue/10 hover:text-brand-blue transition"
              >
                <Building2 size={15} /> Bank &amp; Cash Statements
              </button>
            </div>
          </Card>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {/* Balances in Scope */}
            <Card className="p-4 lg:col-span-2">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold text-ink">Balances in scope</h2>
                  <p className="text-[11px] text-muted">
                    {scopedDebtors.length} debtor(s) with receivable balance — sorted largest first
                  </p>
                </div>
                <input
                  type="search"
                  value={overviewSearch}
                  onChange={(e) => setOverviewSearch(e.target.value)}
                  placeholder="Search dealer, city, salesperson..."
                  className="rounded-lg border border-line bg-surface px-3 py-1.5 text-xs focus:border-brand-blue focus:outline-none"
                />
              </div>
              <div className="max-h-[420px] divide-y divide-line overflow-y-auto">
                {scopedDebtors.length === 0 ? (
                  <p className="py-8 text-center text-xs text-muted">
                    No customer in this scope has an open balance.
                  </p>
                ) : (
                  scopedDebtors.slice(0, 60).map((d) => (
                    <div
                      key={d.id}
                      className="flex items-center justify-between gap-3 py-2.5 hover:bg-canvas/40 px-2 rounded-lg"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-xs font-bold text-ink">{d.name}</p>
                        <p className="truncate text-[11px] text-muted">
                          {d.city || d.district || d.state || 'Punjab'} • Rep: {d.salesperson || 'Unassigned'}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <span className="font-mono text-xs font-extrabold text-rose-700">
                          {rupeesDrCr(Math.round(Number(d.balance || 0) * 100))}
                        </span>
                        <Link
                          to={`/debtors?q=${encodeURIComponent(d.name || '')}`}
                          className="rounded-md bg-brand-blue/10 px-2 py-1 text-[10px] font-bold text-brand-blue hover:bg-brand-blue/20"
                        >
                          Ledger →
                        </Link>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </Card>

            {/* Share Team Summary */}
            <Card className="p-4">
              <h2 className="text-sm font-bold text-ink">Share team summary</h2>
              <p className="mb-3 text-[11px] text-muted">
                Readable WhatsApp summary of the current scope.
              </p>
              <pre className="max-h-64 overflow-y-auto whitespace-pre-wrap rounded-xl border border-line bg-canvas/50 p-3 font-sans text-[11px] leading-relaxed text-ink">
                {teamSummaryText}
              </pre>
              <div className="mt-3 flex gap-2">
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard?.writeText(teamSummaryText);
                    toast.success('Team summary copied!');
                  }}
                  className="btn btn-secondary flex-1 inline-flex items-center justify-center gap-1.5 text-xs"
                >
                  <Copy size={14} /> Copy
                </button>
                <a
                  href={`https://wa.me/?text=${encodeURIComponent(teamSummaryText)}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-primary flex-1 inline-flex items-center justify-center gap-1.5 text-xs"
                >
                  <Share2 size={14} /> WhatsApp
                </a>
              </div>
            </Card>
          </div>
        </div>
      )}

      {/* ── TAB 1: BANK & CASH STATEMENT LEDGER ────────────────────────────────────── */}
      {activeTab === 'bank' && (
        <div className="space-y-4">
          {/* Period Filter & Balance Controller */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface p-3 shadow-sm">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-xs font-bold text-muted mr-1">Period:</span>
              <button
                type="button"
                onClick={setAllTimePeriod}
                className={`rounded-lg px-3 py-1 text-xs font-bold transition ${
                  intervalType === 'all'
                    ? 'bg-ink text-white shadow-sm'
                    : 'bg-canvas text-muted hover:bg-line/40 hover:text-ink'
                }`}
              >
                All Time
              </button>
              <button
                type="button"
                onClick={setMonthPeriod}
                className={`rounded-lg px-3 py-1 text-xs font-bold transition ${
                  intervalType === 'monthly'
                    ? 'bg-brand-blue text-white shadow-sm'
                    : 'bg-canvas text-muted hover:bg-line/40 hover:text-ink'
                }`}
              >
                This Month
              </button>
              <button
                type="button"
                onClick={setQuarterPeriod}
                className={`rounded-lg px-3 py-1 text-xs font-bold transition ${
                  intervalType === 'quarterly'
                    ? 'bg-purple-600 text-white shadow-sm'
                    : 'bg-canvas text-muted hover:bg-line/40 hover:text-ink'
                }`}
              >
                This Quarter
              </button>
              <button
                type="button"
                onClick={() => setIntervalType('custom')}
                className={`rounded-lg px-3 py-1 text-xs font-bold transition ${
                  intervalType === 'custom'
                    ? 'bg-emerald-600 text-white shadow-sm'
                    : 'bg-canvas text-muted hover:bg-line/40 hover:text-ink'
                }`}
              >
                Custom Range
              </button>
            </div>

            {intervalType === 'custom' && (
              <div className="flex items-center gap-2">
                <input
                  type="date"
                  value={fromDate}
                  onChange={(e) => setFromDate(e.target.value)}
                  className="rounded-lg border border-line bg-canvas px-2.5 py-1 text-xs font-medium text-ink"
                />
                <span className="text-xs text-muted">to</span>
                <input
                  type="date"
                  value={toDate}
                  onChange={(e) => setToDate(e.target.value)}
                  className="rounded-lg border border-line bg-canvas px-2.5 py-1 text-xs font-medium text-ink"
                />
              </div>
            )}

            <div className="text-xs font-semibold text-muted">
              Active: <span className="font-bold text-ink">{bankSummary.ledgerTitle || 'All Accounts'}</span>
              {bankSummary.periodStart && bankSummary.periodStart !== 'All Time' && (
                <span className="ml-1 text-[11px] text-faint">
                  ({bankSummary.periodStart} to {bankSummary.periodEnd})
                </span>
              )}
            </div>
          </div>

          {/* Dedicated 5-Card Financial Ledger Summary Grid */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <div className="rounded-xl border border-line bg-surface p-3.5 shadow-sm">
              <span className="text-[11px] font-extrabold uppercase tracking-wide text-muted">Opening Balance</span>
              <p className="mt-1 font-mono text-base font-black text-ink">
                {bankSummary.openingBalancePaise !== undefined ? rupeesDrCr(bankSummary.openingBalancePaise) : '—'}
              </p>
              <span className="text-[10px] text-faint">Baseline start of period</span>
            </div>

            <div className="rounded-xl border border-line bg-surface p-3.5 shadow-sm">
              <span className="flex items-center gap-1.5 text-[11px] font-extrabold uppercase tracking-wide text-muted">
                <ArrowDownLeft size={14} className="text-emerald-600" /> Total Receipts (Cr)
              </span>
              <p className="mt-1 font-mono text-base font-black text-emerald-600">
                {rupees(bankSummary.totalReceiptsPaise)}
              </p>
              <span className="text-[10px] text-faint">Deposits / collections in window</span>
            </div>

            <div className="rounded-xl border border-line bg-surface p-3.5 shadow-sm">
              <span className="flex items-center gap-1.5 text-[11px] font-extrabold uppercase tracking-wide text-muted">
                <ArrowUpRight size={14} className="text-rose-600" /> Total Payments (Dr)
              </span>
              <p className="mt-1 font-mono text-base font-black text-rose-600">
                {rupees(bankSummary.totalPaymentsPaise)}
              </p>
              <span className="text-[10px] text-faint">Withdrawals &amp; payouts</span>
            </div>

            <div className="rounded-xl border border-line bg-surface p-3.5 shadow-sm">
              <span className="text-[11px] font-extrabold uppercase tracking-wide text-muted">Net Movement</span>
              <p
                className={`mt-1 font-mono text-base font-black ${
                  bankSummary.netPaise >= 0 ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-600'
                }`}
              >
                {bankSummary.netPaise >= 0 ? '+' : ''}
                {rupees(bankSummary.netPaise)}
              </p>
              <span className="text-[10px] text-faint">Receipts minus payments</span>
            </div>

            <div className="rounded-xl border-2 border-emerald-500/40 bg-emerald-50/20 p-3.5 shadow-sm">
              <span className="text-[11px] font-black uppercase tracking-wide text-emerald-800 dark:text-emerald-400">
                Closing Balance
              </span>
              <p className="mt-1 font-mono text-lg font-black text-emerald-800 dark:text-emerald-300">
                {bankSummary.closingBalancePaise !== undefined ? rupeesDrCr(bankSummary.closingBalancePaise) : '—'}
              </p>
              <span className="text-[10px] font-medium text-emerald-700/80">Live calculated position</span>
            </div>
          </div>

          {/* Success Banner */}
          {bankApplySuccess && (
            <div className="flex items-center justify-between rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-800 dark:text-emerald-300">
              <span className="font-semibold">✓ {bankApplySuccess}</span>
              <button
                type="button"
                onClick={() => setBankApplySuccess(null)}
                className="text-muted hover:text-ink"
              >
                <X size={15} />
              </button>
            </div>
          )}

          {/* Bank & Cash Book Excel Upload Card */}
          <Card className="border-2 border-brand-blue/20">
            <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
              <div>
                <h2 className="text-[14px] font-black text-ink">Upload Bank &amp; Cash Books (HDFC, Yes, Cash, Khan Cash &amp; Cash GBD)</h2>
                <p className="text-[11px] text-muted">
                  Upload <strong>hdfc.xlsx</strong>, <strong>yes.xlsx</strong>, <strong>cash.xlsx</strong>, <strong>khan cash.xlsx</strong>, or <strong>cash gbd.xlsx</strong>. The backend verifies the book title and auto-updates customer ledgers.
                  <em> (Note: Sales registers and target sheets must be uploaded in the Debtor section).</em>
                </p>
              </div>
              <input
                id="bank-workbook-input"
                type="file"
                accept=".xlsx,.xls,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel"
                className="sr-only"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = '';
                  if (file) void handleBankUpload(file);
                }}
              />
              <label
                htmlFor="bank-workbook-input"
                className="btn-primary !py-1.5 px-3 text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer shadow-sm"
              >
                <FileSearch size={15} /> Choose Statement Workbook
              </label>
            </div>

            {bankPhase.kind === 'idle' && (
              <label
                htmlFor="bank-workbook-input"
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  const file = e.dataTransfer.files?.[0];
                  if (file) void handleBankUpload(file);
                }}
                className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-line hover:border-brand-blue bg-canvas/40 hover:bg-brand-blue/5 p-6 text-center cursor-pointer transition group"
              >
                <div className="rounded-full bg-brand-blue/10 p-2.5 text-brand-blue mb-2 group-hover:scale-110 transition">
                  <Building2 size={24} />
                </div>
                <p className="text-xs font-bold text-ink">Drag &amp; Drop or Browse HDFC / Yes Bank / Cash / Khan / GBD Excel Workbook</p>
                <p className="mt-0.5 text-[11px] text-muted max-w-sm">
                  Supports Tally HDFC Bank Book, Yes Bank Book, Cash Book, Khan Cash Book &amp; Cash GBD Book exports.
                </p>
              </label>
            )}

            {bankPhase.kind === 'reading' && (
              <p className="p-4 text-center text-xs font-bold text-muted">Reading and validating workbook…</p>
            )}

            {bankPhase.kind === 'failed' && (
              <div className="rounded-xl border border-brand-red/30 bg-brand-red/5 p-3">
                <p className="flex items-center gap-1.5 text-xs font-bold text-brand-red">
                  <ShieldAlert size={16} /> Upload Refused
                </p>
                <p className="mt-1 text-xs text-ink">{bankPhase.message}</p>
                <button
                  type="button"
                  className="btn-outline btn-sm mt-2"
                  onClick={() => setBankPhase({ kind: 'idle' })}
                >
                  Try another file
                </button>
              </div>
            )}

            {bankPhase.kind === 'done' && (
              <div className="rounded-xl border border-brand-blue/30 bg-surface p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-ink text-xs flex items-center gap-1.5">
                    <CheckCircle2 size={16} className="text-brand-green" /> {bankPhase.label} —{' '}
                    <span className="font-bold text-brand-blue">{bankPhase.preview.sheetName}</span>
                  </span>
                  <span className="chip bg-brand-green/10 text-brand-green text-[11px] font-bold">
                    {bankPhase.preview.resolvedRowCount} transactions verified
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2 text-[11px] text-muted sm:grid-cols-4">
                  <div className="rounded border border-line p-2">
                    <span className="block text-[10px] text-faint">Bank Source</span>
                    <span className="font-bold text-ink">{bankPhase.preview.sheetName}</span>
                  </div>
                  <div className="rounded border border-line p-2">
                    <span className="block text-[10px] text-faint">Transactions Count</span>
                    <span className="font-bold text-ink">{bankPhase.preview.resolvedRowCount} rows</span>
                  </div>
                  <div className="rounded border border-line p-2">
                    <span className="block text-[10px] text-faint">Date Detected</span>
                    <span className="font-bold text-ink">{bankPhase.preview.asOf || 'Present'}</span>
                  </div>
                  <div className="rounded border border-line p-2">
                    <span className="block text-[10px] text-faint">Status</span>
                    <span className="font-bold text-emerald-600">Eligible to Apply</span>
                  </div>
                </div>

                <div className="flex items-center justify-end gap-2 border-t border-line/60 pt-3">
                  <button
                    type="button"
                    className="btn btn-secondary !py-1 text-xs"
                    onClick={() => setBankPhase({ kind: 'idle' })}
                    disabled={bankApplyBusy}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary !py-1 text-xs font-bold"
                    onClick={handleApplyBankBook}
                    disabled={bankApplyBusy}
                  >
                    {bankApplyBusy
                      ? 'Applying Bank Transactions…'
                      : `Apply ${bankPhase.preview.resolvedRowCount} Bank Transactions`}
                  </button>
                </div>
              </div>
            )}
          </Card>

          {/* Date-Wise Bank & Cash Ledger Card */}
          <Card>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="section-title">Date-Wise Bank &amp; Cash Statement Transactions</h3>
                <p className="text-[11px] text-muted">
                  Real-time chronological view of all bank &amp; cash receipts, payments and transfers.
                </p>
              </div>

              {/* Filters */}
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={bankFilter}
                  onChange={(e) => setBankFilter(e.target.value as 'all' | 'day' | 'hdfc' | 'yes' | 'cash' | 'khan' | 'gbd')}
                  className="input !w-auto !py-1.5 text-xs font-semibold"
                >
                  <option value="all">🏦 All Accounts (Bank, Cash &amp; Day Book)</option>
                  <option value="day">📖 Day Book Vouchers</option>
                  <option value="hdfc">🏦 HDFC Bank Book</option>
                  <option value="yes">🏦 Yes Bank Book</option>
                  <option value="cash">💵 Cash Book</option>
                  <option value="khan">💵 Khan Cash Book</option>
                  <option value="gbd">💵 Cash GBD Book</option>
                </select>

                <select
                  value={typeFilter}
                  onChange={(e) => setTypeFilter(e.target.value as 'all' | 'receipt' | 'payment')}
                  className="input !w-auto !py-1.5 text-xs"
                >
                  <option value="all">All Vouchers</option>
                  <option value="receipt">Receipts (Credit) Only</option>
                  <option value="payment">Payments (Debit) Only</option>
                </select>

                <input
                  type="text"
                  placeholder="Search party, voucher no…"
                  value={bankSearch}
                  onChange={(e) => setBankSearch(e.target.value)}
                  className="input !w-48 !py-1.5 text-xs"
                />

                <button
                  type="button"
                  onClick={reloadBankTransactions}
                  className="btn btn-secondary !py-1.5 px-2.5 text-xs"
                  title="Refresh statement transactions"
                >
                  <RefreshCw size={13} className={loadingBank ? 'animate-spin' : ''} />
                </button>
              </div>
            </div>

            {loadingBank ? (
              <p className="py-8 text-center text-xs text-muted">Loading statement ledger…</p>
            ) : bankVouchers.length === 0 ? (
              <div className="py-8 text-center text-xs text-muted">
                No transactions found. Upload <strong>hdfc.xlsx</strong>, <strong>yes.xlsx</strong>, <strong>cash.xlsx</strong>, <strong>khan cash.xlsx</strong>, or <strong>cash gbd.xlsx</strong> above to populate the ledger.
              </div>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-line">
                <table className="w-full min-w-[760px] text-left text-xs">
                  <thead className="border-b border-line bg-canvas/70 font-semibold text-muted">
                    <tr>
                      <th className="px-3 py-2">Date</th>
                      <th className="px-3 py-2">Head / Account</th>
                      <th className="px-3 py-2">Vch Type</th>
                      <th className="px-3 py-2">Voucher #</th>
                      <th className="px-3 py-2">Particulars / Customer</th>
                      <th className="px-3 py-2 text-right">Receipt (Cr)</th>
                      <th className="px-3 py-2 text-right">Payment (Dr)</th>
                      <th className="px-3 py-2 text-center no-print">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line/60">
                    {bankVouchers.map((v) => {
                      const vType = (v.voucher_type || '').toLowerCase();
                      const isReceipt = vType === 'receipt' || v.credit_paise > 0;
                      const isContra = vType === 'contra';

                      const bs = (v.book_source || '').toLowerCase();
                      let headBadge = 'bg-zinc-500/10 text-zinc-700 dark:text-zinc-300';
                      if (bs.includes('hdfc')) headBadge = 'bg-blue-500/10 text-blue-700 dark:text-blue-300';
                      else if (bs.includes('yes')) headBadge = 'bg-purple-500/10 text-purple-700 dark:text-purple-300';
                      else if (bs.includes('khan')) headBadge = 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300';
                      else if (bs.includes('gbd')) headBadge = 'bg-teal-500/10 text-teal-700 dark:text-teal-300';
                      else if (bs.includes('cash')) headBadge = 'bg-amber-500/10 text-amber-700 dark:text-amber-300';

                      let typeBadge = isReceipt ? 'bg-emerald-500/10 text-emerald-700' : 'bg-rose-500/10 text-rose-700';
                      if (isContra) typeBadge = 'bg-sky-500/10 text-sky-700 dark:text-sky-300';

                      return (
                        <tr key={v.id} className="hover:bg-canvas/40 transition">
                          <td className="px-3 py-2 font-mono text-[11px] whitespace-nowrap text-ink">
                            {v.voucher_date}
                          </td>
                          <td className="px-3 py-2 whitespace-nowrap">
                            <span className={`chip font-semibold text-[10px] ${headBadge}`}>
                              {v.book_source || 'Account'}
                            </span>
                          </td>
                          <td className="px-3 py-2 whitespace-nowrap font-medium">
                            <span className={`chip font-bold text-[10px] ${typeBadge}`}>
                              {v.voucher_type}
                            </span>
                          </td>
                          <td className="px-3 py-2 font-mono text-[11px] text-muted">
                            {v.voucher_no || '—'}
                          </td>
                          <td className="px-3 py-2">
                            <span className="font-bold text-ink block">{v.party_name}</span>
                            {v.narration && <span className="text-[10px] text-faint block">{v.narration}</span>}
                          </td>
                          <td className="px-3 py-2 text-right font-mono font-bold text-emerald-600">
                            {v.credit_paise > 0 ? rupees(v.credit_paise) : '—'}
                          </td>
                          <td className="px-3 py-2 text-right font-mono font-bold text-rose-600">
                            {v.debit_paise > 0 ? rupees(v.debit_paise) : '—'}
                          </td>
                          <td className="px-3 py-2 text-center whitespace-nowrap no-print">
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                onClick={() => setTransferringVoucher(v)}
                                className="rounded p-1 text-muted hover:bg-canvas hover:text-brand-blue"
                                title="Shift / Transfer entry to another customer"
                              >
                                <ArrowRightLeft size={13} />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleDeleteBankVoucher(v)}
                                className="rounded p-1 text-muted hover:bg-rose-50 hover:text-rose-600"
                                title="Delete entry"
                              >
                                <Trash2 size={13} />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {/* ── Transfer Voucher Modal ──────────────────────────────────────────── */}
      {transferringVoucher && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-xl border border-line bg-panel p-5 shadow-2xl">
            <div className="mb-4 flex items-center justify-between border-b border-line pb-3">
              <div>
                <h2 className="text-sm font-bold text-ink flex items-center gap-1.5">
                  <ArrowRightLeft size={16} className="text-brand-blue" /> Transfer Entry
                </h2>
                <p className="text-[11px] text-muted">
                  Shift transaction from {transferringVoucher.party_name} to another customer ledger
                </p>
              </div>
              <button
                type="button"
                className="text-muted hover:text-ink"
                onClick={() => setTransferringVoucher(null)}
              >
                <X size={16} />
              </button>
            </div>
            <form onSubmit={handleTransferSubmit} className="space-y-3 text-xs">
              <div className="rounded bg-canvas p-2.5 text-ink">
                <span className="font-semibold block">{transferringVoucher.voucher_type} #{transferringVoucher.voucher_no || transferringVoucher.id}</span>
                <span className="text-muted">Amount: </span>
                <span className="font-bold text-brand-blue">
                  {rupees(transferringVoucher.credit_paise || transferringVoucher.debit_paise)}
                </span>
                <span className="text-muted"> • Date: {transferringVoucher.voucher_date}</span>
              </div>

              <div>
                <label className="block text-muted mb-1 font-semibold">Select Destination Customer *</label>
                <select
                  required
                  value={targetPartyId}
                  onChange={(e) => setTargetPartyId(e.target.value)}
                  className="input !py-1.5 text-xs"
                >
                  <option value="">-- Choose target customer --</option>
                  {customers
                    .filter((c) => c.name !== transferringVoucher.party_name)
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.city || c.state})
                      </option>
                    ))}
                </select>
              </div>

              <div>
                <label className="block text-muted mb-1 font-semibold">Transfer Reason / Notes</label>
                <input
                  type="text"
                  placeholder="e.g. Mistakenly entered under sister firm"
                  value={transferNotes}
                  onChange={(e) => setTransferNotes(e.target.value)}
                  className="input !py-1.5 text-xs"
                />
              </div>

              <div className="flex justify-end gap-2 pt-3 border-t border-line">
                <button
                  type="button"
                  className="btn btn-secondary !py-1 text-xs"
                  onClick={() => setTransferringVoucher(null)}
                  disabled={transferBusy}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary !py-1 text-xs font-bold"
                  disabled={transferBusy || !targetPartyId}
                >
                  {transferBusy ? 'Shifting…' : 'Confirm Transfer'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
