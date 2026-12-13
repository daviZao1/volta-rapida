/*
 * Leitor da telemetria GoPro (GPMF) que roda NO NAVEGADOR.
 * O vídeo nunca é enviado: lemos só a estrutura do MP4 e os pedaços de telemetria
 * (alguns KB por segundo) direto do arquivo no celular/PC. Mesma lógica de core/gopro.py.
 * reader = { size: número, read(offset, length) -> Promise<Uint8Array> }
 */
(function (root) {
  "use strict";
  const TYPES = { b: [1, "Int8"], B: [1, "Uint8"], d: [8, "Float64"], f: [4, "Float32"], j: [8, "BigInt64"],
    J: [8, "BigUint64"], l: [4, "Int32"], L: [4, "Uint32"], s: [2, "Int16"], S: [2, "Uint16"], q: [4, "Int32"], Q: [8, "BigInt64"] };

  class GoProError extends Error {}

  const fourcc = (u, o) => String.fromCharCode(u[o], u[o + 1], u[o + 2], u[o + 3]);
  const dv = (u) => new DataView(u.buffer, u.byteOffset, u.byteLength);

  // ---------- MP4 ----------
  async function topBoxes(reader) {
    const out = []; let pos = 0;
    while (pos + 8 <= reader.size) {
      const h = await reader.read(pos, 16); const v = dv(h);
      let size = v.getUint32(0), head = 8; const typ = fourcc(h, 4);
      if (size === 1) { size = Number(v.getBigUint64(8)); head = 16; } else if (size === 0) size = reader.size - pos;
      if (size < head) break;
      out.push({ typ, start: pos + head, end: pos + size }); pos += size;
    }
    return out;
  }
  function* boxes(u, start, end) {
    let pos = start; const v = dv(u);
    while (pos + 8 <= end) {
      let size = v.getUint32(pos), head = 8; const typ = fourcc(u, pos + 4);
      if (size === 1) { size = Number(v.getBigUint64(pos + 8)); head = 16; } else if (size === 0) size = end - pos;
      if (size < head) return;
      yield { typ, s: pos + head, e: pos + size }; pos += size;
    }
  }
  function find(u, s, e, path) {
    for (const b of boxes(u, s, e)) if (b.typ === path[0]) return path.length === 1 ? b : find(u, b.s, b.e, path.slice(1));
    return null;
  }
  function mdhdLike(u, b) { // -> [timescale, duration]
    const v = dv(u), ver = u[b.s];
    if (ver === 1) return [v.getUint32(b.s + 4 + 16), Number(v.getBigUint64(b.s + 4 + 20))];
    return [v.getUint32(b.s + 4 + 8), v.getUint32(b.s + 4 + 12)];
  }

  async function gpmdTrack(reader) {
    const top = await topBoxes(reader);
    const mb = top.find((b) => b.typ === "moov");
    if (!mb) throw new GoProError("Arquivo MP4 sem estrutura 'moov' (vídeo incompleto ou corrompido?).");
    const u = await reader.read(mb.start, mb.end - mb.start); const v = dv(u);
    let videoDur = 0; const mv = find(u, 0, u.length, ["mvhd"]);
    if (mv) { const [ts, d] = mdhdLike(u, mv); videoDur = ts ? d / ts : 0; }
    for (const t of boxes(u, 0, u.length)) {
      if (t.typ !== "trak") continue;
      const stsd = find(u, t.s, t.e, ["mdia", "minf", "stbl", "stsd"]);
      if (!stsd || fourcc(u, stsd.s + 12) !== "gpmd") continue;
      const [timescale] = mdhdLike(u, find(u, t.s, t.e, ["mdia", "mdhd"]));
      const stbl = find(u, t.s, t.e, ["mdia", "minf", "stbl"]);
      const sz = find(u, stbl.s, stbl.e, ["stsz"]);
      const fixed = v.getUint32(sz.s + 4), count = v.getUint32(sz.s + 8);
      const sizes = []; for (let i = 0; i < count; i++) sizes.push(fixed || v.getUint32(sz.s + 12 + 4 * i));
      let co = find(u, stbl.s, stbl.e, ["stco"]); const chunk = [];
      if (co) { const n = v.getUint32(co.s + 4); for (let i = 0; i < n; i++) chunk.push(v.getUint32(co.s + 8 + 4 * i)); }
      else { co = find(u, stbl.s, stbl.e, ["co64"]); const n = v.getUint32(co.s + 4);
             for (let i = 0; i < n; i++) chunk.push(Number(v.getBigUint64(co.s + 8 + 8 * i))); }
      const sc = find(u, stbl.s, stbl.e, ["stsc"]); const nsc = v.getUint32(sc.s + 4); const stsc = [];
      for (let i = 0; i < nsc; i++) stsc.push([v.getUint32(sc.s + 8 + 12 * i), v.getUint32(sc.s + 12 + 12 * i)]);
      const offsets = []; let k = 0;
      for (let i = 0; i < stsc.length; i++) {
        const [first, per] = stsc[i]; const last = i + 1 < stsc.length ? stsc[i + 1][0] - 1 : chunk.length;
        for (let c = first; c <= last; c++) { let off = chunk[c - 1];
          for (let j = 0; j < per && k < sizes.length; j++) { offsets.push(off); off += sizes[k]; k++; } }
      }
      const st = find(u, stbl.s, stbl.e, ["stts"]); const nst = v.getUint32(st.s + 4); let durs = [];
      for (let i = 0; i < nst; i++) { const c = v.getUint32(st.s + 8 + 8 * i), d = v.getUint32(st.s + 12 + 8 * i);
        for (let j = 0; j < c; j++) durs.push(d); }
      while (durs.length < sizes.length) durs.push(durs.length ? durs[durs.length - 1] : timescale);
      durs = durs.slice(0, sizes.length);
      return { timescale, offsets: offsets.slice(0, sizes.length), sizes, durs, videoDur };
    }
    throw new GoProError("SEM_TELEMETRIA");
  }

  // ---------- GPMF ----------
  function decode(typ, size, repeat, u, o, complexType) {
    const v = dv(u);
    if (typ === "c") { let s = ""; for (let i = 0; i < size * repeat; i++) { const c = u[o + i]; if (c) s += String.fromCharCode(c); } return s; }
    if (typ === "U") { let s = ""; for (let i = 0; i < 16; i++) s += String.fromCharCode(u[o + i]); return s; }
    let fmt;
    if (typ === "?") { if (!complexType) return null; fmt = complexType.split(""); }
    else { if (!TYPES[typ]) return null; const per = size / TYPES[typ][0]; fmt = Array(per).fill(typ); }
    const rows = [];
    for (let r = 0; r < repeat; r++) {
      let p = o + r * size; const row = [];
      for (const t of fmt) { const T = TYPES[t]; if (!T) return null;
        let val = v["get" + T[1]](p); if (typeof val === "bigint") val = Number(val);
        if (t === "q") val /= 65536; else if (t === "Q") val /= 4294967296;
        row.push(val); p += T[0]; }
      rows.push(row);
    }
    return rows;
  }
  function walk(u, start, end, out, sticky) {
    const v = dv(u); let pos = start;
    while (pos + 8 <= end) {
      const key = fourcc(u, pos), typ = u[pos + 4] ? String.fromCharCode(u[pos + 4]) : "\0";
      const size = u[pos + 5], repeat = v.getUint16(pos + 6), len = size * repeat;
      const ds = pos + 8, de = ds + len, nxt = ds + ((len + 3) & ~3);
      if (key === "\0\0\0\0") break;
      if (typ === "\0" || key === "DEVC" || key === "STRM") {
        walk(u, ds, Math.min(de, end), out, key === "STRM" ? Object.assign({}, sticky) : sticky);
      } else if (key === "GPS5" || key === "GPS9" || key === "ACCL" || key === "GYRO") {
        const vals = decode(typ, size, repeat, u, ds, sticky.TYPE);
        if (vals && vals.length) {
          let sc = sticky.SCAL || [[1]];
          sc = sc.length > 1 ? sc.map((r) => r[0]) : sc[0];
          const rows = vals.map((r) => r.map((x, i) => x / (sc.length === r.length ? sc[i] : sc[0] || 1)));
          (out[key] = out[key] || []).push({ data: rows, fix: sticky.GPSF, dop: sticky.GPSP });
        }
      } else {
        const vals = decode(typ, size, repeat, u, ds, sticky.TYPE);
        if (key === "TYPE" && typeof vals === "string") sticky.TYPE = vals;
        else if (key === "SCAL") sticky.SCAL = Array.isArray(vals) ? vals : [[1]];
        else if (key === "GPSF" || key === "GPSP") sticky[key] = Array.isArray(vals) && vals.length ? vals[0][0] : null;
        else if (key === "DVNM" && typeof vals === "string" && !out._device) out._device = vals;
        else if (key === "GPSU" && typeof vals === "string" && !out._gpsu) out._gpsu = vals;
      }
      pos = nxt;
    }
  }

  // ---------- arquivo -> telemetria ----------
  async function readOne(reader, onProgress) {
    const tr = await gpmdTrack(reader);
    const streams = { GPS5: [], GPS9: [], ACCL: [], GYRO: [] }; let device = "", gpsu = "", t = 0;
    for (let i = 0; i < tr.offsets.length; i++) {
      const u = await reader.read(tr.offsets[i], tr.sizes[i]); const out = {};
      try { walk(u, 0, u.length, out, {}); } catch (e) { /* pedaço corrompido: pula */ }
      device = device || out._device || ""; gpsu = gpsu || out._gpsu || "";
      const d = tr.durs[i] / tr.timescale;
      for (const k in streams) for (const b of out[k] || []) streams[k].push({ t0: t, dur: d, b });
      t += d;
      if (onProgress && i % 20 === 0) onProgress(i / tr.offsets.length);
    }
    return { streams, device, gpsu, videoDur: tr.videoDur || t };
  }

  function chapterKey(name) {
    const s = name.toUpperCase().replace(/\.[^.]+$/, "");
    if (s.length >= 8 && /^(GX|GH|GP|GL)\d+$/.test(s)) return s.slice(4) + "_" + s.slice(2, 4);
    return s;
  }

  // reduz IMU (~200 Hz) para médias em janelas de 1/rate s
  function binned(ts, cols, rate) {
    const out = { t: [], x: [], y: [], z: [] }; if (!ts.length) return out;
    const w = 1 / rate; let bin = Math.floor(ts[0] / w), sx = 0, sy = 0, sz = 0, n = 0;
    const flush = () => { if (n) { out.t.push(+((bin + 0.5) * w).toFixed(3)); out.x.push(+(sx / n).toFixed(4));
      out.y.push(+(sy / n).toFixed(4)); out.z.push(+(sz / n).toFixed(4)); } };
    for (let i = 0; i < ts.length; i++) {
      const b = Math.floor(ts[i] / w);
      if (b !== bin) { flush(); bin = b; sx = sy = sz = n = 0; }
      sx += cols[i][0]; sy += cols[i][1]; sz += cols[i][2]; n++;
    }
    flush(); return out;
  }

  /** files: [{name, reader}] (capítulos da mesma gravação). Retorna objeto JSON compacto. */
  async function readGoPro(files, onProgress, imuRate) {
    imuRate = imuRate || 50;
    files = files.slice().sort((a, b) => (chapterKey(a.name) < chapterKey(b.name) ? -1 : 1));
    const gps = { t: [], lat: [], lon: [], alt: [], spd: [], fix: [], dop: [] };
    const acc = { t: [], v: [] }, gyr = { t: [], v: [] };
    let t0 = 0, device = "", gpsu = "", kind = "";
    const starts = [];
    for (let f = 0; f < files.length; f++) {
      let one;
      starts.push(+t0.toFixed(3));
      try { one = await readOne(files[f].reader, (p) => onProgress && onProgress((f + p) / files.length)); }
      catch (e) { if (e instanceof GoProError) { e.file = files[f].name; } throw e; }
      device = device || one.device; gpsu = gpsu || one.gpsu;
      const k = one.streams.GPS9.length ? "GPS9" : (one.streams.GPS5.length ? "GPS5" : "");
      kind = kind || k;
      if (k) for (const { t0: s, dur, b } of one.streams[k]) {
        const n = b.data.length;
        b.data.forEach((r, i) => {
          gps.t.push(+(t0 + s + i * dur / n).toFixed(3)); gps.lat.push(r[0]); gps.lon.push(r[1]);
          gps.alt.push(+r[2].toFixed(1)); gps.spd.push(+r[3].toFixed(3));
          if (k === "GPS9") { gps.fix.push(r[8]); gps.dop.push(r[7]); }
          else { gps.fix.push(b.fix == null ? 3 : b.fix); gps.dop.push((b.dop || 0) / 100); }
        });
      }
      for (const [key, dst] of [["ACCL", acc], ["GYRO", gyr]]) for (const { t0: s, dur, b } of one.streams[key]) {
        const n = b.data.length; b.data.forEach((r, i) => { dst.t.push(t0 + s + i * dur / n); dst.v.push(r); });
      }
      t0 += one.videoDur;
    }
    if (onProgress) onProgress(1);
    return { device, gps_kind: kind, utc: gpsu, video_duration_s: t0, files: files.map((f) => f.name), file_starts: starts,
             gps, accl: binned(acc.t, acc.v, imuRate), gyro: binned(gyr.t, gyr.v, imuRate) };
  }

  const api = { readGoPro, GoProError, chapterKey };
  if (typeof module !== "undefined") module.exports = api; else root.GPMF = api;
})(this);
