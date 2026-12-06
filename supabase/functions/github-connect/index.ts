import { createRemoteJWKSet, jwtVerify } from "npm:jose@6.1.0";
const issuer = "https://token.actions.githubusercontent.com";
const audience = "https://yqwwxblrfeglchhwvxfy.supabase.co/functions/v1/github-connect";
const keys = createRemoteJWKSet(new URL(issuer + "/.well-known/jwks"));
const account = {facebook:"100499538904729",instagram:"17841458273487103",youtube:"UCIwmarXnoB7vvssN9OxEeDA"};
async function api(url:string, init?:RequestInit) {
  const res = await fetch(url,{...init,signal:AbortSignal.timeout(12000)});
  if (!res.ok) throw Error("upstream");
  return res.json();
}
Deno.serve(async (req) => {
  if(req.method!=="POST") return new Response(null,{status:405});
  try {
    const {payload:p} = await jwtVerify((req.headers.get("authorization")||"").replace(/^Bearer /,""),keys,{issuer,audience,algorithms:["RS256"],maxTokenAge:"5m"});
    if (p.repository_id!=="1473340824" || p.ref!=="refs/heads/main" || p.event_name!=="workflow_dispatch" ||
        p.workflow_ref!=="hassan274-max/thetechnoz-social-media/.github/workflows/supabase-connect.yml@refs/heads/main") throw Error("identity");
  } catch { return new Response(null,{status:403}); }
  const raw = await req.text();
  if(raw.length>32000) return new Response(null,{status:413});
  let input;
  try { input=JSON.parse(raw); } catch { return new Response(null,{status:400}); }
  const base=Deno.env.get("SUPABASE_URL"), key=Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  const save=async (platform:string,id:string,secret:object)=>{
    await api(base+"/rest/v1/rpc/publisher_store_credential",{method:"POST",headers:{apikey:key!,Authorization:"Bearer "+key,"Content-Type":"application/json"},
      body:JSON.stringify({p_platform:platform,p_external_id:id,p_display_name:platform==="linkedin"?"Personal LinkedIn":"TheTechnoz Solutions",p_secret:secret})});
    return true;
  };
  const checked = async (fn:()=>Promise<boolean>) => { try { return await fn(); } catch { return false; } };
  const meta=input.META_PAGE_ACCESS_TOKEN || Deno.env.get("META_PAGE_ACCESS_TOKEN");
  const graph = (id:string, fields:string) => api("https://graph.facebook.com/v27.0/"+id+"?"+new URLSearchParams({fields}),{headers:{Authorization:"Bearer "+meta}});
  let youtubeReason="vault_write_failed";
  const [facebook,instagram,linkedin,youtube] = await Promise.all([
    checked(async()=>!!meta && (await graph(account.facebook,"id")).id===account.facebook && await save("facebook",account.facebook,{token:meta})),
    checked(async()=>!!meta && (await graph(account.instagram,"id")).id===account.instagram && await save("instagram",account.instagram,{token:meta})),
    checked(async()=>{
      const token=input.LINKEDIN_ACCESS_TOKEN;
      if(!token) return false;
      const user=await api("https://api.linkedin.com/v2/userinfo",{headers:{Authorization:"Bearer "+token}});
      if(typeof user.sub!=="string" || !/^[a-zA-Z0-9_-]+$/.test(user.sub)) return false;
      return save("linkedin",user.sub,{token});
    }),
    checked(async()=>{
      youtubeReason="missing_or_invalid_json";
      const t=JSON.parse(input.YOUTUBE_TOKEN_JSON), c=JSON.parse(input.YOUTUBE_CLIENT_SECRET_JSON), v=c.installed??c.web;
      youtubeReason="credential_fields_mismatch";
      if(v.client_id!==t.client_id || !t.refresh_token || !v.client_secret) return false;
      const secret={client_id:v.client_id,client_secret:v.client_secret,refresh_token:t.refresh_token};
      youtubeReason="oauth_refresh_request_failed";
      const response=await fetch("https://oauth2.googleapis.com/token",{method:"POST",body:new URLSearchParams({...secret,grant_type:"refresh_token"}),signal:AbortSignal.timeout(12000)});
      const token=await response.json();
      if(!response.ok){
        youtubeReason=["invalid_grant","invalid_client","unauthorized_client"].includes(token.error)?token.error:"oauth_refresh_rejected";
        return false;
      }
      youtubeReason="channel_lookup_failed";
      const channels=await api("https://www.googleapis.com/youtube/v3/channels?part=id&mine=true",{headers:{Authorization:"Bearer "+token.access_token}});
      youtubeReason="channel_mismatch";
      if(channels.items?.length!==1 || channels.items[0].id!==account.youtube) return false;
      youtubeReason="vault_write_failed";
      return save("youtube",account.youtube,secret);
    })
  ]);
  return Response.json({facebook,instagram,linkedin,youtube,youtubeReason:youtube?undefined:youtubeReason},{headers:{"Cache-Control":"no-store"}});
});