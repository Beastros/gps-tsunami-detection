"""
Automated Detector Runner
==========================
Reads event_queue.json, finds events with RINEX downloaded,
runs the frozen coherence detector, and writes predictions.

Run after rinex_downloader.py:
  python detector_runner.py

Or for a specific event:
  python detector_runner.py --event <usgs_id>

Output: predictions appended to event_queue.json
        per-event plots saved to rinex_live/<event_id>/
"""

import json
import os
import logging
import argparse
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime, timedelta, timezone
from pathlib import Path
from scipy.signal import butter, filtfilt
from itertools import combinations
from space_weather import get_space_weather_quality

EVENT_QUEUE_FILE = "event_queue.json"
LOG_FILE = "runner.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

# ── FROZEN PARAMETERS (locked 2025-04-22) ─────────────────────────
SNR_THRESHOLD    = 2.0
MIN_DURATION_MIN = 3
SPEED_MIN        = 150
SPEED_MAX        = 350
MIN_POST_QUAKE_H = 1.5
MAX_POST_QUAKE_H = 22.0
POLYNOMIAL_ORDER = 4
MIN_ARC_EPOCHS   = 120
ELEV_CUTOFF      = 20
RESAMPLE_SEC     = 30
LONG_BASELINE_KM = 1000
KP_THRESHOLD     = 4.0
PARAM_FREEZE_DATE = "2025-04-22"

# ── Calibration model (frozen) ─────────────────────────────────────
CALIB_A = 2283.839
CALIB_B = 0.771
CALIB_C = 2.614

def predict_wave(tec, mw, dist_km):
    return CALIB_A * tec * (10**(CALIB_B*mw)) / (dist_km**CALIB_C)

STATIONS = {
    # Hawaii anchor network (original)
    "mkea": {"lat": 19.801,  "lon": -155.456, "alt": 3763},
    "kokb": {"lat": 22.127,  "lon": -159.665, "alt": 1167},
    "hnlc": {"lat": 21.297,  "lon": -157.816, "alt":    5},
    # Western Pacific
    "guam": {"lat": 13.489,  "lon":  144.868, "alt":   83},
    "kwj1": {"lat":  8.722,  "lon":  167.730, "alt":   39},  # Kwajalein -- Central Pacific relay
    "noum": {"lat": -22.270, "lon":  166.413, "alt":   69},  # Noumea NC -- SW Pacific
    # South Pacific
    "chat": {"lat": -43.956, "lon": -176.566, "alt":   63},
    "auck": {"lat": -36.602, "lon":  174.834, "alt":  106},  # Auckland NZ -- South Pacific
    # Tahiti
    "thti": {"lat": -17.577, "lon": -149.606, "alt":   87},
    "thtg": {"lat": -17.577, "lon": -149.606, "alt":   87},
    # West Coast -- Cascadia upstream
    "holb": {"lat":  50.640, "lon": -128.133, "alt":  180},  # Holberg BC -- Cascadia anchor
    # Japan / Kuril upstream (CDDIS IGS)
    "mizu": {"lat":  39.135, "lon":  141.133, "alt":   61},
    "usud": {"lat":  36.133, "lon":  138.362, "alt": 1508},
    "aira": {"lat":  31.824, "lon":  130.599, "alt":   31},
    "tskb": {"lat":  36.106, "lon":  140.087, "alt":   43},
    "yssz": {"lat":  46.997, "lon":  142.712, "alt":   89},
    "khaj": {"lat":  53.045, "lon":  158.632, "alt":  152},
    # Philippines / Taiwan relay
    "pimo": {"lat":   9.773, "lon":  118.759, "alt":   41},
    "cnmr": {"lat":  24.964, "lon":  121.380, "alt":  222},
    "pohn": {"lat":   6.959, "lon":  158.213, "alt":   50},
}

# V5 -- geographic zone constraints
# Prevents cross-basin spurious pairs (e.g. HOLB-Hawaii on Japan/Kermadec events).
# Each entry defines the ONLY epicenter bounding box where that station may contribute.
STATION_ZONE_CONSTRAINTS = {
    "MKEA": None,
    "KOKB": None,
    "HNLC": None,
    "GUAM": None,
    "CHAT": None,
    "THTI": None,
    "THTG": None,
    "AUCK": None,
    "NOUM": None,
    "KWJ1": None,
    "HOLB": {"lat_min": 40.0, "lat_max": 52.0, "lon_min": -135.0, "lon_max": -120.0},
    "MIZU": {"lat_min": 28.0, "lat_max": 46.0, "lon_min": 128.0, "lon_max": 146.0},
    "USUD": {"lat_min": 28.0, "lat_max": 46.0, "lon_min": 128.0, "lon_max": 146.0},
    "AIRA": {"lat_min": 28.0, "lat_max": 46.0, "lon_min": 128.0, "lon_max": 146.0},
    "TSKB": {"lat_min": 28.0, "lat_max": 46.0, "lon_min": 128.0, "lon_max": 146.0},
    "YSSZ": {"lat_min": 40.0, "lat_max": 56.0, "lon_min": 138.0, "lon_max": 158.0},
    "KHAJ": {"lat_min": 45.0, "lat_max": 58.0, "lon_min": 150.0, "lon_max": 168.0},
    "PIMO": {"lat_min": -5.0, "lat_max": 25.0, "lon_min": 95.0, "lon_max": 130.0},
    "CNMR": {"lat_min": 18.0, "lat_max": 30.0, "lon_min": 115.0, "lon_max": 128.0},
    "POHN": {"lat_min": -5.0, "lat_max": 20.0, "lon_min": 145.0, "lon_max": 175.0},
}

def _pair_zone_ok(s1_name, s2_name, event_lat, event_lon):
    """Return False if either station zone constraint excludes this epicenter."""
    for stn in (s1_name, s2_name):
        if stn.upper() in STATION_ZONE_CONSTRAINTS:
            z = STATION_ZONE_CONSTRAINTS[stn.upper()]
            if z is None:
                continue
            if not (z["lat_min"] <= event_lat <= z["lat_max"] and
                    z["lon_min"] <= event_lon <= z["lon_max"]):
                return False
    return True



HILO = {"lat": 19.730, "lon": -155.087}  # tide gauge target

F1,F2=1575.42e6,1227.60e6; LAM1=2.998e8/F1; LAM2=2.998e8/F2
K=40.3e16*(1/F2**2-1/F1**2); MU=3.986005e14; OMEGA_E=7.2921151467e-5; RE=6371000.0

def fetch_kp(quake_utc_str):
    """
    Fetch the actual Kp index from NOAA Space Weather at the time of the quake.
    Returns float Kp value or None on failure.
    NOAA SWPC planetary K-index feed: 3-hour cadence, past 7 days.
    """
    try:
        import urllib.request
        url = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json"
        req = urllib.request.Request(url, headers={"User-Agent": "gps-tsunami-detector"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())

        # data[0] is the header row: ["time_tag","Kp","Kp_fraction","a_running","station_count"]
        quake_dt = datetime.fromisoformat(quake_utc_str.replace("Z", "+00:00"))

        best_kp = None
        best_dt = None
        for row in data[1:]:
            try:
                t = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                kp_val = float(row[1])
                dt = abs((t - quake_dt).total_seconds())
                if best_dt is None or dt < best_dt:
                    best_dt = dt
                    best_kp = kp_val
            except:
                continue

        if best_kp is not None and best_dt is not None and best_dt > 3 * 3600:
            log.info("  Kp: no reading within 3 h of the quake (feed covers the last 7 days) — gate disabled")
            return None
        if best_kp is not None:
            log.info(f"  Kp index at quake time: {best_kp} "
                     f"({'DISTURBED — gate active' if best_kp >= KP_THRESHOLD else 'quiet'})")
        return best_kp

    except Exception as e:
        log.warning(f"  Kp fetch failed: {e} — gate disabled for this event")
        return None



def haversine_km(la1, lo1, la2, lo2):
    import math
    R=6371.0; la1,lo1,la2,lo2=map(math.radians,[la1,lo1,la2,lo2])
    dlat=la2-la1; dlon=lo2-lo1
    a=math.sin(dlat/2)**2+math.cos(la1)*math.cos(la2)*math.sin(dlon/2)**2
    return R*2*math.asin(math.sqrt(a))

def compute_dart_score(dart_result):
    """
    Convert check_dart_network() result to 0-1 score.
    0.0 = no data or no signal.  1.0 = strong multi-buoy confirmation.
    """
    if not dart_result or dart_result.get("buoys_with_data", 0) == 0:
        return 0.0
    confirming = dart_result.get("confirming_buoys", 0)
    if confirming == 0:
        return 0.0
    base = {1: 0.45, 2: 0.72}.get(confirming, 0.90)
    max_sigma = 0.0
    for b in dart_result.get("results", {}).values():
        if b.get("detected") and b.get("detection"):
            max_sigma = max(max_sigma, b["detection"].get("sigma_score", 0))
    sigma_boost = min((max_sigma - 3.0) / 10.0, 0.10) if max_sigma > 3 else 0.0
    return min(round(base + sigma_boost, 3), 1.0)


def _fmt_num(value, fmt=".3f", missing="—"):
    if value is None:
        return missing
    try:
        return format(value, fmt)
    except (TypeError, ValueError):
        return missing


def compute_combined_confidence(tec_detected, dart_score, dart_status, sw_score, const_agreement=None, dtec_corroborates=False, ionosonde_confirmed=False, tsunamigenic_weight=0.5):
    """
    Multi-sensor fusion confidence score (0-1).

    TEC coherence (GPS):  up to 0.55  — reliability reduced by space weather
    DART ocean pressure:  up to 0.45  — independent of ionosphere

    dart_status: 'pending' | 'no_buoys' | 'negative' | 'confirmed'
    """
    tec_reliability = max(1.0 - sw_score * 0.6, 0.2)
    tec_contrib = 0.55 * tec_reliability * tsunamigenic_weight if tec_detected else 0.0
    if dart_status in ("pending", "no_buoys"):
        dart_contrib = 0.0
    elif dart_status == "negative":
        dart_contrib = -0.08 if tec_detected else 0.0
    else:
        dart_contrib = dart_score * 0.45
    # Constellation agreement bonus/penalty (0 if only GPS available)
    const_contrib = 0.0
    if const_agreement is not None and tec_detected:
        lbl = const_agreement.get('agreement_label', 'single_constellation')
        if const_agreement.get('n_available', 1) >= 2:
            if lbl == 'agreement':     const_contrib =  0.10
            elif lbl == 'disagreement': const_contrib = -0.10
            elif lbl == 'partial':      const_contrib =  0.03
    # dTEC/dt corroboration — small boost (not independent, same GPS data)
    dtec_contrib = 0.05 if (dtec_corroborates and tec_detected) else 0.0
    # Ionosonde foF2 — truly independent HF radar, significant boost
    iono_contrib = 0.12 if (ionosonde_confirmed and tec_detected) else 0.0
    confidence = max(tec_contrib + dart_contrib + const_contrib + dtec_contrib + iono_contrib, 0.0)
    return min(round(confidence, 3), 1.0)


CONST_FREQ = {
    'G': (1575.42e6, 1227.60e6),
    'R': (1602.00e6, 1246.00e6),
    'E': (1575.42e6, 1207.14e6),
}
CONST_K   = {c: 40.3e16*(1/f2**2-1/f1**2) for c,(f1,f2) in CONST_FREQ.items()}
CONST_LAM = {c: (2.998e8/f1, 2.998e8/f2)  for c,(f1,f2) in CONST_FREQ.items()}


# Second-frequency carrier phase per constellation, matching CONST_FREQ
# (GPS/GLONASS L2; Galileo E5b = L7).
SECOND_PHASE_PREFIX = {'G': 'L2', 'R': 'L2', 'E': 'L7'}


def _pick_phase(obs, prefix):
    """Carrier-phase variable starting with prefix that has the most data.

    RINEX 2 files have a single L1/L2; RINEX 3 files can carry several signal
    codes per frequency (e.g. L2W, L2L, L2X), not all tracked by every satellite.
    """
    cands = [v for v in obs.data_vars if str(v).startswith(prefix)]
    if len(cands) <= 1:
        return cands[0] if cands else None
    return max(cands, key=lambda v: int(np.count_nonzero(~np.isnan(obs[v].values))))


SPACE_WEATHER_MAX_AGE_H = 30  # SWPC feeds are real-time; older events get no gate


def compute_tec_for_constellation(obs_path, constellation, lat, lon, alt):
    if constellation not in CONST_FREQ:
        return None
    lam1, lam2 = CONST_LAM[constellation]
    k_val = CONST_K[constellation]
    try:
        import georinex as gr
        obs = gr.load(str(obs_path), use=constellation)
    except Exception as exc:
        log.debug(f'  [{constellation}] RINEX load failed: {exc}')
        return None
    l1v = _pick_phase(obs, 'L1')
    l2v = _pick_phase(obs, SECOND_PHASE_PREFIX[constellation])
    if not l1v or not l2v:
        return None
    l1d = obs[l1v]; l2d = obs[l2v]; arcs = []
    for sv in obs.sv.values:
        try:
            a = l1d.sel(sv=sv); b = l2d.sel(sv=sv)
            if a.ndim > 1: a = a.isel({d: 0 for d in a.dims if d != 'time'})
            if b.ndim > 1: b = b.isel({d: 0 for d in b.dims if d != 'time'})
            mask = (~np.isnan(a.values)) & (~np.isnan(b.values))
            times = a.time.values[mask]
            if len(times) < MIN_ARC_EPOCHS: continue
            l4 = a.values[mask] * lam1 - b.values[mask] * lam2
            sl_ = np.where(np.abs(np.diff(l4)) > 0.5)[0] + 1
            bds = [0] + list(sl_) + [len(l4)]
            for s, e in zip(bds[:-1], bds[1:]):
                if e - s < MIN_ARC_EPOCHS: continue
                tn = np.linspace(0, 1, e - s)
                try:
                    c = np.polyfit(tn, l4[s:e], POLYNOMIAL_ORDER)
                    r = (l4[s:e] - np.polyval(c, tn)) / k_val
                    ts = [pd.Timestamp(t).tz_localize('UTC') for t in times[s:e]]
                    arcs.append(pd.Series(r, index=ts))
                except: continue
        except: continue
    if not arcs: return None
    combined = pd.concat([s.resample(f'{RESAMPLE_SEC}s').mean() for s in arcs], axis=1)
    stacked = combined.median(axis=1).interpolate(limit=10)
    try:
        return bandpass(stacked, 1 / float(RESAMPLE_SEC))
    except Exception:
        return None


def compute_constellation_agreement(filts_by_const, quake_utc):
    qu = pd.Timestamp(quake_utc)
    window_start = qu + pd.Timedelta(hours=MIN_POST_QUAKE_H)
    window_end   = qu + pd.Timedelta(hours=MAX_POST_QUAKE_H)
    const_results = {}
    for const, filts in filts_by_const.items():
        if not filts:
            const_results[const] = {'available': False, 'anomaly': False, 'n_stations': 0}
            continue
        has_anomaly = False
        for sid, filt in filts.items():
            try:
                win = filt[(filt.index >= window_start) & (filt.index <= window_end)]
                pre = filt[filt.index < qu]
                if win.empty or pre.empty: continue
                noise = max(float(pre.std()), 1e-4)
                if float(win.abs().max()) > SNR_THRESHOLD * noise:
                    has_anomaly = True; break
            except Exception: continue
        const_results[const] = {'available': True, 'anomaly': has_anomaly, 'n_stations': len(filts)}
    available = [c for c, v in const_results.items() if v['available']]
    detecting = [c for c, v in const_results.items() if v.get('anomaly')]
    n_avail = len(available); n_detect = len(detecting)
    if n_avail == 0:       label, score = 'no_data', 0.0
    elif n_avail == 1:     label, score = 'single_constellation', 0.5
    else:
        frac = n_detect / n_avail
        if frac >= 0.67:   label, score = 'agreement', round(0.8 + 0.2*frac, 2)
        elif frac <= 0.34: label, score = 'disagreement', 0.2
        else:              label, score = 'partial', 0.5
    return {'constellations': const_results, 'n_available': n_avail,
            'n_detecting': n_detect, 'detecting': detecting,
            'agreement_score': score, 'agreement_label': label}




def bandpass(s,fs):
    nyq=0.5*fs; b,a=butter(4,[max(1/(120*60)/nyq,1e-6),min(1/(10*60)/nyq,0.999)],btype="band")
    return pd.Series(filtfilt(b,a,s.values),index=s.index)


def compute_dtec(filt):
    """
    Compute rate of change of TEC in TECU/min.
    Tsunami-driven ionospheric disturbances have a sharp leading-edge
    dTEC/dt spike at the wave front, distinct from smooth geomagnetic changes.
    """
    if filt is None or len(filt) < 5:
        return None
    diff = filt.diff().dropna()
    dtec_per_min = diff * (60.0 / RESAMPLE_SEC)
    smoothed = dtec_per_min.rolling(window=5, center=True, min_periods=3).mean()
    return smoothed.dropna()


def get_dtec_onsets(dtec, quake_utc):
    """
    Detect sharp dTEC/dt spikes in the post-quake detection window.
    Uses 3-sigma threshold relative to pre-quake baseline.
    Returns list of onset dicts.
    """
    if dtec is None or dtec.empty:
        return []
    qu = pd.Timestamp(quake_utc)
    pre = dtec[dtec.index < qu]
    if pre.empty or len(pre) < 6:
        return []
    noise = max(float(pre.abs().std()), 1e-5)
    threshold = 3.0 * noise
    win_start = qu + pd.Timedelta(hours=MIN_POST_QUAKE_H)
    win_end   = qu + pd.Timedelta(hours=MAX_POST_QUAKE_H)
    window = dtec[(dtec.index >= win_start) & (dtec.index <= win_end)]
    if window.empty:
        return []
    onsets = []; in_ev = False; ev_start = None; ev_peak = 0.0
    for t, v in window.items():
        if abs(v) >= threshold:
            if not in_ev: in_ev = True; ev_start = t; ev_peak = abs(v)
            else: ev_peak = max(ev_peak, abs(v))
        else:
            if in_ev and ev_peak > threshold:
                post_h = (ev_start - qu).total_seconds() / 3600
                onsets.append({
                    "time":              ev_start.isoformat(),
                    "post_h":            round(post_h, 2),
                    "dtec_max_tecu_min": round(ev_peak, 4),
                    "noise_std":         round(noise, 5),
                    "snr_dtec":          round(ev_peak / noise, 1),
                })
            in_ev = False; ev_peak = 0.0
    return onsets


def _rinex_obs_path(rinex_dir, sid, doy, yr2):
    """First existing observation archive (.Z or .gz) for station/day."""
    base = rinex_dir / f"{sid}{doy:03d}0.{yr2}o"
    for ext in (".Z", ".gz"):
        p = Path(str(base) + ext)
        if p.exists():
            return p
    return base.with_suffix(".Z")

def _rinex_nav_path(rinex_dir, sid, doy, yr2):
    base = rinex_dir / f"{sid}{doy:03d}0.{yr2}n"
    for ext in (".Z", ".gz"):
        p = Path(str(base) + ext)
        if p.exists():
            return p
    return base.with_suffix(".Z")

def decompress(gz):
  p = Path(gz)
  if p.suffix == ".gz":
      out = Path(str(p)[:-3])
  else:
      out = Path(str(p).replace(".Z", ""))
  if out.exists():
      return out
  try:
      raw = open(p, "rb").read()
      if p.suffix == ".gz":
          import gzip
          raw = gzip.decompress(raw)
      else:
          import ncompress
          raw = ncompress.decompress(raw)
      if raw[:1] == b"<":
          return None
      open(out, "wb").write(raw)
      return out
  except Exception:
      return None

def keplerian_to_ecef(rec,t):
    try:
        Crs=rec[4];dn=rec[5];M0=rec[6];Cuc=rec[7];e=rec[8];Cus=rec[9];sqA=rec[10]
        toe=rec[11];Cic=rec[12];O0=rec[13];Cis=rec[14];i0=rec[15];Crc=rec[16]
        om=rec[17];Od=rec[18];Id=rec[19]; A=sqA**2; n=np.sqrt(MU/A**3)+dn
        # Seconds of the GPS week (the ephemeris toe is in seconds of the week).
        # Before 2026-12-01 this used seconds of the day, so positions were only
        # right on Sundays (GPS week day 0). Leap seconds (~18 s) are negligible here.
        _t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        sow = ((_t - datetime(1980, 1, 6, tzinfo=timezone.utc)).total_seconds()) % 604800
        tk = sow - toe
        if tk>302400: tk-=604800
        elif tk<-302400: tk+=604800
        Mk=M0+n*tk; Ek=Mk
        for _ in range(10): Ek=Mk+e*np.sin(Ek)
        vk=np.arctan2(np.sqrt(1-e**2)*np.sin(Ek),np.cos(Ek)-e)
        uk=om+vk; rk=A*(1-e*np.cos(Ek)); ik=i0+Id*tk
        uk+=Cus*np.sin(2*uk)+Cuc*np.cos(2*uk)
        rk+=Crs*np.sin(2*uk)+Crc*np.cos(2*uk)
        ik+=Cis*np.sin(2*uk)+Cic*np.cos(2*uk)
        xo=rk*np.cos(uk); yo=rk*np.sin(uk)
        Ok=O0+(Od-OMEGA_E)*tk-OMEGA_E*toe
        return float(xo*np.cos(Ok)-yo*np.cos(ik)*np.sin(Ok)),\
               float(xo*np.sin(Ok)+yo*np.cos(ik)*np.cos(Ok)),float(yo*np.sin(ik))
    except: return None

def get_elev(nav,sv,epoch,lat,lon,alt):
    recs=nav.get(sv,[])
    if not recs: return None
    cl=min(recs,key=lambda r:abs((r[0]-epoch).total_seconds()))
    if abs((cl[0]-epoch).total_seconds())>7200: return None
    pos=keplerian_to_ecef(cl[1],epoch)
    if not pos: return None
    d=np.sqrt(sum(p**2 for p in pos))
    if not 20000e3<d<30000e3: return None
    la=np.radians(lat); lo_=np.radians(lon); r=RE+alt
    rx=np.array([r*np.cos(la)*np.cos(lo_),r*np.cos(la)*np.sin(lo_),r*np.sin(la)])
    sv_=np.array(pos); diff=sv_-rx; dist_=np.linalg.norm(diff)
    if dist_<1e6: return None
    return float(np.degrees(np.arcsin(np.clip(np.dot(diff/dist_,rx/np.linalg.norm(rx)),-1,1))))

def parse_nav(path):
    nav={}
    try:
        lines=open(path,'r',errors='replace').readlines(); in_h=True; i=0
        while i<len(lines):
            line=lines[i]
            if in_h:
                if 'END OF HEADER' in line: in_h=False
                i+=1; continue
            if len(line)<22: i+=1; continue
            try:
                prn=int(line[0:2]); yr=int(line[3:5]); mo=int(line[6:8])
                dy=int(line[9:11]); hr=int(line[12:14]); mn=int(line[15:17]); sc=float(line[17:22])
                yr_f=2000+yr if yr<80 else 1900+yr
                ep=datetime(yr_f,mo,dy,hr,mn,int(sc),tzinfo=timezone.utc)
                def pv(s):
                    try: return float(s.strip().replace('D','E').replace('d','e'))
                    except: return 0.0
                rec=[pv(line[22:41]),pv(line[41:60]),pv(line[60:79])]
                for j in range(1,8):
                    if i+j>=len(lines): break
                    row=lines[i+j]
                    for kk in range(4): s=3+kk*19; rec.append(pv(row[s:s+19]) if s+19<=len(row) else 0.0)
                nav.setdefault(f"G{prn:02d}",[]).append((ep,rec)); i+=8
            except: i+=1; continue
    except: pass
    return nav

def compute_tec(obs_path, nav, lat, lon, alt):
    try:
        import georinex as gr
        obs = gr.load(str(obs_path), use='G')
    except Exception as e:
        log.warning(f"Load failed {obs_path}: {e}"); return None
    l1v=_pick_phase(obs,'L1')
    l2v=_pick_phase(obs,'L2')
    if not l1v or not l2v: return None
    l1d=obs[l1v]; l2d=obs[l2v]; arcs=[]; nk=ne=0
    for sv in obs.sv.values:
        try:
            a=l1d.sel(sv=sv); b=l2d.sel(sv=sv)
            if a.ndim>1: a=a.isel({d:0 for d in a.dims if d!='time'})
            if b.ndim>1: b=b.isel({d:0 for d in b.dims if d!='time'})
            mask=(~np.isnan(a.values))&(~np.isnan(b.values))
            times=a.time.values[mask]
            if len(times)<MIN_ARC_EPOCHS: continue
            if nav:
                mid=pd.Timestamp(times[len(times)//2]).to_pydatetime().replace(tzinfo=timezone.utc)
                el=get_elev(nav,str(sv),mid,lat,lon,alt)
                if el is not None and el<ELEV_CUTOFF: ne+=1; continue
            l4=a.values[mask]*LAM1-b.values[mask]*LAM2
            sl_=np.where(np.abs(np.diff(l4))>0.5)[0]+1
            bds=[0]+list(sl_)+[len(l4)]
            for s,e in zip(bds[:-1],bds[1:]):
                if e-s<MIN_ARC_EPOCHS: continue
                tn=np.linspace(0,1,e-s)
                try:
                    c=np.polyfit(tn,l4[s:e],POLYNOMIAL_ORDER)
                    r=(l4[s:e]-np.polyval(c,tn))/K
                    ts=[pd.Timestamp(t).tz_localize("UTC") for t in times[s:e]]
                    arcs.append(pd.Series(r,index=ts)); nk+=1
                except: continue
        except: continue
    if not arcs: return None
    combined=pd.concat([s.resample(f"{RESAMPLE_SEC}s").mean() for s in arcs],axis=1)
    stacked=combined.median(axis=1).interpolate(limit=10)
    return bandpass(stacked, 1/float(RESAMPLE_SEC))

def get_onsets(filt):
    t0=filt.index[0]
    pre=filt[(filt.index>=t0)&(filt.index<t0+pd.Timedelta(hours=3))]
    if pre.empty or pre.std()==0: return [],0
    noise=pre.std(); above=filt.abs()>SNR_THRESHOLD*noise
    events=[]; in_ev=False; start=None
    for t,v in above.items():
        if v and not in_ev: in_ev=True; start=t
        elif not v and in_ev:
            dur=(t-start).total_seconds()/60
            if dur>=MIN_DURATION_MIN:
                seg=filt[start:t]
                events.append({"time":start.isoformat(),"dur_min":dur,
                               "snr":float(seg.abs().max()/noise)})
            in_ev=False
    return events, float(noise)

# ── v6: epicentre moveout + permutation significance ──────────────────────
# Design fixed 2026-12-01 BEFORE evaluation (not tuned on any event):
# a tsunami-driven disturbance reaches each station at about
#   t_s = t_quake + d_s / v + tau
# (d_s = epicentre distance, v = one common speed, tau = common delay for the
# gravity wave to reach the ionosphere and for the pierce-point offset).
# Statistic: the largest number of stations with an onset within +-TOL of that
# prediction, over a grid of (v, tau), among station sets spanning >= 1000 km.
# Null: each station's onsets are circularly shifted at random within the
# analysis window (keeps every station's own trigger rate) N times; p-value is
# the fraction of shuffles that match or beat the observed count.
MOVEOUT_SPEEDS_MS  = np.arange(150, 351, 10)
MOVEOUT_TAU_H      = np.arange(0.0, 0.76, 0.083)   # 0-45 min in 5-min steps
MOVEOUT_TOL_H      = 20 / 60
MOVEOUT_MIN_STA    = 3
MOVEOUT_MIN_SPAN_KM = 1000
MOVEOUT_TOP_K      = 3      # strongest onsets per station (by SNR) inside the window
MOVEOUT_N_SHUFFLE  = 200
MOVEOUT_P_MAX      = 0.01


def _moveout_stat(times_by_sta, dists, v_grid, tau_grid, tol, span_min):
    """Best (count, v, tau, hit stations) over the grid."""
    best = (0, None, None, [])
    sids = list(times_by_sta)
    for v in v_grid:
        base = {sid: dists[sid] * 1000.0 / v / 3600.0 for sid in sids}
        for tau in tau_grid:
            hits = []
            for sid in sids:
                ts = times_by_sta[sid]
                if ts.size and np.min(np.abs(ts - (base[sid] + tau))) <= tol:
                    hits.append(sid)
            if len(hits) > best[0]:
                ds = [dists[h] for h in hits]
                if max(ds) - min(ds) >= span_min:
                    best = (len(hits), float(v), float(tau), hits)
    return best


def detect_moveout(onsets, epi_lat, epi_lon, quake_utc, seed=0):
    """v6 detector. Returns a dict; 'detected' is True only if significant."""
    qu = pd.Timestamp(quake_utc)
    lo, hi = MIN_POST_QUAKE_H, MAX_POST_QUAKE_H
    times, dists = {}, {}
    for sid, ev in onsets.items():
        if sid not in STATIONS or not _pair_zone_ok(sid, sid, epi_lat, epi_lon):
            continue
        tw = [((pd.Timestamp(o["time"]) - qu).total_seconds() / 3600, float(o.get("snr") or 0)) for o in ev]
        tw = sorted([x for x in tw if lo <= x[0] <= hi], key=lambda x: -x[1])[:MOVEOUT_TOP_K]
        times[sid] = np.array([x[0] for x in tw])
        dists[sid] = haversine_km(epi_lat, epi_lon, STATIONS[sid]["lat"], STATIONS[sid]["lon"])
    out = {"version": "v6-moveout", "stations_used": sorted(times),
           "n_onsets": int(sum(a.size for a in times.values())),
           "tol_min": round(MOVEOUT_TOL_H * 60), "min_stations": MOVEOUT_MIN_STA,
           "top_k": MOVEOUT_TOP_K,
           "p_max": MOVEOUT_P_MAX, "detected": False}
    if len(times) < MOVEOUT_MIN_STA:
        out["reason"] = "fewer than 3 stations"
        return out
    obs = _moveout_stat(times, dists, MOVEOUT_SPEEDS_MS, MOVEOUT_TAU_H, MOVEOUT_TOL_H, MOVEOUT_MIN_SPAN_KM)
    out.update({"best_count": obs[0], "speed_ms": obs[1],
                "tau_min": None if obs[2] is None else round(obs[2] * 60),
                "hit_stations": obs[3]})
    if obs[0] < MOVEOUT_MIN_STA:
        any_span = _moveout_stat(times, dists, MOVEOUT_SPEEDS_MS, MOVEOUT_TAU_H, MOVEOUT_TOL_H, 0.0)[0]
        spread = max(dists.values()) - min(dists.values())
        if any_span >= MOVEOUT_MIN_STA and spread < MOVEOUT_MIN_SPAN_KM:
            out["reason"] = (f"stations sit at similar distances (spread {spread:.0f} km < "
                             f"{MOVEOUT_MIN_SPAN_KM} km); moveout cannot be resolved")
        else:
            out["reason"] = f"best moveout fit {obs[0]} station(s) < {MOVEOUT_MIN_STA}"
        out["p_value"] = None
        return out
    rng = np.random.default_rng(seed)
    width = hi - lo
    ge = 0
    for _ in range(MOVEOUT_N_SHUFFLE):
        sh = {sid: lo + ((t - lo + rng.uniform(0, width)) % width) for sid, t in times.items()}
        if _moveout_stat(sh, dists, MOVEOUT_SPEEDS_MS, MOVEOUT_TAU_H, MOVEOUT_TOL_H,
                         MOVEOUT_MIN_SPAN_KM)[0] >= obs[0]:
            ge += 1
    p = (ge + 1) / (MOVEOUT_N_SHUFFLE + 1)
    out["p_value"] = round(p, 4)
    out["detected"] = bool(p <= MOVEOUT_P_MAX)
    if obs[3]:
        first = min(dists[h] for h in obs[3]) * 1000 / obs[1] / 3600 + obs[2]
        out["onset_post_h"] = round(first, 2)
    out["reason"] = "significant moveout" if out["detected"] else f"not significant (p={p:.3f})"
    return out


def detect_lb(filts, onsets, epi_lat, epi_lon, quake_utc):
    qu=pd.Timestamp(quake_utc); pairs=[]
    for s1,s2 in combinations(list(filts.keys()),2):
        ev1=onsets.get(s1,[]); ev2=onsets.get(s2,[])
        if not ev1 or not ev2: continue
        s2s=haversine_km(STATIONS[s1]["lat"],STATIONS[s1]["lon"],
                         STATIONS[s2]["lat"],STATIONS[s2]["lon"])
        if s2s<LONG_BASELINE_KM: continue
        d1=haversine_km(epi_lat,epi_lon,STATIONS[s1]["lat"],STATIONS[s1]["lon"])
        d2=haversine_km(epi_lat,epi_lon,STATIONS[s2]["lat"],STATIONS[s2]["lon"])
        ddist=abs(d1-d2)
        for o1 in ev1:
            for o2 in ev2:
                t1=pd.Timestamp(o1["time"]); t2=pd.Timestamp(o2["time"])
                if (t1-qu).total_seconds()<MIN_POST_QUAKE_H*3600: continue
                if (t1-qu).total_seconds()>MAX_POST_QUAKE_H*3600: continue
                if (t2-qu).total_seconds()<MIN_POST_QUAKE_H*3600: continue
                if (t2-qu).total_seconds()>MAX_POST_QUAKE_H*3600: continue
                dt=abs((t1-t2).total_seconds())/60
                speed=ddist*1000/(dt*60) if dt>0.5 else float('inf')
                closer=s1 if d1<d2 else s2
                earlier=s1 if t1<t2 else s2
                if SPEED_MIN<=speed<=SPEED_MAX and closer==earlier:
                    post_h=(min(t1,t2)-qu).total_seconds()/3600
                    pairs.append({
                        "pair":f"{s1}-{s2}",
                        "onset_utc":min(t1,t2).isoformat(),
                        "post_h":round(post_h,2),
                        "speed_ms":round(speed,1),
                        "delay_min":round(dt,1),
                        "snr_near":round(o1["snr"] if d1<d2 else o2["snr"],2),
                        "snr_far":round(o2["snr"] if d1<d2 else o1["snr"],2),
                        "baseline_km":round(s2s),
                    })
    return pairs


def _dump_links(links, path):
    """Save v7 links (with raw slant TEC) for the study lab: one compressed npz per event."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [lk["raw"] for lk in links if "raw" in lk]
    if not rows:
        return
    sizes = np.array([len(r["t"]) for r in rows])
    cat = lambda k, dt: np.concatenate([np.asarray(r[k], dtype=dt) for r in rows])
    np.savez_compressed(
        path,
        sizes=sizes,
        sid=np.array([lk["sid"] for lk in links if "raw" in lk]),
        sv=np.array([lk["sv"] for lk in links if "raw" in lk]),
        t=cat("t", "datetime64[s]").astype("int64"),
        stec=cat("stec", "float32"),
        el=cat("el", "float32"),
        ipp_lat=cat("ipp_lat", "float32"),
        ipp_lon=cat("ipp_lon", "float32"),
    )


def run_event(event, kp_override=None):
    """Run detector on a single event. Returns prediction dict."""
    rinex_dir = Path(event.get("rinex_dir", f"rinex_live/{event['usgs_id']}"))
    quake_utc = event["quake_utc"]
    epi_lat   = event["lat"]
    epi_lon   = event["lon"]
    mw        = event["magnitude"]

    quake_dt = datetime.fromisoformat(quake_utc.replace("Z","+00:00"))
    year = quake_dt.year
    doy  = quake_dt.timetuple().tm_yday
    yr2  = str(year)[-2:]

    log.info(f"\nRunning detector: {event['usgs_id']}")
    log.info(f"  {event['place']}  Mw{mw}  {quake_utc[:16]}")

    # The detection window runs to +MAX_POST_QUAKE_H, which crosses midnight UTC
    # for most quakes. Read every UTC day the window touches (the downloader
    # fetches day-1..day+1) and join each station's series. Before 2026-12-01
    # only the quake's own day was read, so on average ~half the window was
    # never analysed (none of it for quakes late in the UTC day).
    _end_dt = quake_dt + timedelta(hours=MAX_POST_QUAKE_H)
    days = []
    _d = quake_dt.date()
    while _d <= _end_dt.date():
        _dd = datetime(_d.year, _d.month, _d.day, tzinfo=timezone.utc)
        days.append((_dd.year, _dd.timetuple().tm_yday, str(_dd.year)[-2:]))
        _d = _d + timedelta(days=1)

    def _load_nav(sid, d_doy, d_yr2):
        ng = _rinex_nav_path(rinex_dir, sid, d_doy, d_yr2)
        if not ng.exists():
            return {}
        np_ = decompress(ng)
        nav = parse_nav(np_) if np_ else {}
        if nav:
            tsv = list(nav.keys())[0]; pos = keplerian_to_ecef(nav[tsv][0][1], nav[tsv][0][0])
            if pos:
                d = np.sqrt(sum(p**2 for p in pos)) / 1000
                if not 20000 < d < 30000:
                    nav = {}
        return nav

    def _joined(sid, fn):
        parts = []
        for _y, d_doy, d_yr2 in days:
            og = _rinex_obs_path(rinex_dir, sid, d_doy, d_yr2)
            if not og.exists():
                continue
            op = decompress(og)
            if not op:
                continue
            f = fn(op, d_doy, d_yr2)
            if f is not None and len(f):
                parts.append(f)
        if not parts:
            return None
        out = pd.concat(parts).sort_index()
        return out[~out.index.duplicated(keep="first")]

    filts = {}
    for sid in STATIONS:
        scfg = STATIONS[sid]
        filt = _joined(sid, lambda op, d_doy, d_yr2: compute_tec(
            op, _load_nav(sid, d_doy, d_yr2), scfg['lat'], scfg['lon'], scfg['alt']))
        if filt is not None:
            filts[sid] = filt
            log.info(f"    → {sid.upper()} OK  ({filt.index.min()} .. {filt.index.max()})")


    # Multi-constellation TEC (GLONASS + Galileo cross-check)
    filts_by_const = {'G': filts}
    for _const in ('R', 'E'):
        _cfilts = {}
        for _sid in STATIONS:
            _scfg = STATIONS[_sid]
            _cf = _joined(_sid, lambda op, d_doy, d_yr2, _c=_const, _s=_scfg: compute_tec_for_constellation(
                op, _c, _s['lat'], _s['lon'], _s['alt']))
            if _cf is not None: _cfilts[_sid] = _cf
        if _cfilts: log.info(f"  [{_const}] {len(_cfilts)} station(s) with data")
        filts_by_const[_const] = _cfilts
    if len(filts) < 2:
        log.warning(f"  Insufficient stations ({len(filts)})")
        return {"detected": False, "reason": "insufficient_stations",
                "stations_processed": list(filts.keys())}


    # dTEC/dt rate-of-change computation
    # Tsunami wave fronts create sharp dTEC/dt spikes that precede
    # the sustained amplitude disturbance the main detector sees.
    dtec_filts  = {}
    dtec_onsets_map = {}
    for _sid, _filt in filts.items():
        _dtec = compute_dtec(_filt)
        if _dtec is not None:
            dtec_filts[_sid]      = _dtec
            dtec_onsets_map[_sid] = get_dtec_onsets(_dtec, quake_utc)
            _n = len(dtec_onsets_map[_sid])
            if _n > 0:
                _best = max(dtec_onsets_map[_sid], key=lambda x: x['snr_dtec'])
                log.info(f"  [{_sid.upper()}] dTEC/dt: {_n} onset(s) "
                         f"peak_snr={_fmt_num(_best.get('snr_dtec'), '.1f')} "
                         f"at +{_fmt_num(_best.get('post_h'), '.1f')}h")

    # Get onsets
    onsets = {}
    onset_summary = {}
    for sid, filt in filts.items():
        ev, noise = get_onsets(filt)
        onsets[sid] = ev
        onset_summary[sid] = {
            "n_triggers": len(ev),
            "noise_tecu": round(noise, 4),
            "triggers": ev[:5]  # first 5 only
        }

    # Detect long-baseline pairs
    pairs = detect_lb(filts, onsets, epi_lat, epi_lon, quake_utc)

    # Apply Kp gate
    kp = kp_override  # will be filled in later if not provided
    kp_disturbed = kp is not None and kp >= KP_THRESHOLD

    # Best detection in window
    window_pairs = [p for p in pairs if MIN_POST_QUAKE_H <= p['post_h'] <= MAX_POST_QUAKE_H]
    window_pairs = [p for p in window_pairs
                   if _pair_zone_ok(p['pair'].split('-')[0],
                                    p['pair'].split('-')[1],
                                    epi_lat, epi_lon)]

    # v7: per-link TEC at ionospheric pierce points + tsunami-front stack (v7_links.py)
    try:
        import v7_links
        _links = []
        for _sid in STATIONS:
            _sc = STATIONS[_sid]
            for _y, _d_doy, _d_yr2 in days:
                _og = _rinex_obs_path(rinex_dir, _sid, _d_doy, _d_yr2)
                if not _og.exists():
                    continue
                _op = decompress(_og)
                _nv = _load_nav(_sid, _d_doy, _d_yr2)
                if not _op or not _nv:
                    continue
                _links += v7_links.extract_links(_op, _nv, _sid, _sc['lat'], _sc['lon'], _sc['alt'],
                                                 keplerian_to_ecef)
        v7 = v7_links.detect_front(_links, epi_lat, epi_lon, quake_utc)
        if os.environ.get("V7_DUMP_DIR"):
            _dump_links(_links, Path(os.environ["V7_DUMP_DIR"]) / f"{event.get('usgs_id', 'event')}.npz")
    except Exception as _e7:
        log.warning(f"  v7 failed: {_e7}")
        v7 = {"version": "v7-links", "detected": False, "reason": f"error: {_e7}"}
    log.info(f"  v7 links: {v7.get('n_links')} links / {v7.get('n_stations')} stations; front "
             f"v={v7.get('speed_ms')} tau={v7.get('tau_min')} S={v7.get('S')} p={v7.get('p_value')} -> "
             f"{'DETECTED' if v7.get('detected') else v7.get('reason')}")

    # Compact TEC traces for the event report (5-min means, -2 h .. +22 h)
    try:
        _qt = pd.Timestamp(quake_utc)
        _tr = {}
        for _sid, _f in filts.items():
            _w = _f[(_f.index >= _qt - pd.Timedelta(hours=2)) & (_f.index <= _qt + pd.Timedelta(hours=MAX_POST_QUAKE_H))]
            _w = _w.resample("5min").mean().dropna()
            if len(_w):
                _tr[_sid] = {"t_h": [round((ts - _qt).total_seconds() / 3600, 3) for ts in _w.index],
                             "tecu": [round(float(x), 4) for x in _w.values],
                             "dist_km": round(haversine_km(epi_lat, epi_lon, STATIONS[_sid]["lat"], STATIONS[_sid]["lon"])),
                             "lat": STATIONS[_sid]["lat"], "lon": STATIONS[_sid]["lon"]}
        Path("reports").mkdir(exist_ok=True)
        Path(f"reports/{event['usgs_id']}.tec.json").write_text(json.dumps(_tr), encoding="utf-8")
    except Exception as _te:
        log.warning(f"  TEC trace export failed: {_te}")

    v6 = detect_moveout(onsets, epi_lat, epi_lon, quake_utc)
    log.info(f"  v6 moveout: {v6.get('best_count', 0)} station(s) "
             f"v={v6.get('speed_ms')} tau={v6.get('tau_min')}min p={v6.get('p_value')} -> "
             f"{'DETECTED' if v6['detected'] else v6.get('reason')}")
    qu_ts = pd.Timestamp(quake_utc)
    onsets_post_h = {sid: [[round((pd.Timestamp(o["time"]) - qu_ts).total_seconds() / 3600, 3),
                            round(float(o.get("snr") or 0), 2)] for o in ev]
                     for sid, ev in onsets.items()}

    prediction = {
        "run_utc": datetime.now(timezone.utc).isoformat(),
        "param_freeze_date": PARAM_FREEZE_DATE,
        "v6": v6,
        "v7": v7,
        "onsets_post_h": onsets_post_h,
        "stations_processed": list(filts.keys()),
        "onset_summary": onset_summary,
        "lb_pairs_total": len(pairs),
        "lb_pairs_in_window": len(window_pairs),
        "kp": kp,
        "kp_disturbed": kp_disturbed,
        "detected": False,
        "detection": None,
        "wave_forecast": None,
    }

    if window_pairs and not (kp_disturbed and not event.get("is_tsunami_expected")):
        best = max(window_pairs, key=lambda x: x['snr_near']+x['snr_far'])
        prediction["detected"] = True
        prediction["detection"] = best

        # Wave height forecast
        detecting_sta = best['pair'].split('-')[0]
        dist_hilo = haversine_km(epi_lat, epi_lon, HILO['lat'], HILO['lon'])
        filt_s = filts[detecting_sta]
        onset_t = pd.Timestamp(best['onset_utc'])
        win = filt_s[(filt_s.index>=onset_t)&(filt_s.index<=onset_t+pd.Timedelta(hours=2))]
        if not win.empty:
            tec_amp = float(win.abs().max())
            pred_wave = predict_wave(tec_amp, mw, dist_hilo)
            wave_arrival_h = dist_hilo*1000/(200*3600)
            lead_min = (wave_arrival_h - best['post_h'])*60
            prediction["wave_forecast"] = {
                "tec_amp_tecu": round(tec_amp, 4),
                "detecting_station": detecting_sta,
                "dist_hilo_km": round(dist_hilo),
                "predicted_wave_m": round(pred_wave, 3),
                "predicted_arrival_h": round(wave_arrival_h, 1),
                "estimated_lead_min": round(lead_min),
                "model": f"w={CALIB_A}*TEC*10^({CALIB_B}*Mw)/d^{CALIB_C}",
                "note": "calibrated on Hawaii-corridor stations; "
                        "CHAT/GUAM may have higher error"
            }

        log.info(f"  ✓ DETECTED: {best['pair']} +{best['post_h']:.1f}h "
                 f"{best['speed_ms']:.0f}m/s")
        if prediction["wave_forecast"]:
            wf = prediction["wave_forecast"]
            log.info(f"  FORECAST: {wf['predicted_wave_m']:.3f}m at Hilo "
                     f"(+{wf['predicted_arrival_h']:.1f}h) "
                     f"lead={wf['estimated_lead_min']}min")
    else:
        reason = "kp_gated" if kp_disturbed else \
                 "no_coherent_pairs" if not window_pairs else "no_pairs"
        prediction["detected"] = False
        prediction["reason"] = reason
        log.info(f"  − No detection: {reason}")

    # Save plot
    plot_path = rinex_dir / "tec_plot.png"
    try:
        fig, ax = plt.subplots(figsize=(12, 4))
        qu = pd.Timestamp(quake_utc)
        colors = {"mkea":"#D85A30","kokb":"#185FA5","hnlc":"#7F77DD",
                  "guam":"#0F6E56","chat":"#BA7517","thti":"#8E44AD",
                  "mizu":"#C0392B","usud":"#E74C3C","aira":"#9B59B6",
                  "tskb":"#3498DB","yssz":"#1ABC9C","holb":"#95A5A6"}
        for sid, filt in filts.items():
            t = [(ts-qu).total_seconds()/3600 for ts in filt.index]
            ax.plot(t, filt.values, color=colors.get(sid,"gray"),
                    linewidth=0.8, alpha=0.75, label=sid.upper())
        ax.axvline(0, color="red", linestyle="--", linewidth=0.9, alpha=0.5)
        ax.axhline(0, color="gray", linewidth=0.3)
        if prediction["detection"]:
            d = prediction["detection"]
            ax.axvline(d['post_h'], color="green", linewidth=2.5, alpha=0.85)
            ax.annotate(f"{d['pair']}\n{d['speed_ms']:.0f}m/s",
                       (d['post_h'], 0.85), xycoords=('data','axes fraction'),
                       fontsize=8, color="green", fontweight="bold")
        status = "✓ DETECTED" if prediction["detected"] else "− No detection"
        ax.set_title(f"{event['place']}  Mw{mw}  {quake_utc[:16]} UTC  —  {status}",
                    fontsize=10, fontweight="bold")
        ax.set_xlabel("Hours after earthquake"); ax.set_ylabel("TEC (TECU)")
        ax.set_xlim(-1, 16); ax.legend(fontsize=7); ax.grid(alpha=0.15)
        fig.tight_layout()
        fig.savefig(plot_path, dpi=120)
        plt.close()
        prediction["plot_path"] = str(plot_path)
        log.info(f"  Saved plot: {plot_path}")
    except Exception as e:
        log.warning(f"  Plot failed: {e}")


    # Constellation agreement
    const_agreement = compute_constellation_agreement(filts_by_const, quake_utc)
    log.info(f"  CONSTELLATION: {const_agreement['n_detecting']}/{const_agreement['n_available']} "
             f"detecting  label={const_agreement['agreement_label']}  score={const_agreement['agreement_score']}")


    # dTEC/dt corroboration check
    # Does dTEC/dt onset precede or coincide with amplitude detection?
    dtec_corroboration = []
    if prediction.get('detected') and prediction.get('detection'):
        _det = prediction['detection']
        _amp_onset = pd.Timestamp(_det['onset_utc'])
        for _sid in _det['pair'].split('-'):
            for _de in dtec_onsets_map.get(_sid, []):
                _dt_min = (_amp_onset - pd.Timestamp(_de['time'])).total_seconds() / 60
                if -10 <= _dt_min <= 90:  # dTEC/dt within 90min before amplitude
                    dtec_corroboration.append({
                        'station':      _sid,
                        'dtec_post_h':  _de['post_h'],
                        'amp_post_h':   _det['post_h'],
                        'lead_min':     round(_dt_min, 1),
                        'snr_dtec':     _de['snr_dtec'],
                    })
                    break
    dtec_corroborates = len(dtec_corroboration) > 0
    prediction['dtec_onsets']        = dtec_onsets_map
    prediction['dtec_corroborates']  = dtec_corroborates
    prediction['dtec_corroboration'] = dtec_corroboration
    if dtec_corroborates:
        log.info(f"  dTEC/dt CORROBORATES detection — "
                 f"{len(dtec_corroboration)} station(s)")


    # Ionosonde foF2 cross-check (independent HF radar — GIRO Digisonde network)
    ionosonde_result    = None
    ionosonde_confirmed = False
    try:
        from ionosonde_checker import check_ionosonde_network
        _elat2 = event.get('lat') or event.get('latitude')
        _elon2 = event.get('lon') or event.get('longitude')
        if _elat2 is not None and _elon2 is not None:
            ionosonde_result    = check_ionosonde_network(quake_utc, _elat2, _elon2)
            ionosonde_confirmed = ionosonde_result.get('ionosonde_detected', False)
            _ci = ionosonde_result.get('confirming_stations', 0)
            _di = ionosonde_result.get('stations_with_data', 0)
            log.info(f'  IONOSONDE: confirmed={ionosonde_confirmed} {_ci}/{_di} stations')
    except ImportError:
        log.debug('  ionosonde_checker not available — skipping')
    except Exception as _ie:
        log.warning(f'  Ionosonde check failed: {_ie}')

    # DART buoy check (runs after TEC; skipped if wave hasn't had time to arrive)
    from datetime import datetime as _dt
    _now      = _dt.now(timezone.utc)
    _qdt2     = _dt.fromisoformat(quake_utc.replace("Z", "+00:00"))
    _post_h   = (_now - _qdt2).total_seconds() / 3600
    dart_result = None
    dart_score  = 0.0
    dart_status = "no_buoys"
    try:
        from dart_checker import check_dart_network
        _elat = event.get("lat") or event.get("latitude")
        _elon = event.get("lon") or event.get("longitude")
        if _elat is not None and _elon is not None:
            if _post_h < 1.5:
                dart_status = "pending"
                log.info(f"  DART: too early ({_post_h:.1f}h post-quake) — skipping")
            else:
                dart_result = check_dart_network(quake_utc, _elat, _elon)
                dart_score  = compute_dart_score(dart_result)
                if dart_result["buoys_checked"] == 0:
                    dart_status = "no_buoys"
                elif dart_result["tsunami_detected"]:
                    dart_status = "confirmed"
                else:
                    dart_status = "negative"
                log.info(
                    f"  DART: {dart_status}  score={dart_score:.2f}  "
                    f"confirming={dart_result['confirming_buoys']}/"
                    f"{dart_result['buoys_with_data']}"
                )
        else:
            log.warning("  DART: no epicenter coords in event — skipping")
    except Exception as _e:
        log.warning(f"  DART check failed: {_e}")
        dart_status = "no_buoys"

    # Space-weather quality gate (NOAA SWPC real-time feeds). The feeds describe
    # current conditions, so they are only meaningful close to the quake; for
    # older events the gate is recorded as not evaluated (score 0).
    if prediction.get("space_weather_score") is None:
        _age_h = (datetime.now(timezone.utc) - datetime.fromisoformat(quake_utc.replace("Z", "+00:00"))).total_seconds() / 3600
        if _age_h <= SPACE_WEATHER_MAX_AGE_H:
            try:
                _swq = get_space_weather_quality()
                prediction["space_weather_score"] = _swq.get("space_weather_score")
                prediction["space_weather_gated"] = _swq.get("space_weather_gated")
                prediction["space_weather_flags"] = _swq.get("space_weather_flags")
                log.info(f"  SPACE WEATHER: score={prediction['space_weather_score']}  "
                         f"flags={prediction['space_weather_flags']}")
            except Exception as _swe:
                log.warning(f"  Space weather check failed: {_swe}")
        else:
            prediction["space_weather_note"] = f"not evaluated: event is {_age_h:.0f} h old, feeds are real-time only"

    _tec  = prediction.get("detected", False)
    _sw = prediction.get("space_weather_score")
    if _sw is None:
        _sw = 0.0
    _ti = event.get("tsunamigenic_index")
    _tw = _ti if _ti is not None else 0.5
    combined_confidence = compute_combined_confidence(
        _tec, dart_score, dart_status, _sw, const_agreement,
        dtec_corroborates=dtec_corroborates,
        ionosonde_confirmed=ionosonde_confirmed,
        tsunamigenic_weight=_tw
    )
    prediction["constellation_agreement"] = const_agreement
    prediction["ionosonde_result"]         = ionosonde_result
    prediction["ionosonde_confirmed"]      = ionosonde_confirmed
    prediction["dart_result"]              = dart_result
    prediction["dart_score"]          = dart_score
    prediction["dart_status"]         = dart_status
    prediction["combined_confidence"] = combined_confidence
    log.info(f"  CONFIDENCE: TEC={'yes' if _tec else 'no'}  "
             f"DART={dart_status}({_fmt_num(dart_score, '.2f')})  sw={_fmt_num(_sw, '.2f')}  "
             f"combined={_fmt_num(combined_confidence)}")

    return prediction

def load_queue():
    if not Path(EVENT_QUEUE_FILE).exists():
        return None
    return json.loads(Path(EVENT_QUEUE_FILE).read_text())

def save_queue(q):
    Path(EVENT_QUEUE_FILE).write_text(json.dumps(q, indent=2))

def main(event_id=None):
    log.info("="*55)
    log.info("GPS Tsunami Detector — Detector Runner")
    log.info(f"Parameters frozen: {PARAM_FREEZE_DATE}")
    log.info("="*55)

    queue = load_queue()
    if not queue:
        log.error("Queue not found")
        return

    events = queue["events"]
    if event_id:
        events = [e for e in events if e["usgs_id"] == event_id]

    ready = [
        e
        for e in events
        if not e.get("detector_run")
        and (
            e.get("status") == "rinex_ready"
            or (
                e.get("status") == "detector_failed"
                and e.get("rinex_downloaded")
            )
        )
    ]

    log.info(f"Events ready to run: {len(ready)}")

    for event in ready:
        try:
            kp = fetch_kp(event["quake_utc"])
            prediction = run_event(event, kp_override=kp)
            _rdir = Path(event.get("rinex_dir", f"rinex_live/{event['usgs_id']}"))
            _partial = sorted(p.name for p in _rdir.glob("*.partial"))
            if _partial:
                prediction["provisional"] = True
                prediction["provisional_note"] = (
                    f"built from CDDIS hourly files ({len(_partial)} file(s)); re-run as more data arrives")
                log.info(f"  PROVISIONAL: {len(_partial)} hourly-assembled file(s)")
            # A provisional re-run that newly detects a tsunami should alert again.
            if prediction.get("detected") and event.get("nrt_prev_detected") is False:
                event.pop("discord_alerted", None)
            event.pop("nrt_prev_detected", None)
            event["prediction"] = prediction
            event.setdefault("first_result_utc", prediction.get("run_utc"))
            event["detector_run"] = True
            event["detector_run_utc"] = datetime.now(timezone.utc).isoformat()
            event["status"] = "predicted"
            save_queue(queue)
            log.info(f"Updated queue: {event['usgs_id']} → predicted")
        except Exception as e:
            log.error(f"Detector failed for {event['usgs_id']}: {e}")
            import traceback; traceback.print_exc()
            if event.get("retroactive_pending"):
                try:
                    from retroactive_rinex import restore_prior_result

                    restore_prior_result(event, f"Retroactive detector failed: {e}")
                    event["detector_error"] = str(e)
                except Exception as restore_exc:
                    log.warning(
                        "Could not restore prior result for %s: %s",
                        event.get("usgs_id"),
                        restore_exc,
                    )
                    event["status"] = "detector_failed"
                    event["detector_error"] = str(e)
            else:
                event["status"] = "detector_failed"
                event["detector_error"] = str(e)
            save_queue(queue)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--event", help="Process specific USGS event ID")
    args = parser.parse_args()
    main(event_id=args.event)

