type Post = {authorized:boolean; id:string; attempt:number; platform:string; externalId:string;
  credential:Record<string,string>|null; caption:string; media:string; kind:string};
const serviceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const projectUrl = Deno.env.get("SUPABASE_URL")!;
class PublishError extends Error {}
async function request(url:string|URL, init:RequestInit={}, timeout=12000) {
  const response=await fetch(url,{...init,redirect:"error",signal:AbortSignal.timeout(timeout)});
  if(!response.ok) throw new PublishError("http_"+response.status);
  return response;
}
async function rpc(name:string,body:unknown) {
  const response=await request(projectUrl+"/rest/v1/rpc/"+name,{method:"POST",
    headers:{apikey:serviceKey,Authorization:"Bearer "+serviceKey,"Content-Type":"application/json"},body:JSON.stringify(body)});
  return response.json();
}
const pause=(ms:number)=>new Promise(resolve=>setTimeout(resolve,ms));
const bearer=(token:string)=>({Authorization:"Bearer "+token});
const json=(body:unknown)=>({"Content-Type":"application/json",body:JSON.stringify(body)});
function requireId(value:unknown):string {
  if(typeof value!=="string" || !value.trim()) throw new PublishError("missing_publication_id");
  return value;
}
async function mediaUrl(path:string) {
  const url=new URL(path);
  const repo="/hassan274-max/thetechnoz-social-media/";
  if(url.protocol!=="https:" || url.username || url.password || url.port ||
    !((url.hostname==="raw.githubusercontent.com" && url.pathname.startsWith(repo)) ||
      (url.hostname==="yqwwxblrfeglchhwvxfy.supabase.co" && url.pathname.startsWith("/storage/v1/object/public/publisher-media/")))) {
    throw new PublishError("unrecognized_media_location");
  }
  if(url.hostname==="raw.githubusercontent.com") return url.href;
  const object=url.pathname.slice("/storage/v1/object/public/".length);
  const response=await request(projectUrl+"/storage/v1/object/sign/"+object,{method:"POST",
    headers:{apikey:serviceKey,...bearer(serviceKey),"Content-Type":"application/json"},
    body:JSON.stringify({expiresIn:1800})});
  const {signedURL}=await response.json();
  if(typeof signedURL!=="string" || !signedURL.startsWith("/object/sign/publisher-media/"))
    throw new PublishError("invalid_storage_signature");
  return projectUrl+"/storage/v1"+signedURL;
}
async function publish(post:Post,onCommit:()=>void) {
  const {platform,externalId:id,kind,caption,credential}=post;
  if(!credential) throw new PublishError("missing_credential");
  let asset:string;
  try{
    asset=await mediaUrl(post.media);
    if(platform!=="linkedin" && platform!=="youtube") await request(asset,{method:"HEAD"});
  }catch{throw new PublishError("media_unavailable");}
  const token=credential.token;
  const graph=async (endpoint:string,params:Record<string,string>,method="GET",key=token)=>{
    const form=new URLSearchParams(params);
    const url="https://graph.facebook.com/v27.0/"+endpoint;
    const response=await request(method==="GET"?url+"?"+form:url,
      {method,headers:bearer(key),body:method==="POST"?form:undefined});
    return response.json();
  };
  if(platform==="facebook" && (kind==="image" || kind==="reel")) {
    const page=await graph(id,{fields:"id,access_token"});
    if(page.id!==id || !page.access_token) throw new PublishError("facebook_identity_mismatch");
    if(kind==="image"){
      onCommit();
      const out=await graph(id+"/photos",{url:asset,caption,published:"true"},"POST",page.access_token);
      return requireId(out.post_id??out.id);
    }
    const start=await graph(id+"/video_reels",{upload_phase:"start"},"POST",page.access_token);
    const video=requireId(start.video_id);
    if(!/^\d+$/.test(video)) throw new PublishError("invalid_video_id");
    const upload=await request("https://rupload.facebook.com/video-upload/v27.0/"+video,{method:"POST",
      headers:{Authorization:"OAuth "+page.access_token,file_url:asset},body:""},35000);
    if(!(await upload.json()).success) throw new PublishError("facebook_upload_failed");
    onCommit();
    const result=await graph(id+"/video_reels",{upload_phase:"finish",video_id:video,video_state:"PUBLISHED",
      description:caption,title:caption.split("\n")[0].slice(0,100)},"POST",page.access_token);
    if(!result.success) throw new PublishError("facebook_finish_unconfirmed");
    return video;
  }
  if(platform==="instagram" && (kind==="image" || kind==="reel")) {
    const values:Record<string,string>=kind==="reel"?{media_type:"REELS",video_url:asset,share_to_feed:"true"}:{image_url:asset};
    const container=requireId((await graph(id+"/media",{...values,caption},"POST")).id);
    if(!/^\d+$/.test(container)) throw new PublishError("invalid_container_id");
    for(let i=0;i<12;i++){
      const state=(await graph(container,{fields:"status_code"})).status_code;
      if(state==="FINISHED"){
        onCommit();
        return requireId((await graph(id+"/media_publish",{creation_id:container},"POST")).id);
      }
      if(state==="ERROR" || state==="EXPIRED") throw new PublishError("instagram_processing_failed");
      await pause(5000);
    }
    throw new PublishError("instagram_processing_timeout");
  }
  if(platform==="linkedin" && kind==="image"){
    const owner="urn:li:person:"+id;
    const bytes=await (await request(asset)).arrayBuffer();
    if(bytes.byteLength<10000) throw new PublishError("invalid_linkedin_media");
    const postTo=async (endpoint:string,body:unknown)=>{
      const data=json(body);
      return request("https://api.linkedin.com/rest/"+endpoint,{method:"POST",body:data.body,headers:{
        ...bearer(token),"Content-Type":data["Content-Type"],"Linkedin-Version":"202609","X-Restli-Protocol-Version":"2.0.0"}});
    };
    const {value}=await (await postTo("images?action=initializeUpload",{initializeUploadRequest:{owner}})).json();
    const upload=new URL(value.uploadUrl);
    if(upload.protocol!=="https:" || !(upload.hostname==="linkedin.com" || upload.hostname.endsWith(".linkedin.com")))
      throw new PublishError("invalid_linkedin_upload_url");
    await request(upload,{method:"PUT",headers:{...bearer(token),"Content-Type":"application/octet-stream"},body:bytes},30000);
    onCommit();
    const response=await postTo("posts",{author:owner,commentary:caption,visibility:"PUBLIC",distribution:{
      feedDistribution:"MAIN_FEED",targetEntities:[],thirdPartyDistributionChannels:[]},lifecycleState:"PUBLISHED",
      isReshareDisabledByAuthor:false,content:{media:{id:value.image}}});
    return requireId(response.headers.get("x-restli-id"));
  }
  if(platform==="youtube" && (kind==="short" || kind==="tutorial" || kind==="video")){
    const refreshed=await (await request("https://oauth2.googleapis.com/token",{method:"POST",
      body:new URLSearchParams({client_id:credential.client_id,client_secret:credential.client_secret,
        refresh_token:credential.refresh_token,grant_type:"refresh_token"})})).json();
    const auth=bearer(requireId(refreshed.access_token));
    const {items}=await (await request("https://www.googleapis.com/youtube/v3/channels?part=id&mine=true",{headers:auth})).json();
    if(items?.length!==1 || items[0].id!==id) throw new PublishError("youtube_channel_mismatch");
    const assetResponse=await request(asset);
    const bytes=await assetResponse.arrayBuffer();
    if(bytes.byteLength<10000 || bytes.byteLength>48*1024*1024) throw new PublishError("unsupported_video_size");
    const [title,...description]=caption.split("\n");
    const start=await request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",{
      method:"POST",headers:{...auth,"Content-Type":"application/json","X-Upload-Content-Type":"video/mp4",
      "X-Upload-Content-Length":String(bytes.byteLength)},body:JSON.stringify({snippet:{title:title.slice(0,100),
      description:description.join("\n").trim().slice(0,4900),categoryId:"28"},
      status:{privacyStatus:"public",selfDeclaredMadeForKids:false}})});
    const upload=new URL(start.headers.get("location")||"");
    if(upload.protocol!=="https:" || upload.hostname!=="www.googleapis.com") throw new PublishError("invalid_youtube_upload_url");
    onCommit();
    const video=requireId((await (await request(upload,{method:"PUT",headers:{...auth,"Content-Type":"video/mp4"},body:bytes},50000)).json()).id);
    const confirmed=await (await request("https://www.googleapis.com/youtube/v3/videos?"+new URLSearchParams({part:"snippet,status",id:video}),{headers:auth})).json();
    if(confirmed.items?.[0]?.snippet?.channelId!==id || confirmed.items?.[0]?.status?.privacyStatus!=="public")
      throw new PublishError("youtube_publication_unconfirmed");
    return video;
  }
  throw new PublishError("unsupported_platform_or_media");
}
Deno.serve(async req=>{
  if(req.method!=="POST") return new Response(null,{status:405});
  const key=req.headers.get("x-publisher-key");
  if(!key || key.length!==72) return new Response(null,{status:403});
  try{
    const post:Post=await rpc("publisher_worker_claim",{p_worker_key:key});
    if(!post.authorized) return new Response(null,{status:403});
    if(!post.id) return Response.json({status:"idle"});
    let committed=false, platformId=null, errorCode=null, outcome="published";
    try {platformId=await publish(post,()=>{committed=true;});}
    catch(error){
      outcome=committed?"uncertain":"safe_failure";
      errorCode=error instanceof PublishError?error.message:"request_failed";
    }
    const recorded=await rpc("publisher_worker_finish",{p_id:post.id,p_attempt:post.attempt,p_outcome:outcome,
      p_platform_id:platformId,p_error_code:errorCode});
    return Response.json({status:recorded?outcome:"recording_failed",id:post.id},{status:recorded?200:503});
  }catch{return Response.json({status:"database_unavailable"},{status:503});}
});