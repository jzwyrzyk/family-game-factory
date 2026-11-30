/** The parent privacy-export owner calls this only after its existing approved
 * case gate. It never substitutes optional-copy consent for that authority. */
export async function collectArtworkPrivacyExport(request:(path:string,body:unknown)=>Promise<any>,profileIds:string[]){
  const result:{profiles:Record<string,Record<string,unknown[]>>;recovery:unknown[];restores:unknown[];metadata:unknown[];ledger:unknown[]}={profiles:{},recovery:[],restores:[],metadata:[],ledger:[]};
  let total=0;
  async function read(profile:string|null,kind:string,operation:string|null=null){
    const rows:{id:string;value:any}[]=[];let after='';
    do{const page=await request('/entry/export-artwork',{profile,kind,after,operation});
      if(!Array.isArray(page.rows)||page.next!==null&&typeof page.next!=='string'||page.next===after)throw Error('The artwork data copy is incomplete. Please try again.');
      total+=JSON.stringify(page.rows).length;if(total>768*1024*1024)throw Error('This family artwork copy needs a larger assisted export. No complete download was prepared.');rows.push(...page.rows);after=page.next;
    }while(after);return rows;
  }
  for(const profile of profileIds){const output:Record<string,unknown[]>={};result.profiles[profile]=output;
    for(const kind of ['snapshots','objects','operations','metadata','restore-safety'])output[kind]=await read(profile,kind);
    const operations=new Set<string>();for(const row of output.objects as {value:{operation?:string}}[])if(row.value.operation)operations.add(row.value.operation);for(const row of output.operations as {id:string}[])operations.add(row.id);
    output.chunks=[];for(const operation of operations)output.chunks.push({operation,records:await read(profile,'chunks',operation)});
  }
  result.recovery=await read(null,'recovery');result.restores=await read(null,'restores');result.metadata=await read(null,'family-metadata');result.ledger=await read(null,'ledger');return result;
}
