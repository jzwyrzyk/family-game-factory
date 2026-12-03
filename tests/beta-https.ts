import {createServer} from 'node:http';
import {connect} from 'node:net';
import type {Duplex} from 'node:stream';
import type {AddressInfo} from 'node:net';

/** A loopback-only CONNECT tunnel keeps real browser origins/cookies for both engines.
 * Requests retain their original Host and Origin; no DNS or header rewriting occurs. */
export async function syntheticHttpsTunnel(targetPort:number,allowedHosts:string[]){
 const sockets=new Set<Duplex>();
 const server=createServer((_req,res)=>{res.writeHead(403);res.end();});
 function track(socket:Duplex,onError:()=>void){
  sockets.add(socket);socket.once('close',()=>sockets.delete(socket));socket.on('error',onError);
 }
 server.on('connect',(req,client,head)=>{
  // Node detaches a CONNECT socket from the HTTP server before this event.
  // Even a denied browser connection can reset after reading the 403.
  if(!allowedHosts.some(host=>req.url===host+':443')){
   track(client,()=>client.destroy());
   client.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n');
   return;
  }
  const upstream=connect(targetPort,'127.0.0.1'),disconnect=()=>{client.destroy();upstream.destroy();};
  track(client,disconnect);track(upstream,disconnect);
  upstream.on('connect',()=>{client.write('HTTP/1.1 200 Connection Established\r\n\r\n');if(head.length)upstream.write(head);client.pipe(upstream);upstream.pipe(client);});
 });
 await new Promise<void>(ok=>server.listen(0,'127.0.0.1',ok));
 return {proxy:{server:'http://127.0.0.1:'+(server.address() as AddressInfo).port},close:async()=>{
  const closed=new Promise<void>(ok=>server.close(()=>ok()));server.closeAllConnections();for(const socket of sockets)socket.destroy();await closed;
 }};
}
