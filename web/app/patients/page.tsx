"use client";
import { useEffect, useState } from "react";
import { get } from "@/lib/api";
import { Err } from "@/components/Err";

export default function Patients() {
  const [list, setList] = useState<any[]>([]);
  const [sel, setSel] = useState<any>(null);
  const [err, setErr] = useState("");
  useEffect(() => { get("/api/patients").then(setList).catch(e => setErr(String(e))); }, []);
  const open = (id: number) => get(`/api/patients/${id}`).then(setSel).catch(e => setErr(String(e)));
  if (err) return <Err msg={err} />;
  return (
    <div>
      <h1 style={{ fontSize: "1.6rem", fontWeight: 700, marginBottom: "1rem" }}>Patient View</h1>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1.3fr", gap: "1.25rem" }}>
        <div className="card">
          <table className="tbl"><thead><tr><th>#</th><th>Name</th><th>Dx</th></tr></thead>
            <tbody>{list.map(p => <tr key={p.patient_id} style={{ cursor: "pointer" }} onClick={() => open(p.patient_id)}>
              <td>{p.patient_id}</td><td>{p.first_name} {p.last_name}</td><td>{p.primary_diagnosis}</td></tr>)}</tbody></table>
        </div>
        <div className="card">
          {!sel ? <p style={{ color: "#64748b" }}>Select a patient.</p> : <>
            <h3>{sel.patient.first_name} {sel.patient.last_name} · {sel.patient.sex} · {sel.patient.age_group}</h3>
            <p style={{ color: "#94a3b8" }}>{sel.patient.primary_diagnosis}</p>
            <h4 style={{ marginTop: ".75rem", color: "#38bdf8" }}>Medications</h4>
            <ul>{sel.medications.map((m: any, i: number) => <li key={i}>{m.drug_name || m.generic_name} {m.dose}</li>)}</ul>
            <h4 style={{ marginTop: ".5rem", color: "#38bdf8" }}>Substances</h4>
            <ul>{sel.substances.map((s: any, i: number) => <li key={i}>{s.substance_name} {s.frequency ? `(${s.frequency})` : ""}</li>)}</ul>
          </>}
        </div>
      </div>
    </div>
  );
}
