import { DragEvent, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, FileSpreadsheet, Trash2, Upload } from 'lucide-react'
import { apiRequest, scopeQuery } from '../lib/api'
import { formatINR, formatShortDate } from '../lib/format'
import { useScope } from '../contexts/ScopeContext'

interface PreviewTx {
  tx_date: string
  description_raw: string
  merchant_normalized: string
  upi_handle?: string | null
  reference_no?: string | null
  amount: number
  direction: 'debit' | 'credit'
  tx_fingerprint: string
  category_slug: string
  categorization_source: string
  confidence: number
  is_internal_transfer?: boolean
  is_duplicate?: boolean
}

interface PreviewResponse {
  needs_column_mapping: boolean
  file_name: string
  file_hash: string
  file_type: 'csv' | 'xlsx' | 'xls' | 'pdf'
  source_institution: string
  row_count?: number
  new_count?: number
  duplicate_count?: number
  period_start?: string | null
  period_end?: string | null
  detected_columns?: string[]
  sample_rows?: string[][]
  warnings?: string[]
  transactions: PreviewTx[]
}

interface StatementHistory {
  id: string
  file_name: string
  file_type: string
  source_institution: string
  imported_count: number
  duplicate_count: number
  period_start: string | null
  period_end: string | null
  created_at: string
}

export function UploadPage() {
  const { householdId, activeHousehold } = useScope()
  const queryClient = useQueryClient()
  const [institution, setInstitution] = useState('auto')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<PreviewResponse | null>(null)
  const [colMap, setColMap] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [successMsg, setSuccessMsg] = useState<string | null>(null)
  const [dragActive, setDragActive] = useState(false)

  const historyQs = scopeQuery(householdId)
  const { data: history = [] } = useQuery<StatementHistory[]>({
    queryKey: ['statements', householdId],
    queryFn: () => apiRequest<StatementHistory[]>(`/api/statements${historyQs ? `?${historyQs}` : ''}`),
  })

  const previewMutation = useMutation({
    mutationFn: async ({ file, mapping }: { file: File; mapping?: Record<string, string> }) => {
      const form = new FormData()
      form.append('file', file)
      form.append('institution', institution)
      if (householdId) form.append('household_id', householdId)
      if (mapping) form.append('column_mapping', JSON.stringify(mapping))
      return apiRequest<PreviewResponse>('/api/statements/preview', { method: 'POST', body: form })
    },
    onSuccess: (res) => {
      setPreview(res)
      setError(null)
      setSuccessMsg(null)
    },
    onError: (err) => setError(err instanceof Error ? err.message : 'Failed to parse file.'),
  })

  const confirmMutation = useMutation({
    mutationFn: async (p: PreviewResponse) =>
      apiRequest<{ imported_count: number; duplicate_count: number }>('/api/statements/confirm', {
        method: 'POST',
        body: JSON.stringify({
          file_name: p.file_name,
          file_hash: p.file_hash,
          file_type: p.file_type,
          source_institution: p.source_institution,
          household_id: householdId,
          transactions: p.transactions,
        }),
      }),
    onSuccess: (res) => {
      setSuccessMsg(
        `Imported ${res.imported_count} new transaction(s)` +
          (res.duplicate_count > 0 ? ` (${res.duplicate_count} duplicate(s) skipped).` : '.')
      )
      setPreview(null)
      setSelectedFile(null)
      setColMap({})
      void queryClient.invalidateQueries({ queryKey: ['statements'] })
      void queryClient.invalidateQueries({ queryKey: ['analytics-summary'] })
      void queryClient.invalidateQueries({ queryKey: ['transactions'] })
      void queryClient.invalidateQueries({ queryKey: ['alerts'] })
      void queryClient.invalidateQueries({ queryKey: ['forecast'] })
    },
    onError: (err) => setError(err instanceof Error ? err.message : 'Import failed.'),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiRequest(`/api/statements/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['statements'] })
      void queryClient.invalidateQueries({ queryKey: ['analytics-summary'] })
      void queryClient.invalidateQueries({ queryKey: ['transactions'] })
      void queryClient.invalidateQueries({ queryKey: ['alerts'] })
      void queryClient.invalidateQueries({ queryKey: ['forecast'] })
    },
  })

  const handleFile = (file: File | undefined) => {
    if (!file) return
    setSelectedFile(file)
    setPreview(null)
    setColMap({})
    previewMutation.mutate({ file })
  }

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragActive(false)
    handleFile(e.dataTransfer.files?.[0])
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b editorial-line pb-5">
        <div>
          <h1 className="font-display text-3xl md:text-4xl tracking-tight text-[var(--accent)] uppercase">
            Upload
          </h1>
          <p className="text-sm text-[var(--ink-muted)] mt-1">
            Destination: <strong className="text-[var(--ink)]">{activeHousehold ? activeHousehold.name : 'Personal Account'}</strong>
          </p>
        </div>

        <select
          value={institution}
          onChange={(e) => setInstitution(e.target.value)}
          className="rounded-full px-4 py-2 text-sm editorial-input"
        >
          <option value="auto">Auto-detect bank / UPI app</option>
          <option value="hdfc">HDFC Bank</option>
          <option value="sbi">SBI</option>
          <option value="icici">ICICI Bank</option>
          <option value="phonepe">PhonePe</option>
          <option value="paytm">Paytm</option>
          <option value="gpay">Google Pay (GPay)</option>
        </select>
      </div>

      {/* Dropzone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragActive(true) }}
        onDragLeave={() => setDragActive(false)}
        onDrop={onDrop}
        className={`border-2 border-dashed p-12 text-center transition ${
          dragActive ? 'border-[var(--accent)] bg-[var(--accent)]/10' : 'editorial-line bg-[var(--surface)]'
        }`}
      >
        <div className="mx-auto mb-3 h-12 w-12 rounded-full border editorial-line text-[var(--accent)] flex items-center justify-center">
          <Upload className="h-5 w-5" />
        </div>
        <p className="text-base font-semibold">Drag & drop your bank or UPI statement here</p>
        <p className="text-xs text-[var(--ink-muted)] mt-1">
          Supports CSV, Excel (.xlsx/.xls), and digital (text-based) PDFs up to 10 MB
        </p>
        <label className="mt-5 inline-flex cursor-pointer items-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold editorial-pill-solid">
          <FileSpreadsheet className="h-4 w-4" />
          Choose File
          <input
            type="file"
            accept=".csv,.xlsx,.xls,.pdf"
            className="hidden"
            onChange={(e) => handleFile(e.target.files?.[0])}
          />
        </label>
        {previewMutation.isPending && (
          <p className="mt-4 text-xs text-[var(--accent)] font-semibold">Parsing and categorizing preview...</p>
        )}
      </div>

      {error && (
        <div className="border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-700 dark:text-rose-300">{error}</div>
      )}
      {successMsg && (
        <div className="border border-[var(--accent)]/40 bg-[var(--accent)]/10 px-4 py-3 text-sm font-medium flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-[var(--accent)]" />
          {successMsg}
        </div>
      )}

      {/* Manual Column Mapper */}
      {preview?.needs_column_mapping && preview.detected_columns && (
        <div className="editorial-card p-6 space-y-4">
          <h2 className="text-base font-bold">Map Statement Columns</h2>
          <p className="text-xs text-[var(--ink-muted)]">
            We couldn't auto-detect all columns in <strong>{preview.file_name}</strong>. Select which column maps to each field:
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {[
              { key: 'date', label: 'Date *' },
              { key: 'description', label: 'Description / Narration *' },
              { key: 'amount', label: 'Amount (single column)' },
              { key: 'debit', label: 'Debit / Withdrawal' },
              { key: 'credit', label: 'Credit / Deposit' },
              { key: 'reference', label: 'Reference / UTR' },
            ].map((field) => (
              <div key={field.key}>
                <label className="block text-xs font-medium text-[var(--ink-muted)] mb-1">{field.label}</label>
                <select
                  value={colMap[field.key] ?? ''}
                  onChange={(e) => setColMap((prev) => ({ ...prev, [field.key]: e.target.value }))}
                  className="w-full px-2.5 py-1.5 text-sm editorial-input"
                >
                  <option value="">— Skip —</option>
                  {preview.detected_columns?.map((col, idx) => (
                    <option key={idx} value={String(idx)}>{col}</option>
                  ))}
                </select>
              </div>
            ))}
          </div>
          <button
            type="button"
            onClick={() => selectedFile && previewMutation.mutate({ file: selectedFile, mapping: colMap })}
            className="rounded-full px-5 py-2 text-sm font-semibold editorial-pill-solid"
          >
            Re-parse with Mapping
          </button>
        </div>
      )}

      {/* Preview Table */}
      {preview && !preview.needs_column_mapping && (
        <div className="editorial-card overflow-hidden">
          <div className="p-5 border-b editorial-line flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-bold">Preview: {preview.file_name}</h2>
              <p className="text-xs text-[var(--ink-muted)] mt-0.5">
                Detected <strong className="uppercase">{preview.source_institution}</strong> ({preview.file_type.toUpperCase()}) ·{' '}
                {preview.new_count} new · {preview.duplicate_count} duplicate(s) skipped ·{' '}
                {formatShortDate(preview.period_start)} – {formatShortDate(preview.period_end)}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => { setPreview(null); setSelectedFile(null) }}
                className="rounded-full px-4 py-2 text-sm editorial-pill"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={confirmMutation.isPending || (preview.new_count ?? 0) === 0}
                onClick={() => confirmMutation.mutate(preview)}
                className="rounded-full px-5 py-2 text-sm font-semibold editorial-pill-solid disabled:opacity-50"
              >
                {confirmMutation.isPending ? 'Importing...' : `Import ${preview.new_count} Transaction(s)`}
              </button>
            </div>
          </div>

          <div className="overflow-x-auto max-h-96">
            <table className="w-full text-sm text-left">
              <thead className="bg-[var(--bg)] text-xs uppercase text-[var(--ink-muted)] sticky top-0 border-b editorial-line">
                <tr>
                  <th className="px-4 py-2.5">Date</th>
                  <th className="px-4 py-2.5">Merchant</th>
                  <th className="px-4 py-2.5">Category</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5 text-right">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y editorial-line">
                {preview.transactions.slice(0, 100).map((t, i) => (
                  <tr key={i} className={t.is_duplicate ? 'opacity-50' : ''}>
                    <td className="px-4 py-2 whitespace-nowrap text-xs text-[var(--ink-muted)]">{formatShortDate(t.tx_date)}</td>
                    <td className="px-4 py-2">
                      <div className="font-semibold">{t.merchant_normalized}</div>
                      <div className="text-[11px] text-[var(--ink-muted)] truncate max-w-xs">{t.description_raw}</div>
                    </td>
                    <td className="px-4 py-2 text-xs capitalize">{t.category_slug.replace('-', ' ')}</td>
                    <td className="px-4 py-2 text-xs">
                      {t.is_duplicate ? 'Duplicate' : t.is_internal_transfer ? 'Transfer' : 'New'}
                    </td>
                    <td className={`px-4 py-2 text-right font-semibold tabular-nums ${t.direction === 'credit' ? 'text-[var(--accent)]' : ''}`}>
                      {t.direction === 'credit' ? '+' : '-'}{formatINR(t.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Upload History */}
      <div className="editorial-card p-6">
        <h2 className="text-base font-bold mb-4">Import History</h2>
        {history.length === 0 ? (
          <p className="text-sm text-[var(--ink-muted)]">No statements imported yet in this workspace.</p>
        ) : (
          <div className="divide-y editorial-line">
            {history.map((s) => (
              <div key={s.id} className="py-3 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="font-semibold truncate">{s.file_name}</div>
                  <div className="text-xs text-[var(--ink-muted)]">
                    <span className="uppercase">{s.source_institution}</span> · {s.imported_count} imported · {s.duplicate_count} skipped ·{' '}
                    {formatShortDate(s.period_start)} – {formatShortDate(s.period_end)}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    if (confirm(`Delete "${s.file_name}" and all its transactions?`)) {
                      deleteMutation.mutate(s.id)
                    }
                  }}
                  className="p-2 text-[var(--ink-muted)] hover:text-[var(--accent)]"
                  title="Rollback import"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
