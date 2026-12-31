from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import AgentRun, User
from app.services.security import require_roles
from app.orchestration.engine import Intake, start, advance, run_to_gate
from app.services.store import limiter
router=APIRouter(prefix='/api/v1/workflows',tags=['Experimental agent orchestration'],dependencies=[Depends(limiter('workflow',30))])
admin=require_roles('admin')
class Step(BaseModel):
    version:int=Field(ge=0)
    confirm:bool=False

def owned(db,id,user):
    row=db.get(AgentRun,id)
    if not row or row.owner_id!=user.id: raise HTTPException(404,'Workflow not found')
    return row

def view(row):
    return dict(id=row.id,version=row.version,state={k:v for k,v in row.state.items() if not k.startswith("_")})

@router.post('')
def create(payload:Intake,user:User=Depends(admin),db:Session=Depends(get_db)):
    return view(start(db,user.id,payload))

@router.get('/{id}')
def get(id:str,user:User=Depends(admin),db:Session=Depends(get_db)):
    return view(owned(db,id,user))

@router.post('/{id}/step')
def step(id:str,payload:Step,user:User=Depends(admin),db:Session=Depends(get_db)):
    return view(advance(db,owned(db,id,user),payload.version,payload.confirm))


@router.post('/{id}/run')
def run(id:str,payload:Step,user:User=Depends(admin),db:Session=Depends(get_db)):
    return view(run_to_gate(db,owned(db,id,user),payload.version,payload.confirm))
