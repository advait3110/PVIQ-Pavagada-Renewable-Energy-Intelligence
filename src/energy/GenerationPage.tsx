import { useEffect, useMemo, useState } from 'react';
import { FiActivity, FiAlertTriangle, FiCheck, FiDatabase, FiDownload, FiFileText, FiUpload, FiZap, FiTrash2 } from 'react-icons/fi';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');
const STORAGE_KEY = 'pviq-generation-records';
type RecordRow = { generation_date: string; generation_mwh: number; original_value?: number; original_unit?: string; source_name: string; source_url?: string; imported_at?: string };
const format = (n: number) => n.toLocaleString('en-IN', { maximumFractionDigits: 2, minimumFractionDigits: 2 });


function parseCsvRow(row: string): string[] {
  const out: string[] = []; let cur = ''; let quoted = false;
  for (let i = 0; i < row.length; i++) {
    const ch = row[i];
    if (ch === '"') { if (quoted && row[i + 1] === '"') { cur += '"'; i++; } else quoted = !quoted; }
    else if (ch === ',' && !quoted) { out.push(cur.trim()); cur = ''; }
    else cur += ch;
  }
  out.push(cur.trim()); return out;
}
function normalizeDate(raw: string): string {
  const v = raw.trim(); let normalized = '';
  if (/^\d{4}-\d{2}-\d{2}/.test(v)) normalized = v.slice(0, 10);
  else if (/^\d{8}$/.test(v)) normalized = `${v.slice(0, 4)}-${v.slice(4, 6)}-${v.slice(6, 8)}`;
  const match = v.match(/^(\d{1,2})[\/.-](\d{1,2})[\/.-](\d{4})$/);
  if (match) normalized = `${match[3]}-${match[2].padStart(2, '0')}-${match[1].padStart(2, '0')}`;
  if (!normalized) throw new Error(`Unsupported date format: ${raw}`);
  const [year, month, day] = normalized.split('-').map(Number); const check = new Date(Date.UTC(year, month - 1, day));
  if (check.getUTCFullYear() !== year || check.getUTCMonth() !== month - 1 || check.getUTCDate() !== day) throw new Error(`Invalid calendar date: ${raw}`);
  return normalized;
}
function parseCsv(text: string, unit: string, source: string, sourceUrl: string): RecordRow[] {
  const lines = text.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  if (lines.length < 2) throw new Error('CSV needs a header and at least one data row.');
  const headers = parseCsvRow(lines[0]).map(h => h.toLowerCase().replace(/[^a-z0-9]/g, ''));
  const dateIx = headers.findIndex(h => ['date', 'generationdate', 'datetime', 'timestamp', 'day'].includes(h));
  const valueIx = headers.findIndex(h => ['generationmwh', 'actualgenerationmwh', 'energymwh', 'mwh', 'generationmu', 'energymu', 'generationgwh', 'energygwh', 'generationkwh', 'energykwh', 'actualgeneration', 'generation', 'energy', 'value'].includes(h));
  if (dateIx < 0 || valueIx < 0) throw new Error('Header needs a date column and generation column (e.g. date,generation_mwh).');
  if (!source.trim()) throw new Error('Enter the report/source name before importing.');
  const multiplier = unit === 'kWh' ? 0.001 : unit === 'GWh' || unit === 'MU' ? 1000 : 1;
  const seen = new Set<string>(); const result: RecordRow[] = [];
  for (const line of lines.slice(1)) {
    const cells = parseCsvRow(line); const rawDate = cells[dateIx]; const rawValue = (cells[valueIx] || '').replace(/,/g, '').trim();
    if (!rawDate || !rawValue) continue;
    const value = Number(rawValue); if (!Number.isFinite(value) || value < 0) throw new Error(`Invalid generation value on row: ${line}`);
    const date = normalizeDate(rawDate); if (seen.has(date)) throw new Error(`Duplicate date in uploaded file: ${date}`); seen.add(date);
    result.push({ generation_date: date, generation_mwh: value * multiplier, original_value: value, original_unit: unit, source_name: source.trim(), source_url: sourceUrl.trim() || undefined, imported_at: new Date().toISOString() });
  }
  if (!result.length) throw new Error('No valid records found.');
  return result.sort((a, b) => a.generation_date.localeCompare(b.generation_date));
}


function GenerationChart({ values, labels }: { values: number[]; labels: string[] }) {
  if (!values.length) return <div className="chart-empty"><FiZap /><span>Import actual generation records to display a chart.</span></div>;
  const w = 760, h = 240, pl = 45, pr = 14, pt = 18, pb = 34, plotH = h - pt - pb, plotW = w - pl - pr, max = Math.max(1, ...values) * 1.12;
  const points = values.map((v, i) => [pl + (values.length === 1 ? plotW / 2 : i / (values.length - 1) * plotW), pt + plotH - (v / max) * plotH]);
  const path = points.map((p, i) => `${i ? 'L' : 'M'} ${p[0]} ${p[1]}`).join(' '); const area = `${path} L ${points[points.length - 1][0]} ${pt + plotH} L ${points[0][0]} ${pt + plotH} Z`;
  const labelsToShow = new Set([0, Math.floor((labels.length - 1) / 3), Math.floor((labels.length - 1) * 2 / 3), labels.length - 1]);
  return <div className="chart-wrap"><svg viewBox={`0 0 ${w} ${h}`} className="line-chart" role="img" aria-label="Imported actual daily energy generation chart">
    {[0, .25, .5, .75, 1].map((t, i) => { const y = pt + plotH - t * plotH; return <g key={i}><line x1={pl} y1={y} x2={w - pr} y2={y} className="chart-grid" /><text x={pl - 8} y={y + 4} textAnchor="end" className="chart-y">{Math.round(max * (1 - i / 4))}</text></g>})}
    <defs><linearGradient id="actual-generation-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#18c98b" stopOpacity=".16" /><stop offset="100%" stopColor="#18c98b" stopOpacity="0" /></linearGradient></defs>
    <path d={area} fill="url(#actual-generation-fill)" /><path d={path} fill="none" stroke="#18c98b" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
    {points.map((p, i) => i === 0 || i === points.length - 1 ? <circle key={i} cx={p[0]} cy={p[1]} r="4" fill="var(--panel)" stroke="#18c98b" strokeWidth="2" /> : null)}
    {labels.map((label, i) => labelsToShow.has(i) ? <text key={i} x={points[i][0]} y={h - 10} textAnchor={i === 0 ? 'start' : i === labels.length - 1 ? 'end' : 'middle'} className="chart-x">{label}</text> : null)}
  </svg></div>;
}


export default function GenerationPage({ siteName }: { siteName: string }) {
  const [records, setRecords] = useState<RecordRow[]>(() => { try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]'); } catch { return []; } });
  const [sourceFilter, setSourceFilter] = useState('all'); const [unit, setUnit] = useState('MWh'); const [sourceName, setSourceName] = useState(''); const [sourceUrl, setSourceUrl] = useState(''); const [fileName, setFileName] = useState(''); const [selectedFile, setSelectedFile] = useState<File | null>(null); const [ceaReportDate, setCeaReportDate] = useState('2026-09-24'); const [ceaStartDate, setCeaStartDate] = useState('2026-09-24'); const [ceaEndDate, setCeaEndDate] = useState('2026-09-24'); const [error, setError] = useState<string | null>(null); const [status, setStatus] = useState<string | null>(null); const [busy, setBusy] = useState(false); const [cloudAvailable, setCloudAvailable] = useState(false);

  useEffect(() => { fetch(`${API_BASE}/api/actual-generation`).then(async r => { const data = await r.json(); if (!r.ok) throw new Error(data.detail || 'Could not load generation records.'); return data; }).then(data => { setCloudAvailable(Boolean(data.enabled)); if (data.enabled && Array.isArray(data.records)) { const cloud = data.records.map((r: any) => ({ generation_date: String(r.generation_date).slice(0, 10), generation_mwh: Number(r.generation_mwh), original_value: r.original_value===null?undefined:Number(r.original_value), original_unit: r.original_unit||undefined, source_name: r.source_name || 'Cloud records', source_url: r.source_url || undefined, imported_at: r.created_at || undefined })); setRecords(cloud); try { localStorage.setItem(STORAGE_KEY, JSON.stringify(cloud)); } catch { /* local storage may be blocked */ } } }).catch(() => { /* retain local cache if cloud is unavailable */ }); }, []);
  const sourceNames = Array.from(new Set(records.map(r => r.source_name))).sort(); const selected = sourceFilter === 'all' ? records : records.filter(r => r.source_name === sourceFilter);
  const daily = useMemo(() => { const map = new Map<string, RecordRow>(); selected.forEach(r => { const previous = map.get(r.generation_date); if (!previous || String(r.imported_at || '') >= String(previous.imported_at || '')) map.set(r.generation_date, r); }); return Array.from(map.values()).sort((a, b) => a.generation_date.localeCompare(b.generation_date)); }, [selected]);
  const total = daily.reduce((sum, r) => sum + r.generation_mwh, 0); const average = daily.length ? total / daily.length : null; const latest = daily[daily.length - 1] || null;
  const importFile = async () => {
    if (!selectedFile) { setError('Choose a CSV file first.'); return; }
    if (!sourceName.trim()) { setError('Enter the report/source name before importing.'); return; }
    setBusy(true); setError(null); setStatus(null);
    try {
      const parsed = parseCsv(await selectedFile.text(), unit, sourceName, sourceUrl);
      const response = await fetch(`${API_BASE}/api/actual-generation/import`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ site_name: siteName, records: parsed.map(({ generation_date, generation_mwh, original_value, original_unit, source_name, source_url }) => ({ generation_date, generation_mwh, original_value, original_unit, source_name, source_url })) })
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || 'Generation import failed.');
      const keys = new Set(parsed.map(r => `${r.generation_date}|${r.source_name}`));
      const merged = [...records.filter(r => !keys.has(`${r.generation_date}|${r.source_name}`)), ...parsed].sort((a, b) => a.generation_date.localeCompare(b.generation_date));
      setRecords(merged);
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(merged)); } catch { /* local storage may be blocked */ }
      setCloudAvailable(Boolean(body.stored));
      setStatus(`${parsed.length} CEA/source CSV record(s) imported${body.stored ? ' and saved to Supabase' : ' to browser storage'}.`);
    } catch (e: any) { setError(e?.message || 'Import failed.'); }
    finally { setBusy(false); }
  };

  const generateFromCea = async () => {
    if (!ceaReportDate) { setError('Select the CEA report date.'); return; }
    setBusy(true); setError(null); setStatus(null);
    try {
      const response = await fetch(`${API_BASE}/api/actual-generation/cea?report_date=${encodeURIComponent(ceaReportDate)}`, { method: 'POST' });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || 'CEA report extraction failed.');
      const row: RecordRow = {
        generation_date: body.record.generation_date,
        generation_mwh: Number(body.record.generation_mwh),
        original_value: Number(body.record.original_value),
        original_unit: body.record.original_unit,
        source_name: body.record.source_name,
        source_url: body.record.source_url,
        imported_at: new Date().toISOString()
      };
      const key = `${row.generation_date}|${row.source_name}`;
      const merged = [...records.filter(r => `${r.generation_date}|${r.source_name}` !== key), row].sort((a, b) => a.generation_date.localeCompare(b.generation_date));
      setRecords(merged);
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(merged)); } catch { /* local storage may be blocked */ }
      setCloudAvailable(Boolean(body.stored));
      setStatus(`CEA report ${row.generation_date}: ${format(row.original_value || 0)} MU (${format(row.generation_mwh)} MWh) extracted${body.stored ? ' and saved to Supabase' : ''}.`);
    } catch (e: any) { setError(e?.message || 'CEA generation failed.'); }
    finally { setBusy(false); }
  };
  const generateCeaRange = async () => {
    if (!ceaStartDate || !ceaEndDate) { setError('Select both the start and end dates.'); return; }
    if (ceaEndDate < ceaStartDate) { setError('End date must be on or after start date.'); return; }
    const span = Math.round((new Date(`${ceaEndDate}T00:00:00`).getTime() - new Date(`${ceaStartDate}T00:00:00`).getTime()) / 86400000) + 1;
    if (span > 31) { setError('Choose a maximum range of 31 days per batch.'); return; }
    setBusy(true); setError(null); setStatus(null);
    try {
      const params = new URLSearchParams({ start_date: ceaStartDate, end_date: ceaEndDate });
      const response = await fetch(`${API_BASE}/api/actual-generation/cea-range?${params.toString()}`, { method: 'POST' });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || 'CEA historical import failed.');
      const imported: RecordRow[] = (body.records || []).map((r: any) => ({
        generation_date: String(r.generation_date),
        generation_mwh: Number(r.generation_mwh),
        original_value: Number(r.original_value),
        original_unit: r.original_unit || 'MU',
        source_name: r.source_name,
        source_url: r.source_url,
        imported_at: new Date().toISOString(),
      }));
      const keys = new Set(imported.map(r => `${r.generation_date}|${r.source_name}`));
      const merged = [...records.filter(r => !keys.has(`${r.generation_date}|${r.source_name}`)), ...imported]
        .sort((a, b) => a.generation_date.localeCompare(b.generation_date));
      setRecords(merged);
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(merged)); } catch { /* local storage may be blocked */ }
      setCloudAvailable(Boolean(body.enabled));
      const skippedPreview = (body.skipped || []).slice(0, 5).map((x: any) => `${x.date}: ${x.reason}`).join(' | ');
      setStatus(`${body.imported_count || 0} verified CEA record(s) imported${body.stored ? ' and saved to Supabase' : ''}; ${body.skipped_count || 0} date(s) skipped.${skippedPreview ? ` First skipped dates: ${skippedPreview}` : ''}`);
    } catch (e: any) { setError(e?.message || 'CEA historical import failed.'); }
    finally { setBusy(false); }
  };

  const deleteRecord = async (row: RecordRow) => {
    const confirmed = window.confirm(`Delete the ${row.source_name} generation record for ${row.generation_date}? This cannot be undone.`);
    if (!confirmed) return;
    setBusy(true); setError(null); setStatus(null);
    try {
      if (cloudAvailable) {
        const params = new URLSearchParams({ generation_date: row.generation_date, source_name: row.source_name });
        const response = await fetch(`${API_BASE}/api/actual-generation?${params.toString()}`, { method: 'DELETE' });
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.detail || 'Could not delete the record from Supabase.');
      }
      const updated = records.filter(r => !(r.generation_date === row.generation_date && r.source_name === row.source_name));
      setRecords(updated);
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(updated)); } catch { /* local storage may be blocked */ }
      setStatus(`Deleted ${row.generation_date} record from ${row.source_name}.`);
    } catch (e: any) {
      setError(e?.message || 'Record deletion failed.');
    } finally { setBusy(false); }
  };

  const exportCsv = () => {
    if (!records.length) { window.alert('No generation data to export.'); return; }
    const quote = (value: string) => `"${value.replace(/"/g, '""')}"`;
    const rows = ['generation_date,generation_mwh,original_value,original_unit,source_name,source_url', ...records.map(r => [r.generation_date, r.generation_mwh, r.original_value ?? '', r.original_unit || '', quote(r.source_name), quote(r.source_url || '')].join(','))];
    const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8' }); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = 'pavagada-generation-records.csv'; a.click(); URL.revokeObjectURL(url);
  };
  return <div className="generation-page"><div className="generation-explainer"><FiDatabase /><div><b>Actual plant generation data — source required</b><p>Import a CSV exported from a genuine published source (for example, an official generation report). This page does not create production values. Imported records remain labelled with their source and unit conversion.</p></div></div>
    <div className="stats-grid compact-grid"><div className="stat-card"><div className="stat-top"><div className="stat-icon blue"><FiDatabase /></div><span className="stat-label">Records loaded</span></div><div className="stat-value">{records.length.toLocaleString('en-IN')}<small>rows</small></div><div className="stat-note">Imported records</div></div><div className="stat-card"><div className="stat-top"><div className="stat-icon green"><FiZap /></div><span className="stat-label">Period total</span></div><div className="stat-value">{daily.length ? format(total) : '—'}<small>MWh</small></div><div className="stat-note">Selected records · summed</div></div><div className="stat-card"><div className="stat-top"><div className="stat-icon violet"><FiFileText /></div><span className="stat-label">Daily average</span></div><div className="stat-value">{average === null ? '—' : format(average)}<small>MWh/day</small></div><div className="stat-note">Across selected dates</div></div><div className="stat-card"><div className="stat-top"><div className="stat-icon amber"><FiActivity /></div><span className="stat-label">Latest record</span></div><div className="stat-value">{latest ? format(latest.generation_mwh) : '—'}<small>MWh</small></div><div className="stat-note">{latest?.generation_date || 'No records loaded'}</div></div></div>
    <section className="panel generation-import-panel"><div className="panel-head"><div><h3>Generate from official CEA report</h3><p>Fetch and extract Pavagada park-level actual generation from a dated CEA PDF report.</p></div><span className={`cloud-status-badge ${cloudAvailable?'cloud':'local'}`}>{cloudAvailable?'SUPABASE CONNECTED':'LOCAL STORAGE'}</span></div><div className="generation-form"><label>CEA report date<input type="date" value={ceaReportDate} onChange={(e:any) => setCeaReportDate(e.target.value)} /></label><div className="generation-action"><button className="button primary" type="button" onClick={generateFromCea} disabled={busy}><FiZap /> {busy ? 'Generating…' : 'Generate from CEA'}</button></div></div><p className="csv-help">The extractor verifies the Pavagada aggregate capacity row in the official report. It does not generate synthetic values. The selected report date must exist on the CEA publication server.</p><div className="panel-head" style={{marginTop: '22px'}}><div><h3>Historical CEA date-range import</h3><p>Fetch up to 31 daily reports in one batch. Missing or unverified reports are skipped.</p></div></div><div className="generation-form"><label>Start date<input type="date" value={ceaStartDate} onChange={e => setCeaStartDate(e.target.value)} /></label><label>End date<input type="date" value={ceaEndDate} onChange={e => setCeaEndDate(e.target.value)} /></label><div className="generation-action"><button className="button primary" type="button" onClick={generateCeaRange} disabled={busy}><FiDownload /> {busy ? 'Processing date range…' : 'Import CEA date range'}</button></div></div><p className="csv-help">Only the explicitly labelled PAVAGADA Solar Park aggregate row is eligible. The importer never substitutes station or Karnataka totals. Each verified row is upserted by site, date and source.</p><div className="panel-head" style={{marginTop: '22px'}}><div><h3>Or import generation CSV</h3><p>Required columns: date and generation value</p></div></div><div className="generation-form"><label>Source / report name<input value={sourceName} onChange={(e:any) => setSourceName(e.target.value)} placeholder="Name the official report/source used" /></label><label>Source URL (optional)<input value={sourceUrl} onChange={(e:any) => setSourceUrl(e.target.value)} placeholder="Official report or download URL" /></label><label>Unit in uploaded file<select value={unit} onChange={(e:any) => setUnit(e.target.value)}><option value="MWh">MWh</option><option value="kWh">kWh</option><option value="GWh">GWh</option><option value="MU">MU (million units)</option></select></label><label className="upload-label">CSV file<input type="file" accept=".csv,text/csv" onChange={(e:any) => { const file = e.target.files?.[0] || null; setSelectedFile(file); setFileName(file?.name || ''); setError(null); setStatus(null); }} /><small>{fileName || 'Select a CSV with one row per day'}</small></label></div><div className="csv-help"><b>Accepted header examples</b><a className="csv-template-link" href="/actual-generation-import-template.csv" download>Download blank CSV template</a><code>date,generation_mwh</code><code>generation_date,actual_generation</code><code>date,energy_mwh</code><span>Dates: YYYY-MM-DD, YYYYMMDD or DD/MM/YYYY. Duplicate dates in uploaded file are rejected. Values are converted to MWh.</span></div><button className="button secondary" type="button" onClick={importFile} disabled={busy || !selectedFile}><FiUpload /> {busy ? 'Importing…' : 'Import selected CSV'}</button>{busy && <div className="inline-info"><FiUpload /> Processing and saving generation records…</div>}{error && <div className="inline-error"><FiAlertTriangle />{error}</div>}{status && <div className="snapshot-result"><FiCheck />{status}</div>}</section>
    <div className="content-grid generation-grid"><section className="panel"><div className="panel-head"><div><h3>Daily generation trend</h3><p>Actual imported values · MWh</p></div></div><div className="generation-chart-head"><label>Source<select className="range-select" value={sourceFilter} onChange={(e:any) => setSourceFilter(e.target.value)}><option value="all">All sources · latest record per date</option>{sourceNames.map(name => <option key={name} value={name}>{name}</option>)}</select></label><button className="button secondary" onClick={exportCsv}><FiDownload /> Export</button></div><GenerationChart values={daily.map(r => r.generation_mwh)} labels={daily.map(r => r.generation_date)} /><div className="chart-footer"><span>Source-imported only · no synthetic values</span><span>{daily.length} dates</span></div></section><section className="panel"><div className="panel-head"><div><h3>Imported records</h3><p>Latest 15 rows</p></div></div><div className="generation-table-wrap"><table className="generation-table"><thead><tr><th>Date</th><th>Energy</th><th>Original</th><th>Source</th><th aria-label="Actions">Action</th></tr></thead><tbody>{records.slice().sort((a, b) => b.generation_date.localeCompare(a.generation_date)).slice(0, 15).map((r, i) => <tr key={`${r.generation_date}-${r.source_name}-${i}`}><td>{r.generation_date}</td><td>{format(r.generation_mwh)} MWh</td><td>{r.original_value===undefined?'—':`${format(r.original_value)} ${r.original_unit||''}`}</td><td title={r.source_name}>{r.source_name}</td><td><button type="button" className="generation-delete-button" style={{ border: '1px solid rgba(239,68,68,.35)', background: 'rgba(239,68,68,.08)', color: '#ef6464', borderRadius: 8, padding: '8px 10px', cursor: busy ? 'not-allowed' : 'pointer', display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }} title={`Delete ${r.source_name} record for ${r.generation_date}`} aria-label={`Delete ${r.source_name} record for ${r.generation_date}`} onClick={() => deleteRecord(r)} disabled={busy}><FiTrash2 /></button></td></tr>)}{!records.length && <tr><td colSpan={5} className="table-empty">No actual generation records imported yet.</td></tr>}</tbody></table></div></section></div>
    <div className="generation-note"><FiAlertTriangle /><span>Actual generation data is not connected to Pavagada SCADA. This importer accepts source-backed published records. If Supabase is configured, records are upserted to cloud storage; otherwise they remain in this browser's local storage.</span></div>
  </div>;
}
