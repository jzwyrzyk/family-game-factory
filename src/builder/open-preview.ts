import type {Preview} from './client';

export function openPreviewFrame(frame:HTMLIFrameElement,preview:Preview,channel:string,picturesConnected=false){
 if(preview.art&&!picturesConnected)throw Error('Open this game from its explorer’s saved idea in Studio to use its private pictures.');
 const url=new URL(preview.url);
 if(preview.grant===undefined){url.searchParams.set('channel',channel);frame.src=url.href;return;}
 if(!['/family-preview','/household-preview'].includes(url.pathname)||url.search||url.hash||typeof preview.grant!=='string'||preview.grant.length>3000)throw Error('UNSAFE_PREVIEW');
 // A sandboxed frame gets its browsing-context name at insertion. Naming an
 // already attached opaque context can direct the form into a new window.
 const parent=frame.parentElement,next=frame.nextSibling;
 if(!parent)throw Error('PREVIEW_FRAME_REQUIRED');
 frame.remove();frame.name='jems-'+channel;parent.insertBefore(frame,next);
 const form=document.createElement('form');form.method='post';form.action=url.href;form.target=frame.name;form.hidden=true;
 for(const [name,value] of Object.entries({channel,grant:preview.grant})){const field=document.createElement('input');field.type='hidden';field.name=name;field.value=value;form.append(field);}
 document.body.append(form);form.submit();form.remove();
}
