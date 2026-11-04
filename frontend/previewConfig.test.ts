import {test} from 'node:test';
import assert from 'node:assert/strict';
import {previewBase} from './src/previewConfig.ts';
const env={VITE_HOSTED_PREVIEW:'true',VITE_HOSTED_API_ORIGIN:'https://claims-api.a.run.app',VITE_API_BASE:'https://claims-api.a.run.app',VITE_HOSTED_FRONTEND_ORIGIN:'https://claims-preview.vercel.app'};
test('hosted API and frontend require exact HTTPS build allowlists',()=>{
 assert.equal(previewBase(env,'https://claims-preview.vercel.app'),env.VITE_API_BASE);
 for(const value of ['http://claims-api.a.run.app','https://claims-api.a.run.app.evil.invalid','https://evil.run.app/path','https://user@claims-api.a.run.app','https://claims-api.a.run.app:443','https://claims-api.a.run.app/'])assert.throws(()=>previewBase({...env,VITE_API_BASE:value,VITE_HOSTED_API_ORIGIN:value},env.VITE_HOSTED_FRONTEND_ORIGIN));
 assert.throws(()=>previewBase({...env,VITE_API_BASE:'https://different.a.run.app'},env.VITE_HOSTED_FRONTEND_ORIGIN));
 assert.throws(()=>previewBase(env,'https://unapproved.vercel.app'));
 assert.equal(previewBase({},'http://localhost:5173'),'http://localhost:8000');
 assert.throws(()=>previewBase({VITE_API_BASE:env.VITE_API_BASE},'http://localhost:5173'));
});
