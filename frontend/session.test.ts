import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DemoSession} from './src/session.ts';
const identity={subject:'demo-reviewer-a',role:'reviewer',team:'team-a',permitted_claims:['SYN-001']};
const token=(exp:number)=>`header.${btoa(JSON.stringify({exp}))}.signature`;
const fetcher=(async()=>({ok:true,json:async()=>identity})) as unknown as typeof fetch;
test('actual session expires, removes bearer and identity, and notifies app cleanup subscribers',async()=>{
 let now=1000;let callback:()=>void=()=>{};let delay=0;let notifications=0;
 const schedule=((fn:()=>void,ms:number)=>{callback=fn;delay=ms;return 1;}) as unknown as typeof setTimeout;
 const session=new DemoSession(()=>now,schedule,(()=>{}) as typeof clearTimeout);
 session.subscribe(()=>{notifications++;});
 await session.login(token(3),'http://localhost',fetcher);
 assert.equal(session.identity?.subject,identity.subject);assert.match(session.headers().Authorization,/^Bearer /);assert.equal(delay,2000);
 now=3000;callback();assert.equal(session.identity,null);assert.deepEqual(session.headers(),{});assert.equal(session.expiry,0);assert.ok(notifications>=3);
});
test('logout clears session, rejects stale login completion and cancels timer',async()=>{
 let cancelled=0;const session=new DemoSession(()=>1000,(()=>1) as unknown as typeof setTimeout,(()=>{cancelled++;}) as typeof clearTimeout);
 await session.login(token(3),'local',fetcher);session.clear();assert.equal(cancelled,1);assert.deepEqual(session.headers(),{});
 let resolve:(value:Response)=>void=()=>{};
 const pending=session.login(token(3),'local',(()=>new Promise<Response>(r=>{resolve=r;})) as typeof fetch);
 session.clear();resolve({ok:true,json:async()=>identity} as Response);await pending;assert.equal(session.identity,null);
});
test('expired or denied tokens never establish session',async()=>{
 const session=new DemoSession(()=>3000);
 await assert.rejects(session.login(token(3),'local',fetcher),/expired/);
 await assert.rejects(session.login(token(10),'local',(async()=>({ok:false,status:401})) as typeof fetch),/401/);
 assert.equal(session.identity,null);assert.deepEqual(session.headers(),{});
});
test('external-store snapshot changes for clear and authenticated notifications',async()=>{
 const session=new DemoSession(()=>1000,(()=>1) as unknown as typeof setTimeout,(()=>{}) as typeof clearTimeout);
 const snapshots:number[]=[];session.subscribe(()=>snapshots.push(session.snapshot));
 await session.login(token(3),'local',fetcher);
 assert.deepEqual(snapshots,[1,2]);assert.equal(session.version,1);
 assert.equal(session.identity?.subject,'demo-reviewer-a');
 session.clear();assert.equal(session.snapshot,3);assert.equal(session.identity,null);
});
test('browser-style timers retain their required global receiver',async()=>{
 let scheduled=0,cancelled=0;
 const schedule=(function(this:unknown){assert.equal(this,globalThis);scheduled++;return 1;}) as unknown as typeof setTimeout;
 const cancel=(function(this:unknown){assert.equal(this,globalThis);cancelled++;}) as typeof clearTimeout;
 const session=new DemoSession(()=>1000,schedule,cancel);
 await session.login(token(3),'local',fetcher);assert.equal(scheduled,1);assert.equal(session.identity?.subject,identity.subject);
 session.clear();assert.equal(cancelled,1);assert.equal(session.identity,null);
});
test('failed timer setup never exposes a partially authenticated identity',async()=>{
 const session=new DemoSession(()=>1000,(()=>{throw Error('synthetic timer failure');}) as typeof setTimeout);
 await assert.rejects(session.login(token(3),'local',fetcher),/synthetic timer failure/);
 assert.equal(session.identity,null);assert.deepEqual(session.headers(),{});assert.equal(session.expiry,0);
});
