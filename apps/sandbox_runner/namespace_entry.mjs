// Dedicated Railway service entrypoint. It cannot select the legacy VM path.
import {NamespaceComputerBackend} from "./namespace_backend.mjs";
if(process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY==="1"){
  try{
    const test=new NamespaceComputerBackend({host:"0".repeat(32),coordination:{}});
    await test.init();
    console.log("DZ_NAMESPACE_SERVICE_QUALIFICATION_COMPLETE");
  }catch(error){
    console.error("DZ_NAMESPACE_SERVICE_QUALIFICATION_FAILED exit="+String(error?.exitCode??"unavailable"));
    process.exitCode=1;
  }
}else{
  if(process.env.DRAGONZPYDER_RUNNER_BACKEND!=="namespace"){
    console.error("Namespace service requires explicit namespace backend");
    process.exit(1);
  }
  await import("./server.mjs");
}
