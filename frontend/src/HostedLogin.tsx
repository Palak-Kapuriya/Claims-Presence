import {useState,useEffect,useRef} from 'react';
import {initializeApp} from '@firebase/app';
import {initializeAuth,inMemoryPersistence,signInWithEmailAndPassword,signOut,onIdTokenChanged} from '@firebase/auth';
import {demoSession} from './session';
import {HostedSessionBridge} from './hostedSessionBridge';
const env=(import.meta as ImportMeta&{env:Record<string,string|undefined>}).env;
let auth:ReturnType<typeof initializeAuth>|undefined;
function hostedAuth(){
 if(!env.VITE_FIREBASE_API_KEY||!env.VITE_FIREBASE_PROJECT_ID||!env.VITE_FIREBASE_APP_ID)throw Error('Hosted identity configuration is incomplete.');
 if(!auth)auth=initializeAuth(initializeApp({apiKey:env.VITE_FIREBASE_API_KEY,projectId:env.VITE_FIREBASE_PROJECT_ID,appId:env.VITE_FIREBASE_APP_ID}),{persistence:inMemoryPersistence});
 return auth;
}
export function HostedLogin({base}:{base:string}){
 const bridge=useRef(new HostedSessionBridge(demoSession));
 const [email,setEmail]=useState('');const [password,setPassword]=useState('');const [message,setMessage]=useState('Use an operator-provisioned preview account. Synthetic claims only.');const [busy,setBusy]=useState(false);
 useEffect(()=>{
  let active=true;
  try{
   const unsubscribe=onIdTokenChanged(hostedAuth(),user=>{
    const pending=bridge.current.update(user,base);const generation=bridge.current.version;
    void pending.then(result=>{
     if(active&&generation===bridge.current.version&&result==='active')setMessage('Authenticated preview identity.');
    }).catch(()=>{if(active&&generation===bridge.current.version){setMessage('Preview account is not authorized or identity is unavailable.');void signOut(hostedAuth());}});
   });
   return()=>{active=false;bridge.current.clear();unsubscribe();};
  }catch{setMessage('Hosted identity configuration is incomplete.');}
 },[base]);
 return <section aria-label="Hosted preview identity"><h2>Hosted preview session</h2>{demoSession.identity?<><p>User: {demoSession.identity.subject} · Role: {demoSession.identity.role}</p><button type="button" onClick={()=>{bridge.current.clear();void signOut(hostedAuth());setEmail('');setPassword('');setMessage('Logged out.');}}>Log out</button></>:<><label>Preview email<input type="email" autoComplete="username" value={email} onChange={e=>setEmail(e.target.value)}/></label><label>Preview password<input type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)}/></label><button type="button" disabled={busy} onClick={()=>{setBusy(true);const credential=password;setPassword('');void Promise.resolve().then(()=>signInWithEmailAndPassword(hostedAuth(),email,credential)).catch(()=>setMessage('Preview sign-in failed.')).finally(()=>setBusy(false));}}>Sign in to preview</button></>}<p role="status">{message}</p><p>Identity tokens stay in memory. Logout clears the browser session; the server registry controls access.</p></section>;
}
