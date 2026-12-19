import React, { useEffect, useState } from 'react';
import {
  Search,
  Filter,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  X,
  ArrowRight,
  ShieldAlert,
} from 'lucide-react';
import { api, formatCurrency, formatDateTime } from '../services/api';
import type { Transaction } from '../types';
import { StatusBadge } from '../components/RiskBadge';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import { AccountDrawer } from '../components/AccountDrawer';

export const TransactionsPage: React.FC = () => {
  const [items, setItems] = useState<Transaction[]>([]);
  const [banks, setBanks] = useState<string[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [bank, setBank] = useState('ALL');
  const [status, setStatus] = useState('all');
  const [channel, setChannel] = useState('ALL');
  const [crossBankOnly, setCrossBankOnly] = useState(false);
  const [sortBy, setSortBy] = useState('timestamp');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');

  const [selectedTx, setSelectedTx] = useState<Transaction | null>(null);
  const [selectedAccount, setSelectedAccount] = useState<string | null>(null);

  const fetchTx = () => {
    setLoading(true);
    setError(null);
    api
      .getTransactions({
        search: search || undefined,
        bank: bank !== 'ALL' ? bank : undefined,
        status: status !== 'all' ? status : undefined,
        channel: channel !== 'ALL' ? channel : undefined,
        cross_bank_only: crossBankOnly || undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: 20,
      })
      .then((res) => {
        setItems(res.items);
        setTotal(res.total);
        setTotalPages(res.total_pages);
        if (res.banks.length > 0) setBanks(res.banks);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    const t = setTimeout(fetchTx, 180);
    return () => clearTimeout(t);
  }, [search, bank, status, channel, crossBankOnly, sortBy, sortDir, page]);

  const toggleSort = (col: string) => {
    if (sortBy === col) {
      setSortDir((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortBy(col);
      setSortDir('desc');
    }
    setPage(1);
  };

  return (
    <div className="space-y-5">
      {/* Filter Toolbar */}
      <div className="fg-panel p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search TXN ID, account, or memo..."
              className="fg-input w-full pl-9"
            />
          </div>
          <div className="flex items-center gap-1.5 text-xs text-slate-400">
            <Filter className="h-3.5 w-3.5" />
          </div>
          <select
            value={bank}
            onChange={(e) => {
              setBank(e.target.value);
              setPage(1);
            }}
            className="fg-select"
          >
            <option value="ALL">All Banks</option>
            {banks.map((b) => (
              <option key={b} value={b}>
                {b}
              </option>
            ))}
          </select>
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
            className="fg-select"
          >
            <option value="all">All Statuses</option>
            <option value="flagged">Flagged</option>
            <option value="completed">Completed</option>
            <option value="pending">Pending</option>
          </select>
          <select
            value={channel}
            onChange={(e) => {
              setChannel(e.target.value);
              setPage(1);
            }}
            className="fg-select"
          >
            <option value="ALL">All Channels</option>
            <option value="WIRE">WIRE</option>
            <option value="INSTANT">INSTANT</option>
            <option value="ACH">ACH</option>
            <option value="P2P">P2P</option>
            <option value="CARD">CARD</option>
          </select>
          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-700/80 bg-navy-950/90 px-3 py-2 text-xs text-slate-300 select-none">
            <input
              type="checkbox"
              checked={crossBankOnly}
              onChange={(e) => {
                setCrossBankOnly(e.target.checked);
                setPage(1);
              }}
              className="rounded border-slate-600 bg-navy-900 text-cyan-500 focus:ring-cyan-500/30"
            />
            Cross-bank only
          </label>
        </div>
      </div>

      {/* Table */}
      {error ? (
        <EmptyState error={error} onRetry={fetchTx} />
      ) : loading && items.length === 0 ? (
        <LoadingSpinner label="Loading transactions..." />
      ) : items.length === 0 ? (
        <EmptyState
          title="No matching transactions"
          description="Try clearing your filters or generating synthetic transaction data."
        />
      ) : (
        <div className="fg-panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 bg-navy-850/90 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  {[
                    { key: 'transaction_id', label: 'Transaction ID' },
                    { key: 'sender_account', label: 'Sender Account' },
                    { key: 'receiver_account', label: 'Receiver Account' },
                    { key: 'sender_bank', label: 'Sending Bank' },
                    { key: 'receiver_bank', label: 'Receiving Bank' },
                    { key: 'amount', label: 'Amount' },
                    { key: 'timestamp', label: 'Timestamp' },
                    { key: 'status', label: 'Status' },
                  ].map((col) => (
                    <th key={col.key} className="px-4 py-3 whitespace-nowrap">
                      <button
                        onClick={() => toggleSort(col.key)}
                        className="inline-flex items-center gap-1 transition hover:text-cyan-300"
                      >
                        {col.label}
                        <ArrowUpDown
                          className={`h-3 w-3 ${
                            sortBy === col.key ? 'text-cyan-400' : 'text-slate-600'
                          }`}
                        />
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {items.map((tx) => {
                  const isCross = tx.sender_bank !== tx.receiver_bank;
                  return (
                    <tr
                      key={tx.transaction_id}
                      onClick={() => setSelectedTx(tx)}
                      className="cursor-pointer transition hover:bg-navy-800/60"
                    >
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-cyan-300 whitespace-nowrap">
                        {tx.transaction_id}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <span className="font-mono text-xs text-slate-100">{tx.sender_account}</span>
                        {tx.sender_risk === 'High Risk' && (
                          <ShieldAlert className="ml-1.5 inline h-3.5 w-3.5 text-rose-400" />
                        )}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <span className="font-mono text-xs text-slate-100">
                          {tx.receiver_account}
                        </span>
                        {tx.receiver_risk === 'High Risk' && (
                          <ShieldAlert className="ml-1.5 inline h-3.5 w-3.5 text-rose-400" />
                        )}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-slate-300">{tx.sender_bank}</td>
                      <td className="px-4 py-3 font-mono text-xs text-slate-300">
                        <span className="inline-flex items-center gap-1.5">
                          {tx.receiver_bank}
                          {isCross && (
                            <span className="rounded bg-blue-500/15 px-1 py-0.5 text-[9px] font-bold text-blue-300">
                              XB
                            </span>
                          )}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-mono text-xs font-bold text-white whitespace-nowrap">
                        {formatCurrency(tx.amount)}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-400 whitespace-nowrap">
                        {formatDateTime(tx.timestamp)}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={tx.status} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 bg-navy-900/90 px-4 py-3 text-xs text-slate-400">
            <span>
              Showing page <strong className="text-white">{page}</strong> of{' '}
              <strong className="text-white">{totalPages}</strong> ({total.toLocaleString()} total
              transactions)
            </span>
            <div className="flex items-center gap-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="fg-btn-secondary px-3 py-1.5 text-xs"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="fg-btn-secondary px-3 py-1.5 text-xs"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Transaction Detail Modal */}
      {selectedTx && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            className="absolute inset-0 bg-slate-950/75 backdrop-blur-sm"
            onClick={() => setSelectedTx(null)}
          />
          <div className="fg-panel relative z-10 w-full max-w-lg border-slate-700 bg-navy-900 p-6 shadow-2xl">
            <div className="flex items-start justify-between">
              <div>
                <p className="font-mono text-xs text-cyan-400">{selectedTx.transaction_id}</p>
                <h3 className="mt-1 text-lg font-bold text-white">Transaction Details</h3>
              </div>
              <button
                onClick={() => setSelectedTx(null)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="mt-5 flex items-center justify-between rounded-xl border border-slate-800 bg-navy-950/80 p-4">
              <button
                onClick={() => {
                  setSelectedAccount(selectedTx.sender_account);
                  setSelectedTx(null);
                }}
                className="text-left group"
              >
                <p className="text-[10px] uppercase tracking-wider text-slate-500">Sender</p>
                <p className="font-mono text-sm font-bold text-cyan-300 group-hover:underline">
                  {selectedTx.sender_account}
                </p>
                <p className="text-xs text-slate-400">{selectedTx.sender_bank}</p>
              </button>
              <div className="flex flex-col items-center px-3">
                <p className="font-mono text-sm font-bold text-white">
                  {formatCurrency(selectedTx.amount)}
                </p>
                <ArrowRight className="mt-1 h-4 w-4 text-cyan-400" />
                <p className="mt-0.5 text-[10px] uppercase text-slate-500">{selectedTx.channel}</p>
              </div>
              <button
                onClick={() => {
                  setSelectedAccount(selectedTx.receiver_account);
                  setSelectedTx(null);
                }}
                className="text-right group"
              >
                <p className="text-[10px] uppercase tracking-wider text-slate-500">Receiver</p>
                <p className="font-mono text-sm font-bold text-cyan-300 group-hover:underline">
                  {selectedTx.receiver_account}
                </p>
                <p className="text-xs text-slate-400">{selectedTx.receiver_bank}</p>
              </button>
            </div>

            <dl className="mt-4 grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-lg border border-slate-800/80 bg-navy-950/50 p-3">
                <dt className="text-slate-500">Timestamp</dt>
                <dd className="mt-1 font-medium text-slate-200">
                  {formatDateTime(selectedTx.timestamp)}
                </dd>
              </div>
              <div className="rounded-lg border border-slate-800/80 bg-navy-950/50 p-3">
                <dt className="text-slate-500">Status</dt>
                <dd className="mt-1">
                  <StatusBadge status={selectedTx.status} />
                </dd>
              </div>
              <div className="rounded-lg border border-slate-800/80 bg-navy-950/50 p-3">
                <dt className="text-slate-500">Transfer Type</dt>
                <dd className="mt-1 font-medium text-slate-200">
                  {selectedTx.sender_bank !== selectedTx.receiver_bank
                    ? 'Cross-Bank Transfer'
                    : 'Intra-Bank Transfer'}
                </dd>
              </div>
              <div className="rounded-lg border border-slate-800/80 bg-navy-950/50 p-3">
                <dt className="text-slate-500">Memo</dt>
                <dd className="mt-1 font-medium text-slate-200">{selectedTx.memo || '—'}</dd>
              </div>
            </dl>
          </div>
        </div>
      )}

      <AccountDrawer
        accountId={selectedAccount}
        onClose={() => setSelectedAccount(null)}
        onSelectAccount={(id) => setSelectedAccount(id)}
      />
    </div>
  );
};
