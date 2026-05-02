const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export default function HomePage() {
  return (
    <main>
      <div className="panel">
        <p className="meta">M0 / M1 bootstrap</p>
        <h1>agent-system</h1>
        <p>
          企画責任者が案件評価と候補チーム抽出に先に着手できるよう、
          最小構成の backend / frontend / infra を用意しています。
        </p>
        <ul className="list">
          <li>Backend health endpoint: {apiBaseUrl}/healthz</li>
          <li>Core tables: competitions, members, philosophy_rules, evaluations, audit_logs</li>
          <li>Next step: M2 以降の API と画面をこの骨格に追加</li>
        </ul>
      </div>
    </main>
  );
}

