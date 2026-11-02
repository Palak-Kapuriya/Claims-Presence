import {test} from 'node:test';
import assert from 'node:assert/strict';
import {localApiBase} from './src/localApiBase.ts';
test('only fixed loopback API origins may receive demo credentials',()=>{
 assert.equal(localApiBase(undefined),'http://localhost:8000');
 assert.equal(localApiBase('http://127.0.0.1:8000'),'http://127.0.0.1:8000');
 for(const value of ['https://example.invalid','http://127.0.0.1:8000@evil.invalid','http://localhost:8000/path','http://localhost:8000?secret=token','http://0.0.0.0:8000','http://127.0.0.1:9000','http://localhost:8000/#fragment'])assert.throws(()=>localApiBase(value),/approved loopback/);
});
