import assert from 'node:assert/strict';
import {once} from 'node:events';
import {connect,createServer,type AddressInfo} from 'node:net';
import {test} from 'node:test';
import {syntheticHttpsTunnel} from './beta-https';

test('a reset after a refused CONNECT does not reach the origin or interrupt the next authorized connection',async()=>{
 let connections=0;
 const origin=createServer(socket=>{connections++;socket.on('data',data=>socket.end(data));});
 await new Promise<void>(ok=>origin.listen(0,'127.0.0.1',ok));
 const tunnel=await syntheticHttpsTunnel((origin.address() as AddressInfo).port,['family.example']);
 const port=Number(new URL(tunnel.proxy.server).port);
 async function open(host:string){
  const client=connect(port,'127.0.0.1');
  client.write(`CONNECT ${host}:443 HTTP/1.1\r\nHost: ${host}:443\r\n\r\n`);
  const [reply]=await once(client,'data') as [Buffer];
  return {client,reply:reply.toString()};
 }
 try{
  const denied=await open('other.example');
  assert.match(denied.reply,/^HTTP\/1\.1 403 /);
  assert.equal(connections,0);
  const reset=once(denied.client,'close');
  denied.client.resetAndDestroy();await reset;

  const allowed=await open('family.example');
  assert.match(allowed.reply,/^HTTP\/1\.1 200 /);
  const echo=once(allowed.client,'data');
  allowed.client.end('recovery');assert.equal(String((await echo)[0]),'recovery');
  assert.equal(connections,1);
 }finally{await tunnel.close();await new Promise<void>(ok=>origin.close(()=>ok()));}
});
