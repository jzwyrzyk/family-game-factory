// A non-sensitive recovery marker spans play and the signed-out entry document.
const key='jems-family-exit-pending';
export const exitPath=value=>['/entry/end','/entry/logout'].includes(value)?value:null;
export function pendingExit(){try{return exitPath(localStorage.getItem(key));}catch{return null;}}
export function recordExit(path){if(exitPath(path))try{localStorage.setItem(key,path);}catch{}}
export async function confirmExit(path){
 if(!exitPath(path))throw Error('Choose a sign-out action.');
 const response=await fetch(path,{method:'POST',credentials:'same-origin',redirect:'error',cache:'no-store',headers:{'Content-Type':'application/json','X-Factory-Request':'1'},body:'{}',signal:AbortSignal.timeout(8000)});
 if(!response.ok||(await response.json()).ended!==true)throw Error('Online sign-out is unconfirmed. Reconnect and try again.');
 try{if(pendingExit()===path)localStorage.removeItem(key);}catch{}
}
