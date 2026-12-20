// Service-role RPC transport; no credentials in responses.
export async function rpc(env,name,args) {
 if(!["ohub_activate_license","ohub_settle_order","ohub_create_order","ohub_bind_invoice","ohub_claim_status","ohub_license_claim"].includes(name)) throw Error("invalid_rpc");
 const url=new URL(env.SUPABASE_URL.trim());
 if(url.protocol!=="https:"||!url.hostname.endsWith(".supabase.co")||url.username||url.password||url.port) throw Error("invalid_url");
 const key=env.SUPABASE_SECRET_KEY.trim();
 const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),10000);
 try {
  const r=await fetch(new URL("/rest/v1/rpc/"+name,url).href,{method:"POST",redirect:"manual",signal:controller.signal,headers:{apikey:key,"Content-Type":"application/json",Accept:"application/json"},body:JSON.stringify(args)});
  if(!r.ok) throw Error("rpc_failed");
  return await r.json();
 } finally {clearTimeout(timer);}
}
export async function sha256(value) {
 return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value))),b=>b.toString(16).padStart(2,"0")).join("");
}
export async function readSmallJson(request) {
 const reader=request.body?.getReader();if(!reader) throw Error("missing_body");
 const decoder=new TextDecoder("utf-8",{fatal:true});let size=0,body="";
 try {while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>4096)throw Error("too_large");body+=decoder.decode(value,{stream:true});}return JSON.parse(body+decoder.decode());}
 finally {await reader.cancel().catch(()=>{});}
}
export async function activate(env,input) {
 if(!input||typeof input.license!=="string"||!/^OHUB-[a-f0-9]{64}$/.test(input.license)||typeof input.device!=="string"||!/^[a-f0-9]{64}$/.test(input.device)||typeof input.version!=="string"||input.version.length>32) return {active:false};
 const result=await rpc(env,"ohub_activate_license",{p_hash:await sha256(input.license),p_device:input.device,p_version:input.version});
 if(result?.active!==true)return {active:false};
 if(!["pro_monthly","pro_annual","business_monthly","business_annual","lifetime"].includes(result.plan))throw Error("unexpected_plan");
 return {active:true,plan:result.plan,expires_at:result.expires_at};
}
