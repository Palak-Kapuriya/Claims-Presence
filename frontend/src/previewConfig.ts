import {localApiBase} from './localApiBase.ts';
export type PreviewEnv = {VITE_HOSTED_PREVIEW?:string;VITE_API_BASE?:string;VITE_HOSTED_API_ORIGIN?:string;VITE_HOSTED_FRONTEND_ORIGIN?:string};
export function approvedOrigin(value:string|undefined,suffix:string):string {
 if(!value)throw Error('Hosted preview configuration is incomplete.');
 const url=new URL(value);
 if(url.protocol!=='https:'||!url.hostname.endsWith(suffix)||url.username||url.password||url.port||url.search||url.hash||value!==url.origin)throw Error('Hosted preview requires an explicitly approved HTTPS origin.');
 return value;
}
export function previewBase(env:PreviewEnv,frontendOrigin:string):string {
 if(env.VITE_HOSTED_PREVIEW!=='true')return localApiBase(env.VITE_API_BASE);
 const api=approvedOrigin(env.VITE_HOSTED_API_ORIGIN,'.run.app');
 if(env.VITE_API_BASE!==api||frontendOrigin!==approvedOrigin(env.VITE_HOSTED_FRONTEND_ORIGIN,'.vercel.app'))throw Error('Hosted preview origin does not match its allowlist.');
 return api;
}
