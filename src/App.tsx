import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  FiActivity, FiAlertTriangle, FiArrowUpRight, FiBarChart2, FiCheck, FiCloud,
  FiDatabase, FiDownload, FiDroplet, FiExternalLink, FiEye, FiGlobe, FiHome,
  FiMapPin, FiMenu, FiMoon, FiRefreshCw, FiSearch, FiSun, FiThermometer,
  FiWind, FiZap,
} from 'react-icons/fi';
import GenerationPage from './energy/GenerationPage';


const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const SITE = { name: 'Pavagada Solar Park', region: 'Tumakuru district, Karnataka, India', lat: 14.10, lon: 77.26, capacity: 2050 };

type Weather = any;
type History = any;
type PVGIS = any;


type PageId = 'overview' | 'generation' | 'weather' | 'solar' | 'solarEstimate' | 'forecastAccuracy' | 'model' | 'alerts' | 'sources';
const nav = [
  { id: 'overview' as PageId, label: 'Plant Overview', icon: FiHome, group: 'MONITOR' },
  { id: 'generation' as PageId, label: 'Actual Generation', icon: FiBarChart2, group: 'MONITOR' },
  { id: 'weather' as PageId, label: 'Weather & Environment', icon: FiCloud, group: 'MONITOR' },
  { id: 'solar' as PageId, label: 'Solar Intelligence', icon: FiSun, group: 'ANALYTICS' },
  { id: 'solarEstimate' as PageId, label: 'Solar Generation Estimation', icon: FiZap, group: 'ANALYTICS' },
  { id: 'forecastAccuracy' as PageId, label: 'Forecast Accuracy', icon: FiActivity, group: 'ANALYTICS' },
  { id: 'model' as PageId, label: 'PV Generation Model', icon: FiBarChart2, group: 'ANALYTICS' },
  { id: 'alerts' as PageId, label: 'Alerts & Insights', icon: FiAlertTriangle, group: 'OPERATIONS' },
  { id: 'sources' as PageId, label: 'Data Sources', icon: FiDatabase, group: 'SYSTEM' },
];


const weatherCodeLabel = (code?: number) => {
  if (code === undefined || code === null) return 'Weather unavailable';
  if (code === 0) return 'Clear sky';
  if ([1, 2].includes(code)) return 'Mostly clear';
  if (code === 3) return 'Overcast';
  if ([45, 48].includes(code)) return 'Fog';
  if ([51, 53, 55, 56, 57].includes(code)) return 'Drizzle';
  if ([61, 63, 65, 66, 67, 80, 81, 82].includes(code)) return 'Rain';
  if ([71, 73, 75, 77, 85, 86].includes(code)) return 'Snow';
  if ([95, 96, 99].includes(code)) return 'Thunderstorm';
  return 'Variable conditions';
};

const num = (value: any, digits = 0) => value === null || value === undefined || !Number.isFinite(Number(value)) ? '—' : Number(value).toLocaleString('en-IN', { maximumFractionDigits: digits, minimumFractionDigits: digits });
const fmtTime = (value?: string) => value ? new Date(value).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—';
const fmtDate = (value?: string) => value ? new Date(`${value}T12:00:00`).toLocaleDateString('en-IN', { weekday: 'short', day: '2-digit', month: 'short' }) : '—';
const safeArray = (value: any) => Array.isArray(value) ? value : [];

async function api<T = any>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { signal, headers: { Accept: 'application/json' } });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try { const body = await response.json(); detail = body.detail || detail; } catch { /* keep response message */ }
    throw new Error(detail);
  }
  return response.json();
}


function LineChart({ values, labels, color = '#22c55e', fill = true, height = 220, unit = '', emptyLabel = 'Waiting for real API data' }: { values: number[], labels: string[], color?: string, fill?: boolean, height?: number, unit?: string, emptyLabel?: string }) {
  const clean = values.map(v => Number.isFinite(v) ? v : 0);
  if (!clean.length) return <div className="chart-empty"><FiActivity /><span>{emptyLabel}</span></div>;
  const w = 760, padL = 44, padR = 16, padT = 18, padB = 34, plotH = height - padT - padB, plotW = w - padL - padR;
  const max = Math.max(1, ...clean) * 1.12;
  const points = clean.map((v, i) => [padL + (clean.length === 1 ? plotW / 2 : (i / (clean.length - 1)) * plotW), padT + plotH - (v / max) * plotH]);
  const path = points.map((p, i) => `${i ? 'L' : 'M'} ${p[0].toFixed(2)} ${p[1].toFixed(2)}`).join(' ');
  const area = `${path} L ${points[points.length - 1][0]} ${padT + plotH} L ${points[0][0]} ${padT + plotH} Z`;
  const grid = [0, .25, .5, .75, 1].map(t => padT + plotH - t * plotH);
  const labelIdx = new Set([0, Math.floor((labels.length - 1) / 3), Math.floor((labels.length - 1) * 2 / 3), labels.length - 1]);
  return <div className="chart-wrap"><svg className="line-chart" viewBox={`0 0 ${w} ${height}`} role="img" aria-label="Data chart">
    <defs><linearGradient id={`area-${color.replace('#','')}`} x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor={color} stopOpacity=".18"/><stop offset="100%" stopColor={color} stopOpacity=".015"/></linearGradient></defs>
    {grid.map((y, i) => <g key={i}><line x1={padL} y1={y} x2={w-padR} y2={y} className="chart-grid"/><text x={padL-9} y={y+4} className="chart-y" textAnchor="end">{num(max * (1-i/4), 0)}{unit}</text></g>)}
    {fill && <path d={area} fill={`url(#area-${color.replace('#','')})`} />}
    <path d={path} stroke={color} strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    {points.map((p, i) => i === points.length-1 || i === 0 || i === Math.floor(points.length/2) ? <circle key={i} cx={p[0]} cy={p[1]} r="4" fill="var(--panel)" stroke={color} strokeWidth="2.3"/> : null)}
    {labels.map((l, i) => labelIdx.has(i) ? <text key={i} x={points[i][0]} y={height-10} textAnchor={i === 0 ? 'start' : i === labels.length-1 ? 'end' : 'middle'} className="chart-x">{l}</text> : null)}
  </svg></div>;
}


function BarChart({ values, labels, color = '#f59e0b', height = 200 }: { values: number[], labels: string[], color?: string, height?: number }) {
  if (!values.length) return <div className="chart-empty"><FiBarChart2 /><span>Waiting for real API data</span></div>;
  const w = 760, padL = 34, padR = 18, padT = 16, padB = 30, plotH = height-padT-padB, plotW = w-padL-padR;
  const max = Math.max(1, ...values) * 1.12;
  const gap = Math.max(3, plotW / values.length * .24), bw = plotW / values.length - gap;
  return <div className="chart-wrap"><svg className="line-chart" viewBox={`0 0 ${w} ${height}`} role="img" aria-label="Bar chart">
    {[0,.25,.5,.75,1].map((t,i)=>{const y=padT+plotH-t*plotH; return <g key={i}><line x1={padL} y1={y} x2={w-padR} y2={y} className="chart-grid"/><text x={padL-5} y={y+4} className="chart-y" textAnchor="end">{num(max*(1-i/4),0)}</text></g>})}
    {values.map((v,i)=>{const x=padL+i*(plotW/values.length)+gap/2, h=(v/max)*plotH, y=padT+plotH-h; return <g key={i}><rect x={x} y={y} width={bw} height={h} rx={4} fill={color} opacity={i===values.length-1?1:.72}/><text x={x+bw/2} y={height-9} className="chart-x" textAnchor="middle">{labels[i]}</text></g>})}
  </svg></div>;
}


function Card({ title, subtitle, children, className = '' }: { title: string, subtitle?: string, children: any, className?: string }) {
  return <section className={`panel ${className}`}><div className="panel-head"><div><h3>{title}</h3>{subtitle && <p>{subtitle}</p>}</div></div>{children}</section>;
}
function Stat({ title, value, unit, note, icon: Icon, tone = 'green', footnote }: any) {
  return <div className="stat-card"><div className="stat-top"><div className={`stat-icon ${tone}`}><Icon /></div><span className="stat-label">{title}</span></div><div className="stat-value">{value}<small>{unit}</small></div><div className="stat-note">{note}</div>{footnote && <div className="stat-footnote">{footnote}</div>}</div>;
}
function Skeleton({ height = 220 }: { height?: number }) { return <div className="skeleton" style={{ height }}><span className="skeleton-label">Loading real data…</span></div>; }


export default function App() {
  const [page, setPage] = useState<PageId>('overview');
  const [theme, setTheme] = useState<'dark'|'light'>(() => (localStorage.getItem('pavagada-theme') as 'dark'|'light') || 'dark');
  const [weather, setWeather] = useState<Weather | null>(null);
  const [history, setHistory] = useState<History | null>(null);
  const [solarEstimate, setSolarEstimate] = useState<any>(null);
  const [solarEstimateBusy, setSolarEstimateBusy] = useState(false);
  const [solarEstimateError, setSolarEstimateError] = useState<string | null>(null);
  const [solarEstimateSettings, setSolarEstimateSettings] = useState({ capacity: 2050, performanceRatio: 0.90, temperatureCoefficient: -0.004, noct: 45 });
  const [accuracyDays, setAccuracyDays] = useState(30);
  const [accuracyData, setAccuracyData] = useState<any>(null);
  const [accuracyBusy, setAccuracyBusy] = useState(false);
  const [accuracyError, setAccuracyError] = useState<string | null>(null);
  const [pvgis, setPvgis] = useState<PVGIS | null>(null);
  const [sources, setSources] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [weatherError, setWeatherError] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [modelError, setModelError] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [modelSettings, setModelSettings] = useState({ peakpower: 1000, loss: 14, angle: 15, aspect: 0, year: 2023 });
  const [modelBusy, setModelBusy] = useState(false);
  const [nasaPower, setNasaPower] = useState<any>(null);
  const [nasaBusy, setNasaBusy] = useState(false);
  const [nasaError, setNasaError] = useState<string | null>(null);
  const [snapshotBusy, setSnapshotBusy] = useState(false);
  const [snapshotMessage, setSnapshotMessage] = useState<string | null>(null);
  const [snapshotHistory, setSnapshotHistory] = useState<any[]>([]);
  const [snapshotHistoryEnabled, setSnapshotHistoryEnabled] = useState(false);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);
  const [historyDays, setHistoryDays] = useState(7);

  useEffect(() => { document.documentElement.dataset.theme = theme; localStorage.setItem('pavagada-theme', theme); }, [theme]);

  const fetchWeather = useCallback(async (silent = false) => {
    if (!silent) setRefreshing(true);
    setWeatherError(null); setHistoryError(null); setError(null);
    const tasks = await Promise.allSettled([api('/api/weather'), api(`/api/history?days=${historyDays}`), api('/api/sources')]);
    if (tasks[0].status === 'fulfilled') setWeather(tasks[0].value); else setWeatherError(tasks[0].reason?.message || 'Open-Meteo unavailable');
    if (tasks[1].status === 'fulfilled') setHistory(tasks[1].value); else setHistoryError(tasks[1].reason?.message || 'Historical API unavailable');
    if (tasks[2].status === 'fulfilled') setSources(tasks[2].value.sources || []);
    if (tasks.every(t => t.status === 'rejected')) setError('Backend is unreachable. Start the API service on port 8000 and refresh.');
    setLastRefresh(new Date()); setLoading(false); setRefreshing(false);
  }, [historyDays]);

  useEffect(() => { fetchWeather(); }, [fetchWeather]);
  useEffect(() => { const timer = window.setInterval(() => fetchWeather(true), 15 * 60 * 1000); return () => window.clearInterval(timer); }, [fetchWeather]);

  const fetchSolarEstimate = useCallback(async (settings = solarEstimateSettings) => {
    setSolarEstimateBusy(true);
    setSolarEstimateError(null);
    const qs = new URLSearchParams({
      system_capacity_mw: String(settings.capacity),
      performance_ratio: String(settings.performanceRatio),
      temperature_coefficient: String(settings.temperatureCoefficient),
      noct_c: String(settings.noct),
    });
    try {
      const result = await api(`/api/solar-generation-estimate?${qs.toString()}`);
      setSolarEstimate(result);
    } catch (e: any) {
      setSolarEstimateError(e?.message || 'Solar generation estimate unavailable');
    } finally {
      setSolarEstimateBusy(false);
    }
  }, [solarEstimateSettings]);

  useEffect(() => {
    if (page === 'solarEstimate') fetchSolarEstimate();
  }, [page]);

  const fetchForecastAccuracy = useCallback(async () => {
    setAccuracyBusy(true);
    setAccuracyError(null);
    try {
      const result = await api(`/api/forecast-accuracy?days=${accuracyDays}`);
      setAccuracyData(result);
    } catch (e: any) {
      setAccuracyError(e?.message || 'Forecast accuracy evaluation unavailable');
    } finally {
      setAccuracyBusy(false);
    }
  }, [accuracyDays]);

  useEffect(() => {
    if (page === 'forecastAccuracy') fetchForecastAccuracy();
  }, [page, fetchForecastAccuracy]);

  const fetchPVModel = useCallback(async (settings = modelSettings) => {
    setModelBusy(true); setModelError(null);
    const qs = new URLSearchParams({ peakpower: String(settings.peakpower), loss: String(settings.loss), angle: String(settings.angle), aspect: String(settings.aspect), year: String(settings.year) });
    try { const data = await api(`/api/pvgis?${qs.toString()}`); setPvgis(data); }
    catch (e: any) { setModelError(e?.message || 'PVGIS unavailable'); }
    finally { setModelBusy(false); }
  }, [modelSettings]);
  useEffect(() => { fetchPVModel(); }, []);

  const current = weather?.current || {};
  const hourly = weather?.hourly || {};
  const daily = weather?.daily || {};
  const histDaily = history?.daily || {};
  const latestHourlyIndex = Math.max(0, safeArray(hourly.time).findIndex((t: string) => t >= current.time));
  const latestDirectRadiation = hourly.direct_radiation?.[latestHourlyIndex];
  const latestDiffuseRadiation = hourly.diffuse_radiation?.[latestHourlyIndex];
  const latestDNI = hourly.direct_normal_irradiance?.[latestHourlyIndex];
  const pvHourly = safeArray(pvgis?.hourly);
  const pvMonthTotals = useMemo(() => {
    const months = Array.from({ length: 12 }, (_, i) => ({ label: new Date(2024, i, 1).toLocaleString('en-IN', { month: 'short' }), energy: 0, hours: 0 }));
    pvHourly.forEach((entry: any) => {
      const raw = String(entry.time || ''); const month = Number(raw.slice(4, 6)) - 1;
      const watts = Number(entry.P ?? entry.p ?? 0);
      if (month >= 0 && month < 12 && Number.isFinite(watts)) { months[month].energy += watts / 1000; months[month].hours += 1; }
    });
    return months.map(m => ({ ...m, energy: m.energy / 1000 }));
  }, [pvHourly]);
  const pvAnnualMWh = pvMonthTotals.reduce((sum, m) => sum + m.energy, 0);
  const pvDayHourly = useMemo(() => {
    const time = safeArray(hourly.time); const radiation = safeArray(hourly.shortwave_radiation);
    const currentIndex = Math.max(0, time.findIndex((t: string) => t >= current.time));
    const range = time.slice(currentIndex, currentIndex + 24);
    const values = radiation.slice(currentIndex, currentIndex + 24).map((v: any) => Number(v ?? 0));
    return { labels: range.map((t: string) => t.slice(11, 16)), values };
  }, [hourly, current.time]);
  const next24Temperature = useMemo(() => {
    const time = safeArray(hourly.time); const currentIndex = Math.max(0, time.findIndex((t: string) => t >= current.time));
    return { labels: time.slice(currentIndex, currentIndex + 24).map((t: string)=>t.slice(11,16)), values: safeArray(hourly.temperature_2m).slice(currentIndex, currentIndex + 24).map((v:any)=>Number(v??0)) };
  }, [hourly, current.time]);
  const next24Wind = useMemo(() => {
    const time = safeArray(hourly.time); const currentIndex = Math.max(0, time.findIndex((t: string) => t >= current.time));
    return { labels: time.slice(currentIndex, currentIndex + 24).map((t: string)=>t.slice(11,16)), values: safeArray(hourly.wind_speed_10m).slice(currentIndex, currentIndex + 24).map((v:any)=>Number(v??0)) };
  }, [hourly, current.time]);
  const historyRadiation = safeArray(histDaily.time).map((_: string, i: number) => Number(histDaily.shortwave_radiation_sum?.[i] ?? 0));
  const historyLabels = safeArray(histDaily.time).map((d: string) => fmtDate(d));
  const historicalHourly = useMemo(() => {
    const h = history?.hourly || {};
    const times = safeArray(h.time);
    const makeSeries = (field: string, digits = 0) => {
      const values = safeArray(h[field]);
      const points = times.flatMap((time: string, index: number) => {
        const raw = values[index];
        if (raw === null || raw === undefined || !Number.isFinite(Number(raw))) return [];
        return [{ time, value: Number(raw) }];
      });
      return {
        labels: points.map(point => {
          const date = new Date(point.time);
          return Number.isNaN(date.getTime())
            ? String(point.time).slice(5, 16)
            : date.toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit' });
        }),
        values: points.map(point => Number(point.value.toFixed(digits))),
      };
    };
    return {
      temperature: makeSeries('temperature_2m', 1),
      humidity: makeSeries('relative_humidity_2m', 0),
      wind: makeSeries('wind_speed_10m', 1),
      precipitation: makeSeries('precipitation', 2),
      cloud: makeSeries('cloud_cover', 0),
    };
  }, [history]);
  const alerts = useMemo(() => {
    const list: { level: string, title: string, detail: string }[] = [];
    if (!weather) list.push({ level: 'warning', title: 'Weather data unavailable', detail: weatherError || 'Open-Meteo has not returned data.' });
    if (current.cloud_cover !== undefined && current.cloud_cover >= 75) list.push({ level: 'info', title: 'High cloud cover', detail: `${num(current.cloud_cover)}% cloud cover at the latest API timestamp; solar resource may be reduced.` });
    if (current.wind_speed_10m !== undefined && current.wind_speed_10m >= 45) list.push({ level: 'warning', title: 'High wind conditions', detail: `Wind speed is ${num(current.wind_speed_10m,1)} km/h in the latest data.` });
    if (current.precipitation !== undefined && current.precipitation > 0) list.push({ level: 'info', title: 'Precipitation detected', detail: `${num(current.precipitation,1)} mm precipitation reported at the latest timestamp.` });
    if (weather && current.shortwave_radiation !== undefined && current.shortwave_radiation <= 0) list.push({ level: 'info', title: 'Low solar radiation', detail: 'Latest shortwave radiation is 0 W/m²; this may reflect night-time conditions.' });
    if (weatherError) list.push({ level: 'warning', title: 'Forecast connection issue', detail: weatherError });
    if (historyError) list.push({ level: 'warning', title: 'Historical data connection issue', detail: historyError });
    if (modelError) list.push({ level: 'warning', title: 'PV model unavailable', detail: modelError });
    return list;
  }, [weather, current, weatherError, historyError, modelError]);

  const fetchNASA = useCallback(async () => {
    setNasaBusy(true); setNasaError(null);
    try { const data = await api('/api/nasa-power'); setNasaPower(data); }
    catch (e: any) { setNasaError(e?.message || 'NASA POWER unavailable'); }
    finally { setNasaBusy(false); }
  }, []);

  const refreshSnapshots = useCallback(async () => {
    try { const data: any = await api('/api/persist/weather'); setSnapshotHistory(data.snapshots || []); setSnapshotHistoryEnabled(Boolean(data.enabled)); }
    catch { setSnapshotHistory([]); setSnapshotHistoryEnabled(false); }
  }, []);
  useEffect(() => { if (page === 'sources') refreshSnapshots(); }, [page, refreshSnapshots]);

  const saveSnapshot = useCallback(async () => {
    setSnapshotBusy(true); setSnapshotMessage(null);
    try { const result = await fetch(`${API_BASE}/api/persist/weather`, { method: 'POST' }); const body = await result.json(); if (!result.ok) throw new Error(body.detail || 'Snapshot persistence failed'); setSnapshotMessage(body.enabled ? 'Snapshot saved to Supabase.' : body.message || 'Supabase is not configured.'); if (body.enabled) await refreshSnapshots(); }
    catch (e: any) { setSnapshotMessage(e?.message || 'Snapshot could not be saved.'); }
    finally { setSnapshotBusy(false); }
  }, [refreshSnapshots]);

  const nasaSeries = useMemo(() => {
    const params = nasaPower?.data?.properties?.parameter?.ALLSKY_SFC_SW_DWN;
    if (!params || typeof params !== 'object') return { values: [] as number[], labels: [] as string[], latest: null as number|null, average: null as number|null };
    const entries = Object.entries(params).filter(([k,v]) => /^\d{10}$/.test(k) && v !== -999 && Number.isFinite(Number(v))).sort(([a],[b])=>a.localeCompare(b));
    const values = entries.map(([,v])=>Number(v));
    const labels = entries.map(([d])=>`${d.slice(4,6)}/${d.slice(6,8)} ${d.slice(8,10)}h`);
    return { values, labels, latest: values.length?values[values.length-1]:null, average: values.length?values.reduce((a,b)=>a+b,0)/values.length:null };
  }, [nasaPower]);

  const exportHistory = useCallback(() => {
    if (!history?.hourly?.time?.length) { window.alert('No historical API data is currently loaded to export.'); return; }
    const h = history.hourly; const fields = ['time','temperature_2m','relative_humidity_2m','precipitation','cloud_cover','wind_speed_10m','wind_direction_10m','shortwave_radiation','direct_radiation','diffuse_radiation','direct_normal_irradiance'];
    const csv = [fields.join(','), ...h.time.map((t: string, i: number) => fields.map(f => f === 'time' ? t : (h[f]?.[i] ?? '')).join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' }); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = `pavagada-weather-history-${historyDays}d.csv`; a.click(); URL.revokeObjectURL(url);
  }, [history, historyDays]);

  const pageTitle = nav.find(n => n.id === page)?.label || 'Plant Overview';
  const searchedNav = nav.filter(n => n.label.toLowerCase().includes(searchTerm.toLowerCase()));

  return <div className="app-shell">
    <aside className={`sidebar ${menuOpen ? 'open' : ''}`}>
      <div className="brand"><div className="brand-mark"><FiZap /></div><div><b>PV<span>IQ</span></b><small>RENEWABLE INTELLIGENCE</small></div></div>
      <div className="site-mini"><div className="site-mini-dot"/><div><strong>Pavagada Solar Park</strong><small>India · Karnataka</small></div></div>
      <div className="nav-search"><FiSearch/><input value={searchTerm} onChange={(e:any)=>setSearchTerm(e.target.value)} placeholder="Filter navigation" aria-label="Filter navigation" /></div>
      {['MONITOR','ANALYTICS','OPERATIONS','SYSTEM'].map(group => <div className="nav-group" key={group}><span className="nav-group-title">{group}</span>{searchedNav.filter(n=>n.group===group).map(item=>{const Icon=item.icon; return <button key={item.id} className={`nav-item ${page===item.id?'active':''}`} onClick={()=>{setPage(item.id);setMenuOpen(false)}}><Icon/><span>{item.label}</span>{page===item.id&&<i className="nav-active-indicator"/>}</button>})}</div>)}
      <div className="sidebar-bottom"><div className="sidebar-status"><span className="status-pulse"/><span>Data services</span><b>{weather && !weatherError ? 'Connected' : 'Checking'}</b></div><div className="sidebar-footer">PVIQ <span>v1.0.0</span><small>CASE STUDY · PAVAGADA</small></div></div>
    </aside>
    {menuOpen && <div className="sidebar-scrim" onClick={()=>setMenuOpen(false)} />}
    <main className="main-area">
      <header className="topbar"><button className="icon-button mobile-menu" onClick={()=>setMenuOpen(v=>!v)} aria-label="Toggle menu"><FiMenu/></button><div className="breadcrumbs"><span>PV<span className="breadcrumb-iq">IQ</span></span><span className="crumb-slash">/</span><b>{pageTitle}</b></div><div className="top-actions"><div className="location-chip"><FiMapPin/><span>Pavagada, Karnataka</span></div><button className="icon-button theme-switch" onClick={()=>setTheme(t=>t==='dark'?'light':'dark')} title={`Switch to ${theme==='dark'?'light':'dark'} theme`} aria-label="Toggle theme">{theme==='dark'?<FiSun/>:<FiMoon/>}</button><button className="icon-button refresh-button" onClick={()=>fetchWeather()} disabled={refreshing} title="Refresh real data" aria-label="Refresh real data"><FiRefreshCw className={refreshing?'spin':''}/></button><div className="last-updated"><span>LAST FETCH ATTEMPT</span><strong>{lastRefresh?lastRefresh.toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit'}):'Waiting'}</strong></div></div></header>
      <div className="page-content">
        <div className="page-heading"><div><div className="eyebrow">SOLAR PARK INTELLIGENCE <span className="live-dot"/></div><h1>{pageTitle}</h1><p className="page-description">Real-data monitoring and solar resource intelligence for {SITE.name}.</p></div><div className="heading-actions"><button className="button secondary" onClick={exportHistory}><FiDownload/> Export weather CSV</button><button className="button primary" onClick={()=>fetchWeather()} disabled={refreshing}><FiRefreshCw className={refreshing?'spin':''}/> {refreshing?'Updating':'Refresh data'}</button></div></div>
        {error && <div className="connection-banner error"><FiAlertTriangle/><div><b>Backend connection unavailable</b><span>{error}</span></div><button onClick={()=>fetchWeather()}>Retry</button></div>}{weatherError && !error && <div className="connection-banner error"><FiAlertTriangle/><div><b>Forecast data unavailable</b><span>{weatherError}</span></div><button onClick={()=>fetchWeather()}>Retry</button></div>}{historyError && !error && <div className="connection-banner error"><FiAlertTriangle/><div><b>Historical data unavailable</b><span>{historyError}</span></div><button onClick={()=>fetchWeather()}>Retry</button></div>}
        <div className="site-strip"><div className="site-strip-icon"><FiGlobe/></div><div><b>{SITE.name}</b><span>{SITE.region} · {SITE.lat.toFixed(2)}°N, {SITE.lon.toFixed(2)}°E · {num(SITE.capacity)} MW park capacity reference</span></div><div className="site-strip-tag">FIXED CASE STUDY</div></div>

        {page==='overview' && <>
          <div className="stats-grid">
            <Stat title="Ambient temperature" value={num(current.temperature_2m,1)} unit="°C" note={weatherCodeLabel(current.weather_code)} icon={FiThermometer} tone="blue" footnote={`Feels like ${num(current.apparent_temperature,1)}°C`} />
            <Stat title="Global solar radiation" value={num(current.shortwave_radiation)} unit="W/m²" note="Latest model interval" icon={FiSun} tone="amber" footnote="Open-Meteo · current" />
            <Stat title="Cloud cover" value={num(current.cloud_cover)} unit="%" note="Cloud fraction" icon={FiCloud} tone="violet" footnote="Latest model interval" />
            <Stat title="Wind speed" value={num(current.wind_speed_10m,1)} unit="km/h" note="At 10 m height" icon={FiWind} tone="cyan" footnote={`Direction ${num(current.wind_direction_10m)}°`} />
          </div>
          <div className="content-grid overview-grid">
            <Card title="Solar radiation · next 24 hours" subtitle="Shortwave radiation · W/m² · forecast model" className="span-2"><div className="chart-caption-row"><span><i className="legend-dot solar"/> Shortwave radiation</span><span className="data-tag">REAL FORECAST DATA</span></div>{loading&&!hourly.time?<Skeleton/>:<LineChart values={pvDayHourly.values} labels={pvDayHourly.labels} color="#f3a735" unit=""/>}<div className="chart-footer"><span>Local time · Asia/Kolkata</span><span>{weather?`Forecast fetched ${fmtTime(weather._source?.retrieved_at)}`:'No forecast received'}</span></div></Card>
            <Card title="7-day weather outlook" subtitle="Daily forecast from Open-Meteo"><div className="forecast-list">{safeArray(daily.time).map((d: string,i:number)=><div className="forecast-row" key={d}><span className="forecast-day">{fmtDate(d)}</span><span className="forecast-icon">{Number(daily.weather_code?.[i])===0?<FiSun/>:<FiCloud/>}</span><span className="forecast-desc">{weatherCodeLabel(daily.weather_code?.[i])}</span><span className="forecast-temp"><b>{num(daily.temperature_2m_max?.[i])}°</b><span>{num(daily.temperature_2m_min?.[i])}°</span></span></div>)}{!daily.time?.length&&<div className="empty-inline">Forecast data unavailable</div>}</div></Card>
            <Card title="Historical solar resource" subtitle={`Daily shortwave radiation · last ${historyDays} days`}><div className="chart-caption-row"><span><i className="legend-dot history"/> Radiation sum</span><span className="unit-label">MJ/m²/day</span></div>{historyRadiation.length? <BarChart values={historyRadiation} labels={historyLabels} color="#3f8cff" height={200}/>:loading?<Skeleton height={200}/>:<div className="chart-empty"><FiBarChart2/><span>{historyError||'No historical values returned.'}</span></div>}<div className="chart-footer"><span>Open-Meteo historical reanalysis</span><label className="range-label">Window <select className="range-select" value={historyDays} onChange={(e:any)=>setHistoryDays(Number(e.target.value))}><option value={7}>7 days</option><option value={14}>14 days</option><option value={30}>30 days</option></select></label></div></Card>
            <Card title="Park location" subtitle="Reference location · not plant telemetry"><div className="map-embed"><iframe title="Pavagada Solar Park location map" src={`https://www.openstreetmap.org/export/embed.html?bbox=77.20%2C14.04%2C77.32%2C14.16&layer=mapnik&marker=${SITE.lat}%2C${SITE.lon}`} loading="lazy"/><a href={`https://www.openstreetmap.org/?mlat=${SITE.lat}&mlon=${SITE.lon}#map=13/${SITE.lat}/${SITE.lon}`} target="_blank" rel="noreferrer" className="map-open"><FiExternalLink/> Open map</a></div><div className="map-meta"><div><small>LATITUDE</small><b>{SITE.lat.toFixed(4)}° N</b></div><div><small>LONGITUDE</small><b>{SITE.lon.toFixed(4)}° E</b></div><div><small>TIME ZONE</small><b>IST · UTC+5:30</b></div></div></Card>
            <Card title="PVGIS modeled energy" subtitle="Historical weather-based PV simulation · 1 MWp fixed system"><div className="model-summary"><div className="model-big">{pvgis?num(pvAnnualMWh,1):'—'}<small>MWh/year</small></div><div className="model-meta"><span>Model year <b>{pvgis?.model_year??modelSettings.year}</b></span><span>System size <b>{num(modelSettings.peakpower)} kWp</b></span><span>Losses <b>{modelSettings.loss}%</b></span></div></div>{pvMonthTotals.some(m=>m.energy>0)?<BarChart values={pvMonthTotals.map(m=>m.energy)} labels={pvMonthTotals.map(m=>m.label)} color="#17c98b" height={205}/>:modelBusy?<Skeleton height={205}/>:<div className="chart-empty"><FiBarChart2/><span>{modelError||'PVGIS data not loaded'}</span></div>}<div className="chart-footer"><span className="simulation-note">Simulation ≠ actual plant generation</span><button className="text-button" onClick={()=>setPage('model')}>Configure model <FiArrowUpRight/></button></div></Card>
            <Card title="Data integrity" subtitle="Source status & latest refresh"><div className="integrity-list"><div className="integrity-row"><span className="integrity-icon green"><FiCheck/></span><div><b>Open-Meteo Forecast</b><small>Hourly & daily forecast variables</small></div><span className={`status-pill ${weatherError?'warn':'ok'}`}>{weatherError?'Issue':'Connected'}</span></div><div className="integrity-row"><span className="integrity-icon blue"><FiDatabase/></span><div><b>Historical weather</b><small>Archive/reanalysis endpoint</small></div><span className={`status-pill ${historyError?'warn':'ok'}`}>{historyError?'Issue':history?'Loaded':'Pending'}</span></div><div className="integrity-row"><span className="integrity-icon amber"><FiActivity/></span><div><b>PVGIS model</b><small>Historical PV simulation</small></div><span className={`status-pill ${modelError?'warn':'ok'}`}>{modelError?'Issue':pvgis?'Loaded':'Pending'}</span></div><div className="integrity-row"><span className="integrity-icon violet"><FiGlobe/></span><div><b>NASA POWER</b><small>Optional climate dataset</small></div><span className="status-pill idle">On demand</span></div></div><div className="integrity-foot"><span>Last updated</span><b>{lastRefresh?lastRefresh.toLocaleString('en-IN'):'Not fetched yet'}</b></div></Card>
          </div>
        </>}

        {page==='generation' && <GenerationPage siteName={SITE.name} />}
        {page==='forecastAccuracy' && <>
          <div className="source-intro">
            <div className="source-intro-icon"><FiActivity/></div>
            <div>
              <b>Forecast Accuracy Analytics</b>
              <p>Archived Open-Meteo forecasts compared with later Open-Meteo historical reanalysis at matching hourly timestamps. This is not ground-station verification.</p>
            </div>
          </div>
          <div className="panel" style={{ marginBottom: 18 }}>
            <div className="panel-head">
              <div><h3>Evaluation window</h3><p>Only completed valid dates with matching reanalysis timestamps are evaluated.</p></div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <select className="range-select" value={accuracyDays} onChange={(e:any)=>setAccuracyDays(Number(e.target.value))}>
                  <option value={7}>Last 7 days</option><option value={14}>Last 14 days</option><option value={30}>Last 30 days</option>
                </select>
                <button className="button secondary" onClick={fetchForecastAccuracy} disabled={accuracyBusy}>
                  <FiRefreshCw className={accuracyBusy?'spin':''}/>{accuracyBusy?'Evaluating…':'Refresh'}
                </button>
              </div>
            </div>
          </div>
          {accuracyError && <div className="inline-error"><FiAlertTriangle/>{accuracyError}</div>}
          {accuracyBusy && !accuracyData ? <Skeleton height={260}/> : accuracyData && <>
            <div className="stats-grid compact-grid">
              <Stat title="Archived forecast records" value={num(accuracyData.records)} unit="" note="Within selected issue window" icon={FiDatabase} tone="blue"/>
              <Stat title="Matched timestamps" value={num(accuracyData.matched_timestamps)} unit="" note="Completed valid times matched" icon={FiCheck} tone="green"/>
              <Stat title="Compared forecast values" value={num(accuracyData.matched_forecast_values)} unit="" note="Across available variables" icon={FiActivity} tone="violet"/>
              <Stat title="Evaluation window" value={`${accuracyData.days || accuracyDays}`} unit="days" note="Issue-time lookback" icon={FiGlobe} tone="cyan"/>
            </div>
            <PrecipitationDiagnostic metric={accuracyData.metrics?.find((m: any) => m.variable === 'precipitation')} />
            {accuracyData.metrics?.length ? <>
              <div className="content-grid">
                <Card title="Mean absolute error (MAE)" subtitle="Average absolute difference · lower is better">
                  <div className="metric-list">{accuracyData.metrics.map((m:any)=><Metric key={m.variable} label={`${m.label} (${m.unit})`} value={m.mae===null?'—':`${num(m.mae,2)} ${m.unit}`}/>)}</div>
                </Card>
                <Card title="Root mean square error (RMSE)" subtitle="Penalizes larger forecast differences · lower is better">
                  <div className="metric-list">{accuracyData.metrics.map((m:any)=><Metric key={m.variable} label={`${m.label} (${m.unit})`} value={m.rmse===null?'—':`${num(m.rmse,2)} ${m.unit}`}/>)}</div>
                </Card>
                <Card title="Mean forecast bias" subtitle="Forecast minus reanalysis · positive means overprediction">
                  <div className="metric-list">{accuracyData.metrics.map((m:any)=><Metric key={m.variable} label={`${m.label} (${m.unit})`} value={m.bias===null?'—':`${num(m.bias,2)} ${m.unit}`}/>)}</div>
                </Card>
              </div>
              <div className="panel" style={{ marginTop: 18 }}>
                <div className="panel-head"><div><h3>Error by forecast lead time</h3><p>MAE grouped by time between forecast issue and valid timestamp.</p></div></div>
                <div className="table-wrap"><table className="data-table"><thead><tr><th>Lead time</th><th>Variable</th><th>Samples</th><th>MAE</th><th>RMSE</th><th>Bias</th></tr></thead><tbody>{accuracyData.by_lead?.map((m:any)=><tr key={`${m.lead_bucket}-${m.variable}`}><td>{m.lead_bucket}</td><td>{m.label}</td><td>{num(m.samples)}</td><td>{m.mae===null?'—':num(m.mae,2)+' '+m.unit}</td><td>{m.rmse===null?'—':num(m.rmse,2)+' '+m.unit}</td><td>{m.bias===null?'—':num(m.bias,2)+' '+m.unit}</td></tr>)}</tbody></table></div>
              </div>
            </> : <div className="chart-empty"><FiActivity/><span>{accuracyData.message || 'No matched forecast and reanalysis values are available yet. Let forecasts mature through completed dates, then refresh.'}</span></div>}
            <div className="source-footer-note" style={{ marginTop: 16 }}><FiAlertTriangle/><span>{accuracyData.verification_note || 'Metrics compare forecast model output with reanalysis, not ground-station observations.'}</span></div>
          </>}
        </>}

        {page==='weather' && <>
          <div className="stats-grid compact-grid"><Stat title="Temperature" value={num(current.temperature_2m,1)} unit="°C" note={weatherCodeLabel(current.weather_code)} icon={FiThermometer} tone="blue"/><Stat title="Humidity" value={num(current.relative_humidity_2m)} unit="%" note="Relative humidity" icon={FiDroplet} tone="cyan"/><Stat title="Wind" value={num(current.wind_speed_10m,1)} unit="km/h" note="10 m above ground" icon={FiWind} tone="green"/><Stat title="Precipitation" value={num(current.precipitation,1)} unit="mm" note="Current interval" icon={FiCloud} tone="violet"/></div>
          <div className="content-grid"><Card title="Temperature forecast" subtitle="Hourly temperature · next 24 hours"><LineChart values={next24Temperature.values} labels={next24Temperature.labels} color="#3f8cff" unit="°C"/></Card><Card title="Wind forecast" subtitle="Hourly wind speed · next 24 hours"><LineChart values={next24Wind.values} labels={next24Wind.labels} color="#18c8a4" unit=" km/h"/></Card><Card title="7-day daily outlook" subtitle="Forecast temperatures and weather"><div className="forecast-list expanded">{safeArray(daily.time).map((d:string,i:number)=><div className="forecast-row" key={d}><span className="forecast-day">{fmtDate(d)}</span><span className="forecast-icon">{Number(daily.weather_code?.[i])===0?<FiSun/>:<FiCloud/>}</span><span className="forecast-desc">{weatherCodeLabel(daily.weather_code?.[i])}</span><span className="forecast-temp"><b>{num(daily.temperature_2m_max?.[i])}°</b><span>{num(daily.temperature_2m_min?.[i])}°</span></span></div>)}</div></Card><Card title="Environmental data" subtitle="Latest API values"><div className="metric-list"><Metric label="Cloud cover" value={`${num(current.cloud_cover)}%`}/><Metric label="Wind direction" value={`${num(current.wind_direction_10m)}°`}/><Metric label="Shortwave radiation" value={`${num(current.shortwave_radiation)} W/m²`}/><Metric label="Direct radiation" value={`${num(latestDirectRadiation)} W/m²`}/><Metric label="Diffuse radiation" value={`${num(latestDiffuseRadiation)} W/m²`}/><Metric label="Apparent temperature" value={`${num(current.apparent_temperature,1)}°C`}/></div></Card></div>
          <div className="panel" style={{ marginTop: 18 }}>
            <div className="panel-head">
              <div><h3>Historical weather analytics</h3><p>Hourly archive/reanalysis values returned by the configured history API; not live plant telemetry.</p></div>
              <label className="range-label" style={{ display: 'inline-flex', alignItems: 'center', gap: '10px', fontSize: '14px' }}>History window <select className="range-select" style={{ minWidth: '116px', minHeight: '42px', padding: '8px 12px', fontSize: '15px' }} value={historyDays} onChange={(e: any) => setHistoryDays(Number(e.target.value))}><option value={7}>7 days</option><option value={14}>14 days</option><option value={30}>30 days</option></select></label>
            </div>
            {historyError ? <div className="chart-empty"><FiAlertTriangle/><span>{historyError}</span></div> : !history?.hourly?.time?.length ? <div className="chart-empty"><FiActivity/><span>{loading ? 'Loading historical weather…' : 'No hourly historical weather returned for this window.'}</span></div> : <>
              <div className="content-grid">
                <Card title="Historical temperature" subtitle="Hourly air temperature · °C"><LineChart values={historicalHourly.temperature.values} labels={historicalHourly.temperature.labels} color="#3f8cff" unit="°C" emptyLabel="No temperature values returned"/></Card>
                <Card title="Historical humidity" subtitle="Hourly relative humidity · %"><LineChart values={historicalHourly.humidity.values} labels={historicalHourly.humidity.labels} color="#18c8a4" unit="%" emptyLabel="No humidity values returned"/></Card>
                <Card title="Historical wind speed" subtitle="Hourly wind speed at 10 m · km/h"><LineChart values={historicalHourly.wind.values} labels={historicalHourly.wind.labels} color="#a78bfa" unit=" km/h" emptyLabel="No wind values returned"/></Card>
                <Card title="Historical precipitation" subtitle="Hourly precipitation · mm"><BarChart values={historicalHourly.precipitation.values} labels={historicalHourly.precipitation.labels} color="#3f8cff" height={200}/></Card>
                <Card title="Historical cloud cover" subtitle="Hourly cloud cover · %"><LineChart values={historicalHourly.cloud.values} labels={historicalHourly.cloud.labels} color="#94a3b8" unit="%" emptyLabel="No cloud-cover values returned"/></Card>
              </div>
              <div className="chart-footer"><span>Source: configured historical weather API</span><span>{history.hourly.time.length} returned hourly timestamps</span></div>
            </>}
          </div>
        </>}
        {page==='solar' && <>
          <div className="stats-grid compact-grid"><Stat title="GHI · shortwave" value={num(current.shortwave_radiation)} unit="W/m²" note="Global horizontal indicator" icon={FiSun} tone="amber"/><Stat title="Direct irradiance" value={num(latestDirectRadiation)} unit="W/m²" note="Latest hourly value" icon={FiSun} tone="orange"/><Stat title="Diffuse irradiance" value={num(latestDiffuseRadiation)} unit="W/m²" note="Latest hourly value" icon={FiCloud} tone="blue"/><Stat title="DNI" value={num(latestDNI)} unit="W/m²" note="Direct normal irradiance" icon={FiActivity} tone="violet"/></div>
          <div className="content-grid"><Card title="Solar radiation · hourly" subtitle="Shortwave, direct and diffuse radiation"><LineChart values={pvDayHourly.values} labels={pvDayHourly.labels} color="#f3a735" unit=" W/m²"/></Card><Card title="Daily solar radiation" subtitle="Historical shortwave radiation sum"><BarChart values={historyRadiation} labels={historyLabels} color="#f3a735" height={210}/><div className="chart-footer"><span>Open-Meteo archive · location-based</span><label className="range-label">Window <select className="range-select" value={historyDays} onChange={(e:any)=>setHistoryDays(Number(e.target.value))}><option value={7}>7 days</option><option value={14}>14 days</option><option value={30}>30 days</option></select></label></div></Card><Card title="Radiation component definitions" subtitle="What each variable means"><div className="definitions"><Definition title="Shortwave / GHI" desc="Incoming global solar radiation on a horizontal surface, combining direct and diffuse components."/><Definition title="Direct radiation" desc="Solar radiation received directly from the solar disk at the surface."/><Definition title="Diffuse radiation" desc="Radiation scattered by the atmosphere and clouds."/><Definition title="DNI" desc="Direct solar irradiance on a surface perpendicular to the sun's rays."/></div></Card><Card title="Solar data context" subtitle="Source and interpretation"><div className="note-card"><b>Weather-derived solar resource</b><p>These values describe location-based environmental solar conditions. They are not measurements from Pavagada plant sensors, inverters, or SCADA.</p><p>Radiation values are shown with provider timestamp, timezone, and units where available.</p></div></Card></div>
        </>}
        {page==='solarEstimate' && <>
          <div className="model-banner"><div className="model-banner-icon"><FiZap/></div><div><b>Weather-driven solar generation estimate</b><p>Uses the latest Open-Meteo hourly forecast for Pavagada and a transparent simplified PV performance model. This is an estimate, not actual plant output or a SCADA forecast.</p></div><span className="simulation-badge">ESTIMATE</span></div>
          <div className="model-config panel">
            <div className="panel-head"><div><h3>Estimation assumptions</h3><p>Change the park/system reference and model parameters, then recalculate.</p></div></div>
            <div className="model-controls">
              <label>System capacity (MW)<input type="number" min="1" max="100000" step="1" value={solarEstimateSettings.capacity} onChange={(e:any)=>setSolarEstimateSettings(s=>({...s,capacity:Math.max(1,Number(e.target.value)||1)}))}/></label>
              <label>Performance ratio<input type="number" min="0.5" max="1" step="0.01" value={solarEstimateSettings.performanceRatio} onChange={(e:any)=>setSolarEstimateSettings(s=>({...s,performanceRatio:Math.min(1,Math.max(0.5,Number(e.target.value)||0.5))}))}/></label>
              <label>Temperature coefficient (/°C)<input type="number" min="-0.01" max="0" step="0.0005" value={solarEstimateSettings.temperatureCoefficient} onChange={(e:any)=>setSolarEstimateSettings(s=>({...s,temperatureCoefficient:Math.min(0,Math.max(-0.01,Number(e.target.value)||0))}))}/></label>
              <label>NOCT (°C)<input type="number" min="30" max="60" step="1" value={solarEstimateSettings.noct} onChange={(e:any)=>setSolarEstimateSettings(s=>({...s,noct:Math.min(60,Math.max(30,Number(e.target.value)||30))}))}/></label>
              <button className="button primary model-run" onClick={()=>fetchSolarEstimate(solarEstimateSettings)} disabled={solarEstimateBusy}><FiRefreshCw className={solarEstimateBusy?'spin':''}/>{solarEstimateBusy?'Calculating…':'Calculate estimate'}</button>
            </div>
            {solarEstimateError&&<div className="inline-error"><FiAlertTriangle/>{solarEstimateError}</div>}
          </div>
          {solarEstimateBusy&&!solarEstimate ? <Skeleton height={260}/> : solarEstimate ? <>
            <div className="stats-grid compact-grid">
              <Stat title="Forecast energy · 7 days" value={num(solarEstimate.totals?.forecast_energy_mwh,1)} unit="MWh" note="Sum of hourly modeled energy" icon={FiZap} tone="green"/>
              <Stat title="Peak estimated output" value={num(solarEstimate.totals?.peak_power_mw,1)} unit="MW" note="Highest hourly modeled power" icon={FiActivity} tone="blue"/>
              <Stat title="System capacity" value={num(solarEstimate.system?.capacity_mw,0)} unit="MW" note="Configured capacity reference" icon={FiDatabase} tone="violet"/>
              <Stat title="Forecast intervals" value={num(solarEstimate.totals?.forecast_hours)} unit="hours" note="Returned hourly forecast values" icon={FiGlobe} tone="cyan"/>
            </div>
            <div className="content-grid">
              <Card title="Hourly estimated PV output" subtitle="Estimated power · MW · next forecast horizon" className="span-2"><LineChart values={safeArray(solarEstimate.hourly).map((r:any)=>Number(r.estimated_power_mw||0))} labels={safeArray(solarEstimate.hourly).map((r:any)=>String(r.time||'').slice(5,16).replace('T',' '))} color="#16c98b" unit=" MW" height={250}/><div className="chart-footer"><span>Open-Meteo forecast + simplified PV model</span><span>Retrieved {fmtTime(solarEstimate.retrieved_at)}</span></div></Card>
              <Card title="Daily estimated energy" subtitle="Modeled energy by forecast day · MWh"><BarChart values={safeArray(solarEstimate.daily).map((r:any)=>Number(r.estimated_energy_mwh||0))} labels={safeArray(solarEstimate.daily).map((r:any)=>String(r.date||'').slice(5))} color="#f3a735" height={250}/></Card>
              <Card title="Daily estimate details" subtitle="Forecast-derived output by day"><div className="metric-list">{safeArray(solarEstimate.daily).map((r:any)=><Metric key={r.date} label={fmtDate(r.date)} value={`${num(r.estimated_energy_mwh,1)} MWh · peak ${num(r.peak_power_mw,1)} MW`}/>)}</div></Card>
            </div>
            <Card title="Model method & limitations" subtitle="Interpretation and assumptions"><div className="definitions"><Definition title="Irradiance input" desc="Open-Meteo shortwave_radiation is treated as global horizontal irradiance (GHI), in W/m²."/><Definition title="Power estimate" desc="Capacity × (GHI / 1,000) × performance ratio × temperature correction; output is capped at the configured nameplate capacity."/><Definition title="Temperature correction" desc="A simplified NOCT cell-temperature estimate and linear module temperature coefficient are applied."/><Definition title="Hourly energy" desc="Each estimated hourly MW value is treated as the average power over one hour, producing the same numeric value in MWh for that interval."/><Definition title="Important limitation" desc="This is a screening-level weather-driven estimate. It does not model plant-specific orientation, tracker behavior, clipping, soiling, outages, degradation, curtailment, inverter efficiency maps or actual SCADA readings."/></div><div className="source-footer-note" style={{marginTop:14}}><FiAlertTriangle/><span>{solarEstimate.data_label || 'Modeled estimate only; not actual generation.'} · Source: {solarEstimate.source || 'Open-Meteo Forecast API'}.</span></div></Card>
          </> : <div className="chart-empty"><FiActivity/><span>{solarEstimateError || 'Waiting for forecast data.'}</span></div>}
        </>}
        {page==='model' && <>
          <div className="model-banner"><div className="model-banner-icon"><FiActivity/></div><div><b>PVGIS photovoltaic generation model</b><p>Hourly modeled output using PVGIS historical meteorological data at Pavagada. Model results are estimates, not actual park generation or live telemetry.</p></div><span className="simulation-badge">SIMULATION</span></div>
          <div className="model-config panel"><div className="panel-head"><div><h3>System configuration</h3><p>Adjust assumptions and run a location-based model.</p></div></div><div className="model-controls"><label>System size (kWp)<input type="number" min="1" max="50000" value={modelSettings.peakpower} onChange={(e:any)=>setModelSettings(s=>({...s,peakpower:Math.max(1,Number(e.target.value)||1)}))}/></label><label>System losses (%)<input type="number" min="0" max="50" value={modelSettings.loss} onChange={(e:any)=>setModelSettings(s=>({...s,loss:Math.min(50,Math.max(0,Number(e.target.value)))}))}/></label><label>Panel tilt (°)<input type="number" min="0" max="90" value={modelSettings.angle} onChange={(e:any)=>setModelSettings(s=>({...s,angle:Math.min(90,Math.max(0,Number(e.target.value)))}))}/></label><label>Azimuth from south (°)<input type="number" min="-180" max="180" value={modelSettings.aspect} onChange={(e:any)=>setModelSettings(s=>({...s,aspect:Math.min(180,Math.max(-180,Number(e.target.value)))}))}/></label><label>Model year<select value={modelSettings.year} onChange={(e:any)=>setModelSettings(s=>({...s,year:Number(e.target.value)}))}>{[2023,2022,2021,2020,2019,2018,2017,2016,2015,2014,2013,2012,2011,2010,2009,2008,2007,2006,2005].map(y=><option key={y} value={y}>{y}</option>)}</select></label><button className="button primary model-run" onClick={()=>fetchPVModel(modelSettings)} disabled={modelBusy}><FiActivity/>{modelBusy?'Running model…':'Run PVGIS model'}</button></div>{modelError&&<div className="inline-error"><FiAlertTriangle/>{modelError}</div>}</div>
          <div className="content-grid"><Card title="Modeled annual yield" subtitle={`PVGIS series calculation · ${modelSettings.year}`} className="span-2"><div className="model-output"><div className="model-yield">{pvgis?num(pvAnnualMWh,2):'—'}<span>MWh / year</span></div><div className="model-output-details"><Metric label="Model capacity" value={`${num(modelSettings.peakpower)} kWp`}/><Metric label="Loss assumption" value={`${modelSettings.loss}%`}/><Metric label="Model year" value={String(modelSettings.year)}/><Metric label="Location" value="Pavagada, Karnataka"/></div></div>{modelBusy?<Skeleton/>:pvMonthTotals.some(m=>m.energy>0)?<BarChart values={pvMonthTotals.map(m=>m.energy)} labels={pvMonthTotals.map(m=>m.label)} color="#16c98b" height={250}/>:<div className="chart-empty"><FiBarChart2/><span>{modelError||'PVGIS model has not returned data yet'}</span></div>}<div className="chart-footer"><span>Monthly modeled output · MWh</span><span>PVGIS JRC</span></div></Card><Card title="Model assumptions" subtitle="Parameters used for this run"><div className="definitions"><Definition title="PV technology" desc="Crystalline silicon (default PVGIS technology)."/><Definition title="Mounting" desc="Fixed, free-standing system."/><Definition title="Orientation" desc="Azimuth is defined relative to south; 0° means south."/><Definition title="Losses" desc="User-adjustable aggregate system losses."/><Definition title="Data basis" desc="PVGIS historical weather-based model; not park-specific telemetry."/></div></Card></div>
        </>}
        {page==='alerts' && <><div className="alerts-summary"><div className="alerts-count">{alerts.length}<span>derived items</span></div><div><b>Weather & data quality notices</b><p>Rules are evaluated from fetched API values and connection status only. No invented equipment alarms.</p></div></div><Card title="Current notices" subtitle="Rules-based observations from real API data"><div className="alert-list">{alerts.length?alerts.map((a,i)=><div className={`alert-row ${a.level}`} key={i}><div className="alert-mark">{a.level==='warning'?<FiAlertTriangle/>:<FiEye/>}</div><div><b>{a.title}</b><p>{a.detail}</p></div><span className={`alert-level ${a.level}`}>{a.level==='warning'?'ATTENTION':'INFO'}</span></div>):<div className="all-clear"><div className="all-clear-icon"><FiCheck/></div><b>No weather thresholds triggered</b><p>Based on the latest fetched weather values, no configured weather notices are currently triggered. This is not an equipment-health assessment.</p></div>}</div></Card><div className="alert-rules panel"><h3>Current rule definitions</h3><div className="rules-grid"><Metric label="Cloud-cover notice" value="≥ 75%"/><Metric label="High-wind notice" value="≥ 45 km/h"/><Metric label="Rain notice" value="Precipitation > 0 mm"/><Metric label="Low-radiation notice" value="≤ 0 W/m²"/></div><p className="disclaimer">Thresholds are simple informational rules and are not validated operating limits for solar equipment.</p></div></>}
        {page==='sources' && <><div className="source-intro"><div className="source-intro-icon"><FiDatabase/></div><div><b>Data provenance & integration status</b><p>All location-dependent data requests are configured for Pavagada. Providers may return forecast, reanalysis, satellite-derived or modeled data; these categories are kept distinct.</p></div></div><div className="source-grid">{sources.map((s:any)=><div className="source-card" key={s.id}><div className="source-card-top"><div className={`source-logo ${s.id}`}>{s.id==='pvgis'?<FiSun/>:s.id==='nasa-power'?<FiGlobe/>:s.id==='supabase'?<FiDatabase/>:s.id==='cea'?<FiActivity/>:<FiCloud/>}</div><span className={`source-state ${s.status==='not connected'?'unconnected':s.status==='optional'?'optional':'connected'}`}>{s.status==='ready'?'API READY':s.status==='not connected'?'NOT CONNECTED':s.status==='optional'?'OPTIONAL':'API READY'}</span></div><h3>{s.name}</h3><span className="source-category">{s.category}</span><p>{s.description}</p><div className="source-detail"><span>Endpoint</span><b>{s.endpoint}</b></div><div className="source-detail"><span>Data type</span><b>{s.data_type}</b></div><div className="source-detail"><span>Refresh / cache</span><b>{s.update_frequency}</b></div><div className="source-detail"><span>Authentication</span><b>{s.auth}</b></div></div>)}</div><div className="content-grid source-tools-grid"><Card title="NASA POWER on-demand data" subtitle="Hourly satellite / meteorological source"><div className="source-action-row"><div><b>Fetch 30-day NASA POWER dataset</b><p>Solar radiation, temperature, relative humidity and wind for Pavagada coordinates.</p></div><button className="button primary" onClick={fetchNASA} disabled={nasaBusy}><FiRefreshCw className={nasaBusy?'spin':''}/>{nasaBusy?'Fetching…':'Fetch NASA POWER'}</button></div>{nasaError&&<div className="inline-error"><FiAlertTriangle/>{nasaError}</div>}{nasaPower&&<><div className="nasa-summary"><Metric label="Recent radiation value" value={nasaSeries.latest===null?'—':`${num(nasaSeries.latest,2)} kWh/m²`}/><Metric label="Average in returned period" value={nasaSeries.average===null?'—':`${num(nasaSeries.average,2)} kWh/m²`}/><Metric label="Returned hourly records" value={String(nasaSeries.values.length)}/></div>{nasaSeries.values.length>0&&<LineChart values={nasaSeries.values.slice(-30)} labels={nasaSeries.labels.slice(-30)} color="#3f8cff" fill={false} height={190}/>}<div className="chart-footer"><span>NASA POWER · latest 30 hourly points</span><span>{fmtTime(nasaPower.retrieved_at)}</span></div></>}</Card><Card title="Supabase snapshot storage" subtitle="Optional persistent history"><div className="source-action-row"><div><b>Save current weather payload</b><p>Stores the currently fetched forecast response in the configured Supabase table. The service-role key remains backend-only.</p></div><button className="button secondary" onClick={saveSnapshot} disabled={snapshotBusy||!weather}><FiDatabase/>{snapshotBusy?'Saving…':'Save snapshot'}</button></div>{snapshotMessage&&<div className="snapshot-result"><FiCheck/>{snapshotMessage}</div>}<div className="supabase-checklist"><span><FiCheck/> Server-side credential support</span><span><FiCheck/> SQL table included</span><span><FiCheck/> REST snapshot save & list routes</span></div></Card><Card title="Saved snapshot archive" subtitle="Supabase historical snapshots"><div className="snapshot-history-head"><b>{snapshotHistoryEnabled?`${snapshotHistory.length} saved snapshots`:'Supabase not configured'}</b><button className="text-button" onClick={refreshSnapshots}>Refresh list</button></div>{snapshotHistoryEnabled&&snapshotHistory.length? snapshotHistory.slice(0,5).map((row:any)=><div className="snapshot-history-row" key={row.id}><span>Snapshot #{row.id}</span><b>{fmtTime(row.created_at)}</b></div>):<div className="snapshot-history-empty">Configure Supabase to create and view a persistent weather snapshot history.</div>}</Card></div><div className="source-footer-note"><FiAlertTriangle/><span>“API ready” means the integration is implemented in the backend. Live availability is confirmed only when a request successfully completes. CEA plant-level actual generation is not connected in this build.</span></div></>}
        <footer className="app-footer"><span>PV<span className="footer-iq">IQ</span> · Pavagada Solar Park Intelligence</span><span>Real-data sources · No synthetic telemetry</span></footer>
      </div>
    </main>
  </div>;
}



function PrecipitationDiagnostic({ metric }: { metric?: any }) {
  if (!metric) return null;

  const samples = Number(metric.samples ?? 0);
  const mae = metric.mae;
  const rmse = metric.rmse;
  const bias = metric.bias;
  const zeroError = samples > 0 && mae === 0 && rmse === 0 && bias === 0;

  return <section className="panel" style={{ marginTop: 18, marginBottom: 18 }}>
    <div className="panel-head">
      <div>
        <h3>Precipitation data-quality diagnostic</h3>
        <p>Forecast precipitation compared with later historical reanalysis at matched timestamps.</p>
      </div>
      <span className={`status-pill ${zeroError ? 'warn' : 'ok'}`}>
        {zeroError ? 'Dry-period limitation' : 'Evaluation available'}
      </span>
    </div>
    <div className="stats-grid compact-grid">
      <Stat title="Matched precipitation samples" value={num(samples)} unit="" note="Paired forecast and reanalysis values" icon={FiDroplet} tone="blue" />
      <Stat title="Mean absolute error" value={mae === null || mae === undefined ? '—' : num(mae, 3)} unit="mm" note="Precipitation forecast error" icon={FiActivity} tone="cyan" />
      <Stat title="Root mean square error" value={rmse === null || rmse === undefined ? '—' : num(rmse, 3)} unit="mm" note="Penalizes larger errors" icon={FiBarChart2} tone="violet" />
      <Stat title="Mean forecast bias" value={bias === null || bias === undefined ? '—' : num(bias, 3)} unit="mm" note="Forecast minus reanalysis" icon={FiCloud} tone="amber" />
    </div>
    <div className="source-footer-note" style={{ marginTop: 14 }}>
      <FiAlertTriangle />
      <span>
        {zeroError
          ? 'The matched sample currently reports zero precipitation error. Your Supabase archive query also showed no positive precipitation values in the archived forecast records. This is consistent with a dry evaluation period; it does not test whether the model predicts rainfall correctly during rain events.'
          : 'Interpret precipitation scores alongside the number and range of matched samples. A period with no rainfall events cannot establish performance during rainy conditions.'}
      </span>
    </div>
  </section>;
}

function Metric({ label, value }: { label: string, value: string }) { return <div className="metric-row"><span>{label}</span><b>{value}</b></div>; }
function Definition({ title, desc }: { title: string, desc: string }) { return <div className="definition"><b>{title}</b><p>{desc}</p></div>; }
