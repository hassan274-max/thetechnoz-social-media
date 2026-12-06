const repo = "https://raw.githubusercontent.com/hassan274-max/thetechnoz-social-media/main/";
const base = Deno.env.get("SUPABASE_URL")!;
const auth = {apikey:Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!,Authorization:"Bearer "+Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")};
const accountIds:Record<string,string> = {facebook:"100499538904729",instagram:"17841458273487103",linkedin:"",youtube:"UCIwmarXnoB7vvssN9OxEeDA"};
type Ledger = {status:string; id?:string; post_id?:string; at?:string; published_at?:string};
type Entry = {id:string; kind:string; caption:string; scheduled_at:string; path?:string; platform:string; result?:Ledger};
async function rpc(name:string, body:unknown) {
  const res=await fetch(base+"/rest/v1/rpc/"+name,{method:"POST",headers:{...auth,"Content-Type":"application/json"},
    body:JSON.stringify(body),signal:AbortSignal.timeout(10000)});
  if(!res.ok) throw Error("rpc_"+res.status);
  return res.text();
}
async function getSource(path:string) {
  const res=await fetch(repo+path,{redirect:"error",signal:AbortSignal.timeout(12000)});
  if(!res.ok) throw Error("source_"+res.status);
  return res.json();
}
const currentAssets = new Map<string,Promise<string|null>>();
async function archive(path:string) {
  if(!/^(?:assets\/)?[A-Za-z0-9_-]+\.(?:png|jpg|mp4)$/.test(path)) throw Error("invalid_asset_path");
  const mime=path.endsWith(".mp4")?"video/mp4":path.endsWith(".jpg")?"image/jpeg":"image/png";
  const media=await fetch(repo+path,{redirect:"error",signal:AbortSignal.timeout(15000)});
  if(media.status===404) return null;
  if(!media.ok) throw Error("asset_fetch_failed");
  const bytes=await media.arrayBuffer();
  if(bytes.byteLength<1024 || bytes.byteLength>48*1024*1024) throw Error("asset_size_invalid");
  const b=new Uint8Array(bytes);
  const valid=mime==="video/mp4"?new TextDecoder().decode(b.slice(4,8))==="ftyp":
    mime==="image/png"?b[0]===137 && b[1]===80 && b[2]===78 && b[3]===71:b[0]===255 && b[1]===216;
  if(!valid) throw Error("asset_type_invalid");
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),v=>v.toString(16).padStart(2,"0")).join("");
  const object="repository/"+hash+"/"+path.split("/").at(-1);
  const publicUrl=base+"/storage/v1/object/public/publisher-media/"+object;
  const existing=await fetch(publicUrl,{method:"HEAD",signal:AbortSignal.timeout(10000)});
  if(existing.ok) return publicUrl;
  const put=await fetch(base+"/storage/v1/object/publisher-media/"+object,{method:"POST",headers:{
    ...auth,"Content-Type":mime,"x-upsert":"true","Cache-Control":"max-age=31536000"},body:bytes,
    signal:AbortSignal.timeout(25000)});
  if(!put.ok) throw Error("archive_"+put.status);
  return publicUrl;
}
function instagramCaption(caption:string, category:string) {
  const text=caption.trim();
  const tagLine=text.match(/\n\s*((?:#[A-Za-z0-9_]+\s*)+)$/);
  const body=tagLine ? text.slice(0,tagLine.index).trimEnd() : text;
  const family=(category || caption.split("\n")[0]).toLowerCase();
  const amazon=/amazon|ecommerce/.test(family) ||
    (!/^(ai|llm|artificial intelligence)$/.test(family) && /amazon|ppc|product listing|tacos|seller central/i.test(body));
  const mention=amazon
    ? /\b(amazon ads|amazon advertising|seller central)\b/i.test(body) ? "@amazon" : ""
    : /\b(openai|chatgpt|gpt-[0-9]|sora)\b/i.test(body) ? "@openai" : "";
  if(!mention || body.toLowerCase().includes(mention)) return text;
  return body+"\n\nRelevant platform: "+mention+(tagLine ? "\n\n"+tagLine[1].trim() : "");
}
async function sync(item:Entry) {
  const {result,path}=item;
  const published=result?.status==="published" && !!(result.id??result.post_id) && !!(result.published_at??result.at);
  const shouldArchive=path && !result && Date.parse(item.scheduled_at)>=Date.now()-12*60*60*1000;
  let media=null;
  if(shouldArchive){
    if(!currentAssets.has(path)) currentAssets.set(path,archive(path));
    media=await currentAssets.get(path);
  }
  await rpc("publisher_sync_post",{p_platform:item.platform,p_external_id:accountIds[item.platform],p_source_key:item.id,
    p_caption:item.caption,p_media:media,p_kind:item.kind,p_scheduled_at:item.scheduled_at,
    p_published_at:published?result.published_at??result.at:null,p_platform_id:published?result.id??result.post_id:null,
    p_attempted:!!result&&!published});
  return !!media;
}
Deno.serve(async req=>{
  if(req.method!=="POST") return new Response(null,{status:405});
  const key=req.headers.get("x-publisher-key");
  if(!key || key.length!==72) return new Response(null,{status:403});
  try{
    if(await rpc("publisher_ingest_key_valid",{p_worker_key:key})!=="true") return new Response(null,{status:403});
    currentAssets.clear();
    const [meta,metaLog,linkedin,linkedinLog,youtube]=await Promise.all([
      "posts-queue.json","publishing-log.json","linkedin-advanced-queue.json","linkedin-direct-log.json",
      "youtube-publishing-log.json"].map(getSource));
    if(youtube.channel_id!==accountIds.youtube) throw Error("youtube_channel_mismatch");
    const entries:Entry[]=[];
    for(const post of meta.posts) {
      if(!["image","reel"].includes(post.kind)) continue;
      for(const platform of ["facebook","instagram"]) if(post.platforms.includes(platform))
        entries.push({...post,platform,caption:platform==='instagram'?instagramCaption(post.caption,post.topic_category):post.caption,result:metaLog.posts[post.id]?.[platform]});
    }
    for(const post of linkedin.posts) if(post.status==="approved" && post.kind==="image" && post.path)
      entries.push({...post,platform:"linkedin",caption:post.text,result:linkedinLog.posts[post.id]?.personal});
    for(const [id,result] of Object.entries<Ledger>(youtube.posts)) if(/^short-\d{4}-\d{2}-\d{2}$/.test(id))
      entries.push({id,kind:"short",caption:"",scheduled_at:id.slice(6)+"T13:00:00Z",platform:"youtube",result});
    let synced=0,archived=0,failed=0;
    for(let i=0;i<entries.length;i+=6){
      for(const result of await Promise.allSettled(entries.slice(i,i+6).map(sync))){
        if(result.status==="fulfilled"){synced++;if(result.value) archived++;}
        else failed++;
      }
    }
    return Response.json({synced,archived,failed},{status:failed?502:200});
  }catch{return Response.json({error:"sync_unavailable"},{status:503});}
});