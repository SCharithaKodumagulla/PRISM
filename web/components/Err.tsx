export function Err({ msg }: { msg: string }) {
  return (
    <div className="card" style={{ borderColor: "#f43f5e" }}>
      <b style={{ color: "#f43f5e" }}>API error.</b> Start the bridge:
      <pre style={{ marginTop: ".5rem", color: "#94a3b8" }}>
        ./venv/bin/uvicorn src.api.app:app --port 8001
      </pre>
      <small style={{ color: "#64748b" }}>{msg}</small>
    </div>
  );
}
