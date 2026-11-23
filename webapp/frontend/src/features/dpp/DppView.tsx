import { useState, type ReactNode } from 'react'
import type { DppEvent, DppRecord, LifecycleStatus } from '../../api/endpoints'
import { CopyIcon } from '../../components/icons'
import { WASTE_STREAMS, flattenLeaves, percent, rows, statusLabel, unitLabel, type Row } from '../../lib/dpp'
import { formatDateTime, shortHash } from '../../lib/format'
import { KeyValueTable, Section } from './KeyValueTable'

// The passport as PT2 decodes it. Fields the schema marks as required can still be missing in
// a DPP signed by someone else, so everything below reads them defensively.
type Product = DppRecord['decoded']['credentialSubject']

const STATUS_STYLES: Record<LifecycleStatus, string> = {
  MANUFACTURED: 'bg-slate-100 text-slate-700',
  IN_TRANSIT: 'bg-blue-100 text-blue-800',
  IN_STORE: 'bg-indigo-100 text-indigo-800',
  SOLD: 'bg-amber-100 text-amber-800',
  REUSED: 'bg-purple-100 text-purple-800',
  RECYCLED: 'bg-brand-100 text-brand-800',
}

export function StatusBadge({ status }: { status: LifecycleStatus }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs leading-5 font-semibold ${STATUS_STYLES[status] ?? STATUS_STYLES.MANUFACTURED}`}>
      {statusLabel(status)}
    </span>
  )
}

function formatDate(iso: string | undefined): string | undefined {
  if (!iso) return undefined
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

function measure(m: { value?: number; unit?: string } | undefined): string | undefined {
  return m?.value === undefined ? undefined : `${m.value} ${unitLabel(m.unit ?? '')}`.trim()
}

// The DPP's author chooses this address: only http(s) becomes a link (no javascript:, data:…).
function isWebAddress(value: string | undefined): boolean {
  try {
    const { protocol } = new URL(value ?? '')
    return protocol === 'http:' || protocol === 'https:'
  } catch {
    return false
  }
}

function manufacturerOf(p: Product | undefined) {
  return p?.relatedParty?.find((r) => r.role === 'manufacturer')?.party
}

/** Short identity of a DPP: product name, manufacturer and status. Used by the close screen too. */
export function DppHeader({ dpp }: { dpp: DppRecord }) {
  const p = dpp.decoded?.credentialSubject
  const maker = manufacturerOf(p)?.name ?? dpp.decoded?.issuer?.name
  return (
    <div className="rounded-2xl bg-gradient-to-br from-brand-600 to-emerald-800 p-6 text-white shadow-lg shadow-brand-900/10">
      <p className="text-xs font-semibold tracking-wide text-brand-100 uppercase">Digital product passport</p>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold sm:text-3xl">{p?.name ?? 'Unnamed product'}</h1>
        <span className="inline-flex shrink-0 rounded-full bg-white p-1"><StatusBadge status={dpp.status} /></span>
      </div>
      <p className="mt-1 text-brand-50/90">
        {[maker, p?.batchNumber && `Batch ${p.batchNumber}`].filter(Boolean).join(' · ')}
      </p>
    </div>
  )
}

function RecyclingSection({ p }: { p: Product | undefined }) {
  const c = p?.characteristics
  if (!c) return null
  const stream = WASTE_STREAMS[c.wasteStream]
  return (
    <Section title="Recycling">
      {stream && (
        <div className="mb-2 flex items-center gap-3 rounded-xl bg-slate-50 p-3">
          <span className={`h-8 w-8 shrink-0 rounded-lg ${stream.className}`} aria-hidden="true" />
          <span className="font-semibold text-slate-900">{stream.label}</span>
        </div>
      )}
      <KeyValueTable rows={rows([
        ['Recyclable', c.recyclable === undefined ? undefined : c.recyclable ? 'Yes' : 'No'],
        ['Instructions', c.recyclingInstructions],
      ])} />
    </Section>
  )
}

function MaterialsTable({ materials }: { materials: NonNullable<Product['packaging']>['materialUsed'] | undefined }) {
  if (!materials?.length) return null
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
            <th className="py-2 pr-3 font-medium">Part</th>
            <th className="py-2 pr-3 font-medium">Material</th>
            <th className="py-2 pr-3 text-right font-medium">Share</th>
            <th className="py-2 pr-3 text-right font-medium">Recycled</th>
            <th className="py-2 text-right font-medium">Hazardous</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {materials.map((m, i) => (
            <tr key={`${m.name}-${i}`}>
              <td className="py-2 pr-3 text-slate-900">{m.name}</td>
              <td className="py-2 pr-3 text-slate-700">
                {m.materialType?.name ?? '—'}
                {m.materialType?.code && <span className="ml-1 text-xs text-slate-400">({m.materialType.code})</span>}
              </td>
              <td className="py-2 pr-3 text-right whitespace-nowrap tabular-nums">{typeof m.massFraction === 'number' ? percent(m.massFraction) : '—'}</td>
              <td className="py-2 pr-3 text-right whitespace-nowrap tabular-nums">{typeof m.recycledMassFraction === 'number' ? percent(m.recycledMassFraction) : '—'}</td>
              <td className="py-2 text-right">{m.hazardous === undefined ? '—' : m.hazardous ? 'Yes' : 'No'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function FootprintSection({ p }: { p: Product | undefined }) {
  const claims = p?.performanceClaim ?? []
  if (claims.length === 0) return null
  return (
    <Section title="Carbon footprint">
      <ul className="space-y-3">
        {claims.map((c, i) => {
          const standard = c.referenceCriteria?.[0]
          return (
            <li key={c.id ?? i}>
              <p className="text-sm font-medium text-slate-900">{c.name}</p>
              <KeyValueTable rows={rows([
                ...(c.claimedPerformance ?? []).map((perf): [string, unknown] => [perf.metric?.name ?? 'Value', measure(perf.measure)]),
                ['Date', formatDate(c.claimDate)],
              ])} />
              {standard && (isWebAddress(standard.id) ? (
                <a href={standard.id} target="_blank" rel="noreferrer" className="text-xs font-medium text-brand-700 hover:underline">
                  {standard.name || standard.id}
                </a>
              ) : (
                <span className="text-xs font-medium text-slate-600">{standard.name || standard.id}</span>
              ))}
            </li>
          )
        })}
      </ul>
    </Section>
  )
}

function VerificationSection({ dpp }: { dpp: DppRecord }) {
  const [copied, setCopied] = useState(false)
  const copy = () => {
    navigator.clipboard?.writeText(dpp.credentialDigest).then(() => setCopied(true), () => {})
  }
  return (
    <Section title="Verification">
      <KeyValueTable rows={rows([
        ['Version', dpp.version],
        ['Blockchain anchoring', dpp.anchorTxHash ? shortHash(dpp.anchorTxHash, 10, 6) : 'Pending'],
        ['Issuer', dpp.decoded?.issuer?.id],
        ['Created', dpp.createdAt && formatDateTime(dpp.createdAt)],
        ['Updated', dpp.updatedAt && formatDateTime(dpp.updatedAt)],
      ])} />
      {dpp.credentialDigest && (
        <div className="mt-2 flex items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2 text-sm">
          <span className="text-slate-500">Credential hash</span>
          <span className="flex items-center gap-2 font-mono text-xs text-slate-800">
            {shortHash(dpp.credentialDigest, 10, 6)}
            <button type="button" onClick={copy} aria-label="Copy credential hash" className="text-slate-400 hover:text-slate-700">
              <CopyIcon className="h-4 w-4" />
            </button>
            {copied && <span className="text-brand-700">Copied</span>}
          </span>
        </div>
      )}
    </Section>
  )
}

/** When it happened, as the signed event says; when PT2 recorded it only if the event has no time. */
const eventTime = (e: DppEvent) => e.epcisEvent?.eventTime ?? e.recordedAt

function Journey({ events }: { events: DppEvent[] }) {
  if (events.length === 0) return null
  return (
    <Section title="Journey">
      <ol className="relative ml-2 border-l-2 border-brand-100">
        {events.map((e) => (
          <li key={e.eventId} className="relative mb-4 pl-5 last:mb-0">
            <span className="absolute top-1.5 -left-[7px] h-3 w-3 rounded-full bg-brand-600 ring-4 ring-white" aria-hidden="true" />
            <p className="text-sm font-semibold text-slate-900">{statusLabel(e.newStatus)}</p>
            <p className="text-xs text-slate-500">{formatDateTime(eventTime(e))}</p>
          </li>
        ))}
      </ol>
    </Section>
  )
}

function allData(dpp: DppRecord): Row[] {
  return [
    ...rows([
      ['dppId', dpp.dppId], ['productId', dpp.productId], ['status', dpp.status], ['version', dpp.version],
      ['credentialDigest', dpp.credentialDigest], ['anchorTxHash', dpp.anchorTxHash],
      ['createdAt', dpp.createdAt], ['updatedAt', dpp.updatedAt],
    ]),
    ...flattenLeaves(dpp.decoded),
  ]
}

/**
 * The whole passport, readable: sections with two-column tables, the journey and all data.
 * `action` (e.g. the Recycle panel) goes right under the header.
 */
export function DppView({ dpp, events, action }: { dpp: DppRecord; events: DppEvent[] | null; action?: ReactNode }) {
  const p = dpp.decoded?.credentialSubject
  const maker = manufacturerOf(p)
  const pack = p?.packaging
  return (
    <div className="space-y-4">
      <DppHeader dpp={dpp} />
      {action}
      <div className="grid gap-4 md:grid-cols-2">
        <RecyclingSection p={p} />
        <Section title="Product">
          <KeyValueTable rows={rows([
            ['Name', p?.name],
            ['Category', p?.productCategory?.map((c) => c.name).filter(Boolean).join(', ')],
            ['Production date', formatDate(p?.productionDate)],
            ['Country', p?.countryOfProduction?.countryName ?? p?.countryOfProduction?.countryCode],
            ['Facility', p?.producedAtFacility?.name],
            ['Item number', p?.itemNumber],
          ])} />
        </Section>
        <Section title="Manufacturer">
          <KeyValueTable rows={rows([
            ['Name', maker?.name ?? dpp.decoded?.issuer?.name],
            ['Registered id', maker?.registeredId],
            ['Country', maker?.registrationCountry?.countryCode],
          ])} />
        </Section>
        {pack && (
          <Section title="Packaging">
            <KeyValueTable rows={rows([
              ['Description', pack.description],
              ['Weight', measure(pack.dimensions?.weight)],
              ['Volume', measure(pack.dimensions?.volume)],
            ])} />
            <MaterialsTable materials={pack.materialUsed} />
          </Section>
        )}
        <FootprintSection p={p} />
        <VerificationSection dpp={dpp} />
      </div>
      {events && <Journey events={events} />}
      <details className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <summary className="cursor-pointer text-base font-bold text-slate-900">All data</summary>
        <div className="mt-3">
          <KeyValueTable rows={allData(dpp)} paths />
        </div>
      </details>
    </div>
  )
}
