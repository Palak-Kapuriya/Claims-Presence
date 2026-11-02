// Prevent an operator typo from forwarding bearer credentials to a remote host.
export function localApiBase(value: string | undefined): string {
 const base=value??'http://localhost:8000';
 if(!['http://localhost:8000','http://127.0.0.1:8000'].includes(base))throw Error('The local demo requires an approved loopback API on port 8000.');
 return base;
}
