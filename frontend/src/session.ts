// Memory only: tokens never enter browser storage or URLs.
export type DemoIdentity = {subject:string;role:string;team:string|null;permitted_claims:string[]};
export class DemoSession {
 private token = ''; private expires = 0; private generation = 0;
 private timer: ReturnType<typeof setTimeout> | undefined;
 private listeners = new Set<() => void>();
 identity: DemoIdentity | null = null;
 constructor(private now:()=>number = Date.now, private schedule:typeof setTimeout = setTimeout, private cancel:typeof clearTimeout = clearTimeout) {}
 subscribe(listener:()=>void){this.listeners.add(listener); return ()=>{this.listeners.delete(listener);};}
 private emit(){this.listeners.forEach(listener=>listener());}
 clear(){this.generation++;if(this.timer!==undefined)this.cancel(this.timer);this.timer=undefined;this.token='';this.expires=0;this.identity=null;this.emit();}
 headers():Record<string,string>{if(this.expires<=this.now()){if(this.token)this.clear();return {};}return this.token?{Authorization:`Bearer ${this.token}`}:{ };}
 get expiry(){return this.expires;}
 get version(){return this.generation;}
 async login(token:string,base:string,fetcher:typeof fetch=fetch){
  this.clear();const attempt=this.generation;
  // Decoding only schedules UI cleanup; the server independently verifies JWTs.
  const body=JSON.parse(atob(token.split('.')[1].replace(/-/g,'+').replace(/_/g,'/'))) as {exp:number};
  if(!Number.isFinite(body.exp)||body.exp*1000<=this.now())throw Error('Demo session expired. Issue a new local token.');
  const response=await fetcher(`${base}/api/v1/session`,{headers:{Authorization:`Bearer ${token}`}});
  if(!response.ok)throw Error(`Demo authentication failed (${response.status}).`);
  const identity=await response.json() as DemoIdentity;
  if(attempt!==this.generation)return;
  if(body.exp*1000<=this.now())throw Error('Demo session expired.');
  this.token=token;this.expires=body.exp*1000;this.identity=identity;
  this.timer=this.schedule(()=>this.clear(),this.expires-this.now());this.emit();
 }
}
export const demoSession=new DemoSession();
