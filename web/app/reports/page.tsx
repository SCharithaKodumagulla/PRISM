"use client";
import { useEffect, useState } from "react";
import { get, post, sevColor } from "@/lib/api";
import { Err } from "@/components/Err";

export default function Reports() {
  const [patients, setPatients] = useState<any[]>([]);
  const [pid, setPid] = useState(14);
  const [rep, setRep] = useState<any>(null);
  const [err, setErr] = useState("");
  useEffect(() => { get("/api/patients").then(setPatients).catch(e => setErr(String(e))); }, []);
  // run the cascade (persists) then fetch the assembled patient view as the report basis
  const gen = async () => {
    try { await post(`/api/patients/${pid}/check`); setRep(await post(`/api/patients/${pid}/check`)); }
    catch (e) { setErr(String(e)); }
  };
  if (err) return <Err msg={err} />;
  return (
    <div>
      <h1 style={{ fontSize: "1.6rem", fontWeight: 700, marginBottom: "1rem" }}>Clinical Report</h1>
      <div style={{ display: "flex", gap: ".75rem", marginBottom: "1rem" }}>
        <select value={pid} onChange={e => setPid(+e.target.value)}
          style={{ background: "#111a2e", border: "1px solid #1e2a44", color: "#e2e8f0", padding: ".5rem", borderRadius: 8 }}>
          {patients.map(p => <option key={p.patient_id} value={p.patient_id}>#{p.patient_id} {p.first_name} {p.last_name}</option>)}
        </select>
        <button onClick={gen} style={{ background: "#38bdf8", color: "#06121f", fontWeight: 700, padding: ".5rem 1rem", borderRadius: 8 }}>Generate report</button>
      </div>
      {rep && <div className="card">
        <h2 style={{ color: sevColor(rep.highest_severity) }}>Overall risk: {rep.highest_severity}</h2>
        <p>{rep.n_interactions} interactions across drug-drug, substance-drug, substance-substance checks.</p>
        <h3 style={{ marginTop: ".75rem" }}>Compound alerts</h3>
        <ul>{rep.compound_risk_alerts.map((a: any, i: number) => <li key={i}><b>{a.pattern_name}</b> ({a.alert_level}) — {a.alert_text}</li>)}</ul>
        <h3 style={{ marginTop: ".5rem" }}>Recommended screenings</h3>
        <p>{[...new Set(rep.screening_queue.map((s: any) => s.screening_type))].join(", ") || "none"}</p>
        <p style={{ marginTop: "1rem", color: "#64748b", fontSize: ".8rem" }}>
          Evidence summary for clinician review; not medical advice.</p>
      </div>}
    </div>
  );
}
