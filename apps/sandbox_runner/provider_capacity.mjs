// Read-only quota and inventory discovery using the existing provider credential.
// Never expose provider credentials, sandbox IDs, raw GraphQL errors or plan payloads.
const URL="https://backboard.railway.com/graphql/v2";
const QUERY=`query Capacity($project:String!,$environment:String!,$after:String) {
  project(id:$project) { subscriptionType subscriptionPlanLimit }
  sandboxes(environmentId:$environment,active:true,first:100,after:$after) {
    edges { node { id status } } pageInfo { hasNextPage endCursor }
  }
}`;
const unknown=()=>({state:"unknown",provider:"railway",limit:null,allocated:null,observed_at:null});
export function createProviderCapacity({projectId,environmentId,token,fetchImpl=fetch,now=Date.now,cacheMs=5000}={}) {
  let cached=null,inflight=null,lastLimit=null;
  async function discover() {
    if(!projectId||!environmentId||!token)return unknown();
    let after=null,limit=null,plan=null;
    const seen=new Set(),cursors=new Set();
    try{
      for(let page=0;page<10;page++){
        const response=await fetchImpl(URL,{method:"POST",headers:{"Project-Access-Token":token,"Content-Type":"application/json"},
          body:JSON.stringify({query:QUERY,variables:{project:projectId,environment:environmentId,after}}),
          signal:AbortSignal.timeout(4500),redirect:"error"});
        if(!response.ok)throw Error("provider response unavailable");
        const body=await response.json();
        if(body.errors?.length)throw Error("provider query rejected");
        const project=body.data?.project;
        const nextLimit=project?.subscriptionPlanLimit?.sandboxes?.maxRunningPerEnvironment;
        if(!Number.isSafeInteger(nextLimit)||nextLimit<1||nextLimit>1000000)throw Error("invalid provider quota");
        if(limit!==null&&limit!==nextLimit)throw Error("quota changed during inventory");
        limit=nextLimit;lastLimit=limit;
        plan=typeof project.subscriptionType==="string"&&/^[a-zA-Z_-]{1,30}$/.test(project.subscriptionType)?project.subscriptionType:null;
        const inventory=body.data?.sandboxes;
        if(!Array.isArray(inventory?.edges)||inventory.edges.length>100||typeof inventory?.pageInfo?.hasNextPage!=="boolean")throw Error("invalid provider inventory");
        for(const edge of inventory.edges){
          const id=edge?.node?.id;
          if(typeof id!=="string"||!id||seen.has(id))throw Error("inconsistent provider inventory");
          seen.add(id);
        }
        if(!inventory.pageInfo.hasNextPage)return {state:"verified",provider:"railway",limit,allocated:seen.size,plan,observed_at:new Date(now()).toISOString()};
        after=inventory.pageInfo.endCursor;
        if(typeof after!=="string"||!after||cursors.has(after))throw Error("invalid pagination");
        cursors.add(after);
      }
      throw Error("inventory truncated");
    }catch{
      return {...unknown(),limit:lastLimit,state:lastLimit===null?"unknown":"quota_only"};
    }
  }
  return async function capacity(){
    if(cached&&now()-cached.at<cacheMs)return cached.value;
    if(!inflight)inflight=discover().then(value=>{cached={at:now(),value};return value;}).finally(()=>{inflight=null;});
    return inflight;
  };
}
