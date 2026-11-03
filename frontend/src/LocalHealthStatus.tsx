import {useEffect, useState} from 'react';

type Status = 'checking' | 'healthy' | 'unavailable';

async function check(base: string, endpoint: '/health/live' | '/health/ready', signal: AbortSignal): Promise<Status> {
  try {
    const response = await fetch(`${base}${endpoint}`, {signal, cache: 'no-store'});
    return response.status === 200 ? 'healthy' : 'unavailable';
  } catch {
    return 'unavailable';
  }
}

/** Public, safe probe status only. No protected diagnostics or exception text. */
export function LocalHealthStatus({base}: {base: string}) {
  const [live, setLive] = useState<Status>('checking');
  const [ready, setReady] = useState<Status>('checking');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    // A slow readiness probe must not hold back an already completed live probe.
    void check(base, '/health/live', abort.signal).then(status => {
      if (!abort.signal.aborted) setLive(status);
    });
    void check(base, '/health/ready', abort.signal).then(status => {
      if (!abort.signal.aborted) setReady(status);
    });
    return () => abort.abort();
  }, [base, revision]);

  return <section aria-label="Local service status">
    <h2>Local service status</h2>
    <p>Process liveness: <strong>{live}</strong></p>
    <p>Service readiness: <strong>{ready}</strong></p>
    {ready === 'unavailable' && <p role="status">The service is not ready for all configured work. Policy evidence may be unavailable; no coverage conclusion can be drawn.</p>}
    <button type="button" onClick={() => {setLive('checking'); setReady('checking'); setRevision(n => n + 1);}}>Refresh service status</button>
  </section>;
}
