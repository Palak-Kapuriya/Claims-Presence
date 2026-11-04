import {test} from 'node:test';
import assert from 'node:assert/strict';
import {HostedSessionBridge} from './src/hostedSessionBridge.ts';
test('logout invalidates delayed Firebase token acquisition before login starts',async()=>{
 let calls=0;let resolve:(s:string)=>void=()=>{};
 const bridge=new HostedSessionBridge({clear(){},async login(){calls++;}});
 const pending=bridge.update({getIdToken:()=>new Promise(r=>{resolve=r;})},'https://approved.a.run.app');
 bridge.clear();resolve('synthetic-never-live');
 assert.equal(await pending,'stale');assert.equal(calls,0);
});
test('account switch ignores an old acquired token and accepts only the current identity',async()=>{
 const accepted:string[]=[];let resolve:(s:string)=>void=()=>{};
 const bridge=new HostedSessionBridge({clear(){},async login(token){accepted.push(token);}});
 const old=bridge.update({getIdToken:()=>new Promise(r=>{resolve=r;})},'approved');
 assert.equal(await bridge.update({getIdToken:async()=> 'new-synthetic'},'approved'),'active');
 resolve('old-synthetic');assert.equal(await old,'stale');assert.deepEqual(accepted,['new-synthetic']);
});
test('a newer callback invalidates outer failure-handler side effects',async()=>{
 const bridge=new HostedSessionBridge({clear(){},async login(){}});
 await bridge.update({getIdToken:async()=> 'old-synthetic'},'approved');
 const oldGeneration=bridge.version;
 await bridge.update({getIdToken:async()=> 'new-synthetic'},'approved');
 let signOutCalls=0;
 // Mirrors HostedLogin's outer catch guard, including the microtask gap.
 if(bridge.version===oldGeneration)signOutCalls++;
 assert.equal(signOutCalls,0);
});
