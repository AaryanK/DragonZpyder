"""Dependency-light regression qualification of observation-time revisions."""
import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_platform import execution_journal as journal

@pytest.mark.parametrize('value',[None,'','secret/path','x'*40, 'A'*40, ['a'*40]])
def test_invalid_sha(value):
    assert journal.revision_identity(value, 'secret') == (None, None)

def test_valid_identity():
    d=uuid4()
    assert journal.revision_identity('a'*40,str(d))==('a'*40,d)

@pytest.mark.parametrize('exists,columns,expected',[(False,False,journal.DDL),(True,False,journal.REVISION_MIGRATION),(True,True,None)])
def test_schema_path(exists,columns,expected,monkeypatch):
    monkeypatch.setattr(journal,"_ready",False)
    class DB:
        def __init__(self): self.commands=[]
        @asynccontextmanager
        async def transaction(self): yield
        async def execute(self,sql): self.commands.append(sql)
        async def fetchval(self,sql): return columns if 'pg_attribute' in sql else exists
    db=DB()
    @asynccontextmanager
    async def connect(): yield db
    asyncio.run(journal.prepare(connect))
    assert journal._ready
    assert db.commands==["SET LOCAL lock_timeout = '2s'"]+([expected] if expected else [])

def test_observation_identity_survives_lost_ack_and_revision_change(monkeypatch):
    rows={}
    writes=0
    class DB:
        @asynccontextmanager
        async def transaction(self): yield
        async def executemany(self,sql,values):
            nonlocal writes
            writes+=1
            for row in values:
                assert len(row)==15
                rows.setdefault((row[0],row[5]),row)
            if writes==1: raise RuntimeError('lost acknowledgement')
    @asynccontextmanager
    async def connect(): yield DB()
    class Collector:
        def journal_observations(self):
            return ([dict(sequence=1,kind='tool',family='mcp_capability',started_offset_ms=10,duration_ms=5,outcome='failed')],0)
    async def run():
        d=uuid4(); monkeypatch.setenv('RAILWAY_GIT_COMMIT_SHA','a'*40);monkeypatch.setenv('RAILWAY_DEPLOYMENT_ID',str(d))
        scope=journal.ExecutionJournal(connect,owner='owner',request_id=uuid4())
        await scope.flush()
        assert not scope.persisted and len(rows)==1
        monkeypatch.setenv('RAILWAY_GIT_COMMIT_SHA','b'*40);monkeypatch.setenv('RAILWAY_DEPLOYMENT_ID',str(uuid4()))
        scope.collector=Collector()
        await scope.flush(checkpoint=True)
        await scope.close('scope_returned')
        assert len(rows)==5 and scope.persisted=={0,1,2,513,1001}
        assert all(r[-2:]==('a'*40,d) for r in rows.values())
    asyncio.run(run())
