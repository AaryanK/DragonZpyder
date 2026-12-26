import asyncio
import base64
import os
from pathlib import Path
from uuid import UUID, uuid4

import asyncpg
import pytest
from fastapi import HTTPException
from agent_platform import artifacts


def test_binary_storage_encryption_and_owner_isolation(monkeypatch):
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN required")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64",base64.b64encode(os.urandom(32)).decode())
    async def exercise():
        db=await asyncpg.connect(dsn)
        owner="artifacts-test-"+str(uuid4())
        stranger=owner+"-other"
        data=b"\x00\xff Arbitrary binary attachment"
        try:
            sql=Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261125_shared_artifacts.sql"
            await db.execute(sql.read_text())
            info=await artifacts.put(db,owner=owner,name="example.bin",mime="application/octet-stream",data=data)
            file_id=UUID(info["id"])
            row=await db.fetchrow("SELECT ciphertext,nonce FROM dz_agent_artifacts WHERE owner_id=$1 AND id=$2",owner,file_id)
            assert data not in bytes(row["ciphertext"])
            assert len(row["nonce"])==12
            received,raw=await artifacts.get(db,owner=owner,file_id=file_id)
            assert raw==data and received==info
            with pytest.raises(HTTPException) as exc:
                await artifacts.get(db,owner=stranger,file_id=file_id)
            assert exc.value.status_code==404
            with pytest.raises(HTTPException) as exc:
                await artifacts.describe(db,owner=stranger,ids=[file_id])
            assert exc.value.status_code==404
            await db.execute("UPDATE dz_agent_artifacts SET filename='tampered.bin' WHERE owner_id=$1 AND id=$2",owner,file_id)
            with pytest.raises(HTTPException) as exc:
                await artifacts.get(db,owner=owner,file_id=file_id)
            assert exc.value.status_code==503
        finally:
            await db.execute("DELETE FROM dz_agent_artifacts WHERE owner_id=$1",owner)
            await db.close()
    asyncio.run(exercise())


def test_vm_artifact_roundtrip_real_postgres_and_authenticated_download(monkeypatch):
    from contextlib import asynccontextmanager
    import hashlib
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_run import ComputerRun,ComputerRunGrant
    from agent_platform.computer_artifacts import ComputerArtifacts
    from agent_platform import artifact_http
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN required")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64",base64.b64encode(os.urandom(32)).decode())
    owner="artifact-"+uuid4().hex
    run_id=uuid4()
    class VM:
        def __init__(self):
            self.files={}
            self.calls=[]
        async def create(self,**kw):
            return {"id":"vm-test-123"}
        async def execute_authorized(self,*,sandbox_id,scope,tool_id,args):
            self.calls.append(tool_id)
            assert scope.principal_id==owner
            path=args["path"]
            if tool_id=="artifact.import":
                self.files[path]=base64.b64decode(args["content_base64"],validate=True)
            data=self.files[path]
            return {"ok":True,"path":path,"size_bytes":len(data),
                    "sha256":hashlib.sha256(data).hexdigest(),
                    "content_base64":base64.b64encode(data).decode()}
        async def destroy_authorized(self,*a,**kw):
            return {"destroyed":True}
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn)
        try:
            yield db
        finally:
            await db.close()
    async def exercise():
        vm=VM()
        run=ComputerRun(vm,ComputerRunGrant(ComputerScope("personal",owner,"task-test-123")))
        try:
            async with db_factory() as db:
                sql=Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261125_shared_artifacts.sql"
                await db.execute(sql.read_text())
                inp=await artifacts.put(db,owner=owner,name="input.bin",mime="application/octet-stream",data=b"\x00\xffinput")
            fid=UUID(inp["id"])
            binding=ComputerArtifacts(run=run,db_factory=db_factory,owner=owner,run_id=run_id,allowed_ids=[fid])
            with pytest.raises(ValueError):
                ComputerArtifacts(run=run,db_factory=db_factory,owner="other",run_id=run_id,allowed_ids=[fid])
            with pytest.raises(PermissionError):
                await binding.import_selected(uuid4(),"input.bin")
            assert vm.calls==[]
            imported=await binding.import_selected(fid,"input.bin")
            assert imported["sha256"]==inp["sha256"]
            assert vm.files["input.bin"]==b"\x00\xffinput"
            # Simulated VM operation only; bytes persist in actual PostgreSQL.
            vm.files["result.txt"]=b"verified output\n"
            first=await binding.publish("result.txt","result.txt","text/plain")
            second=await binding.publish("result.txt","result.txt","text/plain")
            assert first==second
            async with db_factory() as db:
                assert await db.fetchval("SELECT count(*) FROM dz_agent_artifacts WHERE owner_id=$1 AND run_id=$2",owner,run_id)==1
            async def auth(request,*,changing):
                return owner
            monkeypatch.setattr(artifact_http,"_owner",auth)
            monkeypatch.setattr(artifact_http,"_conversation_db",db_factory)
            resp=await artifact_http.download(UUID(first["id"]),None)
            assert resp.body==b"verified output\n"
            assert resp.headers["content-disposition"].startswith("attachment;")
            async def stranger(request,*,changing):
                return owner+"-other"
            monkeypatch.setattr(artifact_http,"_owner",stranger)
            with pytest.raises(HTTPException) as denied:
                await artifact_http.download(UUID(first["id"]),None)
            assert denied.value.status_code==404
            # Changed file produces a new immutable version.
            vm.files["result.txt"]=b"updated output\n"
            third=await binding.publish("result.txt","result.txt","text/plain")
            assert third["id"]!=first["id"]
            async with db_factory() as db:
                _,old=await artifacts.get(db,owner=owner,file_id=UUID(first["id"]))
                assert old==b"verified output\n"
        finally:
            await run.close()
            async with db_factory() as db:
                await db.execute("DELETE FROM dz_agent_artifacts WHERE owner_id=$1",owner)
    asyncio.run(exercise())


def test_object_backed_artifacts_atomic_publication_and_owner_isolation(monkeypatch):
    import hashlib
    from agent_platform import artifact_object_store
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN required")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64",base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_STORAGE_BACKEND","s3")
    class ObjectStore:
        def __init__(self):
            self.objects={}
            self.puts=0
            self.reads=0
            self.deletes=0
            self.fail_after_put=False
            self.fail_delete=False
        async def put_new(self,key,data):
            self.puts+=1
            assert key not in self.objects
            self.objects[key]=data
            if self.fail_after_put:
                raise TimeoutError("uncertain upload")
        async def read(self,key,expected_size):
            self.reads+=1
            data=self.objects[key]
            assert len(data)==expected_size
            return data
        async def delete(self,key):
            self.deletes+=1
            if self.fail_delete:
                raise TimeoutError("uncertain delete")
            self.objects.pop(key,None)
    store=ObjectStore()
    monkeypatch.setattr(artifact_object_store,"configured_store",lambda:store)
    async def exercise():
        db=await asyncpg.connect(dsn)
        owner="object-artifacts-"+uuid4().hex
        file_id,run_id=uuid4(),uuid4()
        raw=b"private verified artifact bytes"
        try:
            sql=Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261125_shared_artifacts.sql"
            await db.execute(sql.read_text())
            params=dict(owner=owner,name="report.txt",mime="text/plain",data=raw,
                        direction="generated",run_id=run_id,artifact_id=file_id)
            store.fail_after_put=True
            with pytest.raises(HTTPException) as error:
                await artifacts.put(db,**params)
            assert error.value.status_code==503
            row=await db.fetchrow("SELECT * FROM dz_agent_artifacts WHERE owner_id=$1 AND id=$2",owner,file_id)
            assert row["storage_state"]=="pending" and row["ciphertext"] is None
            assert row["object_key"]==artifact_object_store.object_key(owner,file_id)
            assert raw not in store.objects[row["object_key"]]
            with pytest.raises(HTTPException) as e:
                await artifacts.get(db,owner=owner,file_id=file_id)
            assert e.value.status_code==404
            store.fail_after_put=False
            info=await artifacts.put(db,**params)
            assert store.puts==1 # reconcile existing bytes, do not reissue
            assert info["sha256"]==hashlib.sha256(raw).hexdigest()
            assert (await artifacts.get(db,owner=owner,file_id=file_id))[1]==raw
            reads=store.reads
            with pytest.raises(HTTPException) as e:
                await artifacts.get(db,owner=owner+"-stranger",file_id=file_id)
            assert e.value.status_code==404 and store.reads==reads
            with pytest.raises(HTTPException) as e:
                await artifacts.put(db,**dict(params,data=b"different"))
            assert e.value.status_code==409
            key=row["object_key"]
            original=store.objects[key]
            store.objects[key]=bytes([original[0]^1])+original[1:]
            with pytest.raises(HTTPException) as e:
                await artifacts.get(db,owner=owner,file_id=file_id)
            assert e.value.status_code==503
            store.objects[key]=original
            store.fail_delete=True
            with pytest.raises(HTTPException):
                await artifacts.delete(db,owner=owner,file_id=file_id)
            with pytest.raises(HTTPException) as e:
                await artifacts.get(db,owner=owner,file_id=file_id)
            assert e.value.status_code==404
            store.fail_delete=False
            await artifacts.delete(db,owner=owner,file_id=file_id)
            assert key not in store.objects
            assert await db.fetchval("SELECT storage_state FROM dz_agent_artifacts WHERE owner_id=$1 AND id=$2",owner,file_id)=="deleted"
            with pytest.raises(HTTPException) as e:
                await artifacts.put(db,**params)
            assert e.value.status_code==409 and store.puts==1
        finally:
            await db.execute("DELETE FROM dz_agent_artifacts WHERE owner_id=$1",owner)
            await db.close()
    asyncio.run(exercise())


def test_computer_admission_enforces_atomic_quota_and_revocation(monkeypatch):
    from contextlib import asynccontextmanager
    from agent_platform.computer_admission import admitted_run,ComputerAdmissionPolicy
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN required")
    owner="computer-"+uuid4().hex
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn)
        try:
            yield db
        finally:
            await db.close()
    class VM:
        def __init__(self,uncertain=False):
            self.calls=[]
            self.uncertain=uncertain
        async def create(self,**kw):
            self.calls.append("create")
            return {"id":"sandbox-"+uuid4().hex}
        async def execute_authorized(self,**kw):
            self.calls.append("execute")
            return {"ok":True}
        async def destroy_authorized(self,*a,**kw):
            self.calls.append("destroy")
            if self.uncertain:
                raise TimeoutError()
            return {"destroyed":True}
    policy=ComputerAdmissionPolicy("0.01","0.02","0.03",owner_active=1,global_active=3)
    async def exercise():
        allowed=True
        async def authorize():
            if not allowed:
                raise PermissionError("revoked")
        async with db_factory() as db:
            sql=Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261126_computer_admission.sql"
            await db.execute(sql.read_text())
        vm1,vm2=VM(),VM()
        runid1,runid2=uuid4(),uuid4()
        first=admitted_run(db_factory=db_factory,owner=owner,run_id=runid1,
                          policy=policy,transport=vm1,authorize=authorize)
        second=admitted_run(db_factory=db_factory,owner=owner,run_id=runid2,
                           policy=policy,transport=vm2,authorize=authorize)
        try:
            a,b=await asyncio.gather(first.execute("files.list",{}),second.execute("files.list",{}),
                                     return_exceptions=True)
            assert sum(isinstance(x,dict) for x in (a,b))==1
            assert sum(isinstance(x,PermissionError) for x in (a,b))==1
            winning,vm,winning_id=(first,vm1,runid1) if isinstance(a,dict) else (second,vm2,runid2)
            assert vm.calls==["create","execute"]
            allowed=False
            with pytest.raises(PermissionError):
                await winning.execute("files.list",{})
            assert vm.calls==["create","execute"]
            assert await winning.close()
            async with db_factory() as db:
                assert await db.fetchval("SELECT state FROM dz_computer_allocations WHERE run_id=$1",winning_id)=="destroyed"
            allowed=True
            replay=admitted_run(db_factory=db_factory,owner=owner,run_id=winning_id,
                               policy=policy,transport=VM(),authorize=authorize)
            with pytest.raises(PermissionError):
                await replay.execute("files.list",{})
            lost_vm=VM(uncertain=True)
            lost_id=uuid4()
            lost=admitted_run(db_factory=db_factory,owner=owner,run_id=lost_id,
                             policy=policy,transport=lost_vm,authorize=authorize)
            await lost.execute("files.list",{})
            assert not await lost.close()
            async with db_factory() as db:
                assert await db.fetchval("SELECT state FROM dz_computer_allocations WHERE run_id=$1",lost_id)=="uncertain"
            denied_vm=VM()
            denied=admitted_run(db_factory=db_factory,owner=owner,run_id=uuid4(),
                               policy=policy,transport=denied_vm,authorize=authorize)
            with pytest.raises(PermissionError):
                await denied.execute("files.list",{})
            assert denied_vm.calls==[]
        finally:
            await first.close()
            await second.close()
            async with db_factory() as db:
                await db.execute("DELETE FROM dz_computer_allocations WHERE owner_id=$1",owner)
    asyncio.run(exercise())


def test_production_compute_releases_destroyed_reservations_but_counts_uncertain():
    from contextlib import asynccontextmanager
    from agent_platform.computer_admission import ComputerAdmissionPolicy,ComputerAdmission
    from agent_platform.computer import ComputerScope
    from decimal import Decimal
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN required")
    owner="outstanding-"+uuid4().hex
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn)
        try:yield db
        finally:await db.close()
    async def exercise():
        async with db_factory() as db:
            await db.execute((Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261126_computer_admission.sql").read_text())
            for state in ("destroyed","destroyed","uncertain"):
                rid=uuid4()
                await db.execute("""INSERT INTO dz_computer_allocations
                    (run_id,owner_id,client_session_id,held_usd,state)
                    VALUES($1,$2,$3,0.10,$4)""",rid,owner,str(rid),state)
        def admission(policy):
            rid=uuid4()
            return ComputerAdmission(db_factory,scope=ComputerScope("personal",owner,str(rid)),run_id=rid,policy=policy)
        try:
            staging=ComputerAdmissionPolicy("0.10","0.20","0.30",owner_active=4,global_active=8)
            with pytest.raises(PermissionError):
                await admission(staging).reserve()
            production=ComputerAdmissionPolicy("0.10","0.20","0.30",owner_active=4,global_active=8,outstanding_only=True)
            first=admission(production)
            await first.reserve()
            with pytest.raises(PermissionError):
                await admission(production).reserve()
            await first.finish(attempted=True,confirmed=True,sandbox_id="verified-vm")
            await admission(production).reserve()
            async with db_factory() as db:
                assert await db.fetchval("SELECT sum(held_usd) FROM dz_computer_allocations WHERE owner_id=$1",owner)==Decimal("0.50")
        finally:
            async with db_factory() as db:
                await db.execute("DELETE FROM dz_computer_allocations WHERE owner_id=$1",owner)
    asyncio.run(exercise())


def test_computer_reconciliation_claims_stale_global_rows_and_preserves_unknown():
    """Real PostgreSQL claim concurrency; provider destruction is simulated."""
    from contextlib import asynccontextmanager
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_admission import ComputerAdmission, ComputerAdmissionPolicy
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN required")
    schema="dz_cleanup_"+uuid4().hex

    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn,server_settings={"search_path":schema})
        try:
            yield db
        finally:
            await db.close()

    class VM:
        def __init__(self):
            self.calls=[]
            self.inventories=[]
        async def destroy_authorized(self, sandbox_id, *, scope):
            self.calls.append((sandbox_id,scope.principal_id,scope.client_session_id))
            await asyncio.sleep(0.01)
            return {"destroyed":sandbox_id!="unconfirmed-vm"}
        async def find_allocation(self, *, scope):
            self.inventories.append(scope.client_session_id)
            if scope.client_session_id==str(unknown_local):
                return {"matches":[{"id":"recovered-vm"}],"inventory_truncated":False}
            return {"matches":[],"inventory_truncated":False}

    stale,unconfirmed,fresh,unknown_local,unknown_foreign=[uuid4() for _ in range(5)]
    policy=ComputerAdmissionPolicy("0.10","0.40","0.80",owner_active=4,global_active=8)
    def admission(owner):
        rid=uuid4()
        return ComputerAdmission(db_factory,scope=ComputerScope("personal",owner,str(rid)),
                                 run_id=rid,policy=policy)

    async def exercise():
        admin=await asyncpg.connect(dsn)
        try:
            await admin.execute(f'CREATE SCHEMA "{schema}"')
            async with db_factory() as db:
                await db.execute((Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261126_computer_admission.sql").read_text())
                for rid,owner,state,vm,age in (
                    (stale,"other-owner","active","old-vm",60),
                    (unconfirmed,"another-owner","uncertain","unconfirmed-vm",50),
                    (fresh,"other-owner","active","fresh-vm",1),
                    (unknown_local,"current-owner","reserved",None,45),
                    (unknown_foreign,"other-owner","reserved",None,40),
                ):
                    await db.execute("""INSERT INTO dz_computer_allocations
                        (run_id,owner_id,client_session_id,held_usd,state,sandbox_id,created_at,updated_at)
                        VALUES($1,$2,$3,0.10,$4,$5,now()-make_interval(mins=>$6),now()-make_interval(mins=>$6))""",
                        rid,owner,str(rid),state,vm,age)
            transport=VM()
            await asyncio.gather(admission("current-owner").reconcile_global_stale(transport),
                                 admission("third-owner").reconcile_global_stale(transport))
            assert sorted(transport.calls)==sorted([
                ("old-vm","other-owner",str(stale)),
                ("unconfirmed-vm","another-owner",str(unconfirmed)),
            ])
            assert not transport.inventories
            # An immediate third reconciler cannot claim the throttled row.
            await admission("current-owner").reconcile_global_stale(transport)
            assert len(transport.calls)==2
            # Only the original trusted owner-scoped path may inventory-scan.
            await admission("current-owner").reconcile_known_stale(transport)
            assert transport.inventories==[str(unknown_local)]
            assert transport.calls[-1]==("recovered-vm","current-owner",str(unknown_local))
            async with db_factory() as db:
                rows=await db.fetch("SELECT run_id,state,sandbox_id FROM dz_computer_allocations")
            states={row["run_id"]:(row["state"],row["sandbox_id"]) for row in rows}
            assert states=={
                stale:("destroyed","old-vm"),unconfirmed:("uncertain","unconfirmed-vm"),
                fresh:("active","fresh-vm"),unknown_local:("destroyed","recovered-vm"),
                unknown_foreign:("reserved",None),
            }
        finally:
            await admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            await admin.close()
    asyncio.run(exercise())

def test_undispatched_recovery_does_not_release_unknown_or_dispatched_holds():
    from contextlib import asynccontextmanager
    from agent_platform.computer_admission import release_stale_undispatched,ComputerAdmission,ComputerAdmissionPolicy
    from agent_platform.computer import ComputerScope
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:pytest.skip("PostgreSQL integration DSN required")
    schema="dz_dispatch_"+uuid4().hex
    @asynccontextmanager
    async def db_factory():
        db=await asyncpg.connect(dsn,server_settings={"search_path":schema})
        try:yield db
        finally:await db.close()
    async def exercise():
        admin=await asyncpg.connect(dsn)
        try:
            await admin.execute(f'CREATE SCHEMA "{schema}"')
            async with db_factory() as db:
                await db.execute((Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261126_computer_admission.sql").read_text())
                ids=[uuid4() for _ in range(4)]
                for rid,marker,age in zip(ids,(False,True,None,False),(20,20,20,1)):
                    await db.execute("""INSERT INTO dz_computer_allocations
                        (run_id,owner_id,client_session_id,held_usd,state,dispatch_started,updated_at)
                        VALUES($1,'owner-test',$2,0.05,'reserved',$3,now()-make_interval(mins=>$4))""",rid,str(rid),marker,age)
            assert await release_stale_undispatched(db_factory)==1
            async with db_factory() as db:
                rows=await db.fetch("SELECT run_id,state FROM dz_computer_allocations")
            states={r["run_id"]:r["state"] for r in rows}
            assert [states[rid] for rid in ids]==["destroyed","reserved","reserved","reserved"]
            adm=ComputerAdmission(db_factory,scope=ComputerScope("personal","owner-test",str(ids[-1])),
                run_id=ids[-1],policy=ComputerAdmissionPolicy("0.05","1","2"))
            await adm.mark_dispatched()
            with pytest.raises(RuntimeError):await adm.release_undispatched()
            with pytest.raises(RuntimeError):await adm.mark_dispatched()
        finally:
            await admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            await admin.close()
    asyncio.run(exercise())


def test_warm_computer_lease_postgres_owner_conversation_session_and_atomic_claim():
    from contextlib import asynccontextmanager
    from datetime import datetime, timedelta, timezone
    from agent_platform.computer import ComputerScope
    from agent_platform.computer_admission import (
        ComputerAdmission, ComputerAdmissionPolicy, WarmComputerPool,
        reconcile_stale_allocations,
    )
    dsn = os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN required")
    async def exercise():
        owner = "warm-test-" + uuid4().hex
        conversation = uuid4()
        allocation = uuid4()
        session_hash = "a" * 64
        expiry = datetime.now(timezone.utc) + timedelta(minutes=7)
        policy = ComputerAdmissionPolicy("0.01", "0.02", "0.10")
        db = await asyncpg.connect(dsn)
        @asynccontextmanager
        async def factory():
            conn = await asyncpg.connect(dsn)
            try: yield conn
            finally: await conn.close()
        class Runner:
            destroys = 0
            async def destroy_authorized(self, sandbox_id, *, scope):
                assert sandbox_id == "vm-warm-test"
                assert scope == original.scope
                self.destroys += 1
                return {"destroyed":True}
        runner = Runner()
        try:
            sql = Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261126_computer_admission.sql"
            await db.execute(sql.read_text())
            await db.execute("""INSERT INTO dz_computer_allocations
              (run_id,owner_id,client_session_id,held_usd,state,sandbox_id,dispatch_started)
              VALUES($1,$2,$3,0.01,'active','vm-warm-test',true)""",
              allocation, owner, str(allocation))
            original = ComputerAdmission(factory,scope=ComputerScope("personal",owner,str(allocation)),
                                         run_id=allocation,policy=policy)
            def pool(who=owner, conv=conversation, session=session_hash):
                return WarmComputerPool(factory,owner=who,conversation_id=conv,session_hash=session,policy=policy)
            assert await pool().park(original,"vm-warm-test",expiry)
            assert await pool(who=owner+"-other").claim() is None
            assert await pool(conv=uuid4()).claim() is None
            assert await pool(session="b"*64).claim() is None
            a,b = await asyncio.gather(pool().claim(),pool().claim())
            assert (a is None) != (b is None)
            lease = a or b
            assert lease.admission.run_id == allocation and lease.expires_at == expiry
            assert not await pool().park(original,"vm-warm-test",expiry+timedelta(minutes=1))
            await reconcile_stale_allocations(factory,runner,owner_id=owner,reclaim_idle=True)
            assert runner.destroys == 0  # checked-out VM is not idle
            assert await pool().park(original,"vm-warm-test",expiry)
            await db.execute("UPDATE dz_computer_allocations SET warm_until=now()-interval '1 second' WHERE run_id=$1",allocation)
            assert await pool().claim() is None
            row = await db.fetchrow("SELECT state,held_usd,warm_hard_expires_at FROM dz_computer_allocations WHERE run_id=$1",allocation)
            assert row["state"] == "active" and float(row["held_usd"]) == 0.01
            assert row["warm_hard_expires_at"] == expiry
            await reconcile_stale_allocations(factory,runner,owner_id=owner)
            assert runner.destroys == 1
            assert await db.fetchval("SELECT state FROM dz_computer_allocations WHERE run_id=$1",allocation) == "destroyed"
        finally:
            await db.execute("DELETE FROM dz_computer_allocations WHERE owner_id=$1",owner)
            await db.close()
    asyncio.run(exercise())



def test_restart_cleanup_requires_exact_provider_absence_or_verified_destroy():
    """Disposable Postgres plus a scripted provider; no real allocation or deletion."""
    from contextlib import asynccontextmanager
    from agent_platform.computer_admission import reconcile_stale_allocations
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN required")
    schema="dz_restart_"+uuid4().hex
    @asynccontextmanager
    async def factory():
        db=await asyncpg.connect(dsn,server_settings={"search_path":schema})
        try:yield db
        finally:await db.close()
    ids=[uuid4() for _ in range(4)]
    class VM:
        async def destroy_authorized(self,sandbox_id,*,scope):
            assert scope.principal_id=="owner-test"
            raise PermissionError("scope metadata unavailable")
        async def confirm_absence(self,sandbox_id,*,scope):
            assert scope.principal_id=="owner-test"
            return sandbox_id=="gone-vm"
        async def find_allocation(self,*,scope):
            return {"matches":[],"inventory_truncated":False}
    async def exercise():
        admin=await asyncpg.connect(dsn)
        try:
            await admin.execute(f'CREATE SCHEMA "{schema}"')
            async with factory() as db:
                await db.execute((Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261126_computer_admission.sql").read_text())
                for rid,vm,age in zip(ids,["gone-vm","live-vm",None,"fresh-vm"],[60,50,40,1]):
                    await db.execute("""INSERT INTO dz_computer_allocations
                      (run_id,owner_id,client_session_id,held_usd,state,sandbox_id,created_at,updated_at)
                      VALUES($1,'owner-test',$2,0.10,'uncertain',$3,now()-make_interval(mins=>$4),now()-make_interval(mins=>$4))""",
                      rid,str(rid),vm,age)
            for _ in range(4):
                await reconcile_stale_allocations(factory,VM(),include_unknown=True)
            async with factory() as db:
                states={r["run_id"]:r["state"] for r in await db.fetch("SELECT run_id,state FROM dz_computer_allocations")}
            assert states=={ids[0]:"destroyed",ids[1]:"uncertain",ids[2]:"uncertain",ids[3]:"uncertain"}
        finally:
            await admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            await admin.close()
    asyncio.run(exercise())


def test_namespace_migration_separates_legacy_exposure_and_persists_expected_id():
    """Real disposable Postgres; no provider allocations or model calls."""
    from contextlib import asynccontextmanager
    from agent_platform.computer import ComputerScope,namespace_allocation_id
    from agent_platform.computer_admission import ComputerAdmission,ComputerAdmissionPolicy
    from agent_platform.computer_run import ComputerAdmissionDenied
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:pytest.skip("PostgreSQL integration DSN required")
    schema="dz_oci_"+uuid4().hex
    owner="owner-test"
    backend="namespace:"+"a"*32
    @asynccontextmanager
    async def factory():
        db=await asyncpg.connect(dsn,server_settings={"search_path":schema})
        try:yield db
        finally:await db.close()
    async def exercise():
        admin=await asyncpg.connect(dsn)
        try:
            await admin.execute(f'CREATE SCHEMA "{schema}"')
            async with factory() as db:
                await db.execute((Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261126_computer_admission.sql").read_text())
                old=uuid4()
                await db.execute("""INSERT INTO dz_computer_allocations
                    (run_id,owner_id,client_session_id,held_usd,state,sandbox_id)
                    VALUES($1,$2,$3,0.10,'uncertain','legacy-vm')""",old,owner,str(old))
            rid=uuid4();scope=ComputerScope("personal",owner,str(rid))
            policy=ComputerAdmissionPolicy("0.10","0.20","0.30",owner_active=1,global_active=1,outstanding_only=True,runtime_backend=backend)
            a=ComputerAdmission(factory,scope=scope,run_id=rid,policy=policy)
            await a.reserve()
            await a.mark_dispatched()
            expected=namespace_allocation_id(scope,backend)
            async with factory() as db:
                row=await db.fetchrow("SELECT state,sandbox_id,runtime_backend,dispatch_started FROM dz_computer_allocations WHERE run_id=$1",rid)
                assert tuple(row)==("reserved",expected,backend,True)
            with pytest.raises(RuntimeError):await a.allocated("wrong-container")
            await a.allocated(expected)
            await a.finish(attempted=True,confirmed=False,sandbox_id=None)
            # The known ID remains recoverable even if a later receipt is lost.
            async with factory() as db:
                assert await db.fetchval("SELECT sandbox_id FROM dz_computer_allocations WHERE run_id=$1",rid)==expected
            await a.finish(attempted=True,confirmed=True,sandbox_id=expected)
            # The capped namespace service has a separate reservation bucket.
            # Legacy VM holds remain recorded and cannot be released by this cutover.
            other=uuid4();tight=ComputerAdmissionPolicy("0.10","0.10","0.30",owner_active=1,global_active=1,outstanding_only=True,runtime_backend=backend)
            b=ComputerAdmission(factory,scope=ComputerScope("personal",owner,str(other)),run_id=other,policy=tight)
            await b.reserve()
            await b.release_undispatched()
            async with factory() as db:
                assert await db.fetchval("SELECT state FROM dz_computer_allocations WHERE run_id=$1",old)=="uncertain"
        finally:
            await admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            await admin.close()
    asyncio.run(exercise())


def test_published_conversation_artifact_scope_real_postgres(monkeypatch):
    import json
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN required")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64",base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_STORAGE_BACKEND","postgres")
    async def exercise():
        db=await asyncpg.connect(dsn)
        owner="conversation-artifact-"+uuid4().hex
        prior,current,conversation,other_conversation=[uuid4() for _ in range(4)]
        try:
            sql=Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261125_shared_artifacts.sql"
            await db.execute(sql.read_text())
            # Session-local ledger fixture exercises the real JSONB and owner joins
            # without changing production migration state or other test records.
            await db.execute("""CREATE TEMP TABLE dz_first_party_chat_requests(
                owner_id text,request_id uuid,conversation_id uuid,status text,
                cancel_requested boolean DEFAULT false,response jsonb,created_at timestamptz DEFAULT now())""")
            final=await artifacts.put(db,owner=owner,name="lesson.txt",mime="text/plain",
                data=b"fixture video bytes",direction="generated",run_id=prior)
            hidden=await artifacts.put(db,owner=owner,name="draft.txt",mime="text/plain",
                data=b"fixture draft",direction="generated",run_id=prior)
            streamed=await artifacts.put(db,owner=owner,name="old-computer.txt",mime="text/plain",
                data=b"verified streamed bytes",direction="generated",run_id=prior)
            response={"artifacts":[final],"progress_events":[
                {"type":"artifact_status","status":"integrity_verified","artifact":streamed},
                {"type":"artifact_status","status":"readback_unconfirmed","artifact":hidden},
                {"type":"artifact_status","status":"integrity_verified",
                 "artifact":{**hidden,"sha256":"0"*64}},
                {"type":"phase","status":"integrity_verified","artifact":hidden},
            ]}
            await db.execute("""INSERT INTO dz_first_party_chat_requests(owner_id,request_id,conversation_id,status,response)
                VALUES($1,$2,$3,'completed',$4::jsonb),($1,$5,$3,'accepted',NULL)""",
                owner,prior,conversation,json.dumps(response),current)
            scope=dict(owner=owner,run_id=current,selected_ids=(),conversation_id=conversation)
            fid=UUID(final["id"])
            listed=await artifacts.published_conversation_artifacts(db,owner=owner,run_id=current,conversation_id=conversation)
            assert {item["id"] for item in listed}=={str(fid),streamed["id"]}
            # The Gmail adapter resolves the same published conversation grant;
            # no file bytes are retained in the pending review.
            from contextlib import asynccontextmanager
            from agent_platform.mcp_artifact_binding import prepare_binding,GMAIL_ENDPOINT
            from agent_platform.google_workspace_mcp import ISSUER
            @asynccontextmanager
            async def attachment_db():yield db
            policy={"provider":"googlegmail","endpoint":GMAIL_ENDPOINT,"issuer":ISSUER,"mode":"sdk_auto","tool":"send_message"}
            args={"to":["fixture@example.test"],"subject":"Fixture","body":"Fixture"}
            binding=await prepare_binding(policy,args,[str(fid)],db_factory=attachment_db,**scope)
            assert binding["files"][0]["id"]==str(fid) and "content" not in binding["files"][0]
            for bad_id,bad_scope in ((hidden["id"],{}),(str(fid),{"conversation_id":other_conversation}),
                                     (str(fid),{"owner":owner+"-other"})):
                with pytest.raises(PermissionError):
                    await prepare_binding(policy,args,[bad_id],db_factory=attachment_db,**{**scope,**bad_scope})
            assert (await artifacts.get_for_run(db,file_id=fid,**scope))[1]==b"fixture video bytes"
            assert (await artifacts.get_for_run(db,file_id=UUID(streamed["id"]),**scope))[1]==b"verified streamed bytes"
            for bad_scope in ({"conversation_id":other_conversation},{"owner":owner+"-other"},{"conversation_id":None}):
                with pytest.raises(PermissionError):
                    await artifacts.get_for_run(db,file_id=UUID(streamed["id"]),**{**scope,**bad_scope})
            for bad in ({"conversation_id":other_conversation},{"owner":owner+"-other"},{"conversation_id":None},
                        {"file_id":UUID(hidden["id"])}):
                with pytest.raises(PermissionError):
                    await artifacts.get_for_run(db,**{**scope,"file_id":fid,**bad})
            await db.execute("UPDATE dz_first_party_chat_requests SET cancel_requested=true WHERE request_id=$1",current)
            with pytest.raises(PermissionError):
                await artifacts.get_for_run(db,file_id=fid,**scope)
        finally:
            await db.execute("DELETE FROM dz_agent_artifacts WHERE owner_id=$1",owner)
            await db.close()
    asyncio.run(exercise())


def test_native_exact_named_file_and_immutable_revision_owner_fences(monkeypatch):
    from contextlib import asynccontextmanager
    from agent_platform.platform_capabilities import file_content_intent,personal_file_content_bindings,platform_tool
    dsn=os.environ.get("DRAGONZPYDER_BUDGET_TEST_DSN")
    if not dsn:pytest.skip("PostgreSQL integration DSN required")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64",base64.b64encode(os.urandom(32)).decode())
    async def run():
        db=await asyncpg.connect(dsn)
        owner="revision-test-"+uuid4().hex
        other=owner+"-other"
        rid=uuid4()
        try:
            await db.execute((Path(__file__).resolve().parents[1]/"agent_platform/migrations/20261125_shared_artifacts.sql").read_text())
            await db.execute("ALTER TABLE dz_agent_artifacts ADD COLUMN IF NOT EXISTS parent_artifact_id uuid, ADD COLUMN IF NOT EXISTS editor_source bytea")
            parent=await artifacts.put(db,owner=owner,name="notes.txt",mime="text/plain",data=b"owned original")
            foreign=await artifacts.put(db,owner=other,name="notes.txt",mime="text/plain",data=b"PRIVATE OTHER")
            @asynccontextmanager
            async def factory():yield db
            async def auth(changing):assert changing is False
            receipts=[]
            bindings=personal_file_content_bindings(owner=owner,db_factory=factory,authorize=auth,intent=file_content_intent("Read my file named notes.txt"),receipts=receipts,request_id=rid,web_surface=True)
            tool=platform_tool(bindings,authorize=auth)
            result=await tool.ainvoke({"operation":"invoke","capability":"personal.files.open","arguments":{}})
            assert result["text"]=="owned original" and receipts[0]["file"]["id"]==parent["id"]
            assert "PRIVATE OTHER" not in str(result)
            denied=await tool.ainvoke({"operation":"invoke","capability":"personal.files.open","arguments":{"file_id":foreign["id"]}})
            assert "Invalid native" in str(denied)
            with pytest.raises(HTTPException) as exc:
                await artifacts.put(db,owner=owner,name="foreign-copy.txt",mime="text/plain",data=b"bad",library_revision_parent=UUID(foreign["id"]))
            assert exc.value.status_code==404
            revision=await artifacts.put(db,owner=owner,name="edited.txt",mime="text/plain",data=b"new",library_revision_parent=UUID(parent["id"]))
            assert (await artifacts.get(db,owner=owner,file_id=UUID(parent["id"])))[1]==b"owned original"
            assert (await artifacts.get(db,owner=owner,file_id=UUID(revision["id"])))[1]==b"new"
            assert await db.fetchval("SELECT parent_artifact_id FROM dz_agent_artifacts WHERE id=$1 AND owner_id=$2",UUID(revision["id"]),owner)==UUID(parent["id"])
            with pytest.raises(HTTPException) as exc:
                await artifacts.put(db,owner=owner,name="edited.txt",mime="text/plain",data=b"overwrite",library_revision_parent=UUID(parent["id"]))
            assert exc.value.status_code==409
            await artifacts.put(db,owner=owner,name="notes.txt",mime="text/plain",data=b"duplicate")
            assert (await tool.ainvoke({"operation":"invoke","capability":"personal.files.open","arguments":{}}))["status"]=="ambiguous"
        finally:
            await db.execute("DELETE FROM dz_agent_artifacts WHERE owner_id IN ($1,$2)",owner,other)
            await db.close()
    asyncio.run(run())
